// Crop and turn the box photo before it is sent. Without this script the photo is sent as it is.
// The result replaces the chosen file, so the server treats it like any other photo.
const editor = document.querySelector("[data-cover-editor]");
const form = editor?.closest("form");
const photo = form?.querySelector("input[name=photo]");
const MAX_SIDE = 2000; // the server scales covers down further
const MAX_FILE = 24 * 1024 * 1024; // larger photos are refused before sending, so not worth opening
const MIN_SIZE = 0.1; // the crop frame can't get smaller than a tenth of the picture
const STEP = 0.02;

if (editor && photo) {
  const canvas = editor.querySelector("canvas");
  const frame = editor.querySelector(".frame");
  const shade = editor.querySelector(".shade");
  const status = editor.querySelector("[role=status]");
  let source = null; // the picture as loaded, already upright from its camera data
  let turn = 0; // quarter turns clockwise
  let crop = { x: 0, y: 0, w: 1, h: 1 }; // part of the turned picture, as fractions
  let edited = false;

  const turnedSize = (width, height) => (turn % 2 ? [height, width] : [width, height]);

  function draw(target, scale, area) {
    // Draws the turned picture, then cuts out the area (in pixels of the turned picture)
    const context = target.getContext("2d");
    const [width, height] = turnedSize(source.naturalWidth, source.naturalHeight);
    context.save();
    context.scale(scale, scale);
    context.translate(-area.x, -area.y);
    context.translate(width / 2, height / 2);
    context.rotate((turn * Math.PI) / 2);
    context.drawImage(source, -source.naturalWidth / 2, -source.naturalHeight / 2);
    context.restore();
  }

  function show() {
    const [width, height] = turnedSize(source.naturalWidth, source.naturalHeight);
    const scale = Math.min(1, 900 / Math.max(width, height));
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    draw(canvas, scale, { x: 0, y: 0 });
    place();
    announce();
    editor.hidden = false;
  }

  function place() {
    for (const element of [frame, shade]) {
      element.style.left = `${crop.x * 100}%`;
      element.style.top = `${crop.y * 100}%`;
      element.style.width = `${crop.w * 100}%`;
      element.style.height = `${crop.h * 100}%`;
    }
  }

  function announce() {
    status.textContent = editor.dataset.size
      .replace("{width}", Math.round(crop.w * 100))
      .replace("{height}", Math.round(crop.h * 100));
  }

  function changed() {
    announce();
    edited = turn !== 0 || crop.x > 0 || crop.y > 0 || crop.w < 1 || crop.h < 1;
    form.dispatchEvent(new Event("input")); // counts as an unsaved change
  }

  async function load(url, temporary) {
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
    } catch {
      editor.hidden = true;
      return;
    } finally {
      if (temporary) URL.revokeObjectURL(url); // the decoded picture stays in the image
    }
    source = image;
    turn = 0;
    crop = { x: 0, y: 0, w: 1, h: 1 };
    edited = false;
    show();
  }

  photo.addEventListener("change", () => {
    const file = photo.files[0];
    if (file && file.size <= MAX_FILE) load(URL.createObjectURL(file), true);
    else editor.hidden = true;
  });
  const editCover = form.querySelector("[data-edit-cover]");
  if (editCover) editCover.hidden = false;
  editCover?.addEventListener("click", (event) => {
    load(event.currentTarget.dataset.editCover);
  });

  editor.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button || !source) return;
    if (button.dataset.turn) {
      const quarter = Number(button.dataset.turn);
      turn = (turn + quarter + 4) % 4;
      // The frame turns with the picture
      crop = quarter > 0
        ? { x: 1 - crop.y - crop.h, y: crop.x, w: crop.h, h: crop.w }
        : { x: crop.y, y: 1 - crop.x - crop.w, w: crop.h, h: crop.w };
    } else if ("undo" in button.dataset) {
      turn = 0;
      crop = { x: 0, y: 0, w: 1, h: 1 };
    }
    show();
    changed();
  });

  // Dragging: the frame moves, a corner changes the size
  const limit = (value, low, high) => Math.min(Math.max(value, low), high);

  function adjust(corner, dx, dy) {
    let { x, y, w, h } = crop;
    if (!corner) {
      x = limit(x + dx, 0, 1 - w);
      y = limit(y + dy, 0, 1 - h);
    } else {
      if (corner.includes("w")) {
        const left = limit(x + dx, 0, x + w - MIN_SIZE);
        w += x - left;
        x = left;
      } else {
        w = limit(w + dx, MIN_SIZE, 1 - x);
      }
      if (corner.includes("n")) {
        const top = limit(y + dy, 0, y + h - MIN_SIZE);
        h += y - top;
        y = top;
      } else {
        h = limit(h + dy, MIN_SIZE, 1 - y);
      }
    }
    crop = { x, y, w, h };
    place();
  }

  frame.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0) return;
    const corner = event.target.dataset.corner;
    const box = canvas.getBoundingClientRect();
    let last = [event.clientX, event.clientY];
    frame.setPointerCapture(event.pointerId);
    const move = (moved) => {
      adjust(corner, (moved.clientX - last[0]) / box.width, (moved.clientY - last[1]) / box.height);
      last = [moved.clientX, moved.clientY];
    };
    // Ends with the touch or click, also when it is cancelled
    const stop = () => {
      frame.removeEventListener("pointermove", move);
      changed();
    };
    frame.addEventListener("pointermove", move);
    frame.addEventListener("lostpointercapture", stop, { once: true });
    event.preventDefault();
  });

  // Keyboard: arrows move the frame, or the corner that has the focus; Shift takes bigger steps
  const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  frame.addEventListener("keydown", (event) => {
    const arrow = ARROWS[event.key];
    if (!arrow) return;
    const step = event.shiftKey ? STEP * 5 : STEP;
    adjust(event.target.dataset.corner, arrow[0] * step, arrow[1] * step);
    changed();
    event.preventDefault();
  });

  // Saving: the edited picture replaces the chosen file, then the form is sent as usual
  // A second tap on Save while the form is on its way is ignored, so nothing is saved twice
  let submitted = false;
  addEventListener("pageshow", () => { submitted = false; });
  // If sending was stopped or failed, the page is still here: Save works again after a while
  const again = () => setTimeout(() => { submitted = false; }, 10000);
  form.addEventListener("submit", (event) => {
    if (submitted) {
      event.preventDefault();
      return;
    }
    submitted = true;
    again();
    if (!edited || !source) return;
    // The browser collects the form's values after this, so the edited picture goes along.
    // toDataURL works right away; toBlob can wait long for an idle browser.
    const [width, height] = turnedSize(source.naturalWidth, source.naturalHeight);
    const area = { x: crop.x * width, y: crop.y * height, w: crop.w * width, h: crop.h * height };
    const scale = Math.min(1, MAX_SIDE / Math.max(area.w, area.h));
    const result = document.createElement("canvas");
    result.width = Math.max(1, Math.round(area.w * scale));
    result.height = Math.max(1, Math.round(area.h * scale));
    draw(result, scale, area);
    const url = result.toDataURL("image/jpeg", 0.92);
    // Without a picture (the browser ran out of memory), the photo is sent as it was chosen
    if (!url.startsWith("data:image/jpeg")) return;
    const bytes = Uint8Array.from(atob(url.slice(url.indexOf(",") + 1)), (c) => c.charCodeAt(0));
    const files = new DataTransfer();
    files.items.add(new File([bytes], "cover.jpg", { type: "image/jpeg" }));
    photo.files = files.files;
  });
}
