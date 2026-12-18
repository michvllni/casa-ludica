// Reads the barcode live from the camera and looks it up as soon as it is found.
// Browsers without camera access keep the photo button, which works everywhere.
const start = document.querySelector("[data-live-scan]");
const view = document.querySelector("[data-live-view]");
const READER = "/static/vendor/zxing/";
const EVERY = 150; // milliseconds between two looks at the picture
const LARGEST = 1280; // the picture is read at most this wide or high

if (start && view && navigator.mediaDevices?.getUserMedia) {
  const video = view.querySelector("video");
  const status = view.querySelector("[role=status]");
  const message = document.querySelector("[data-camera-problem]");
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  let stream = null;
  let reader = null;
  let timer = 0;
  start.hidden = false;

  // The reader (about 1 MB) is only fetched when the camera is opened
  function loadReader() {
    reader ??= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = `${READER}zxing-reader.js`;
      script.onload = () => {
        const zxing = globalThis.ZXingWASM;
        zxing
          .prepareZXingModule({
            overrides: { locateFile: (path) => READER + path },
            fireImmediately: true,
          })
          .then(() => resolve(zxing), reject);
      };
      script.onerror = reject;
      document.head.append(script);
    });
    reader.catch(() => { reader = null; }); // the next try fetches it again
    return reader;
  }

  // Each opening of the camera is a run; closing it or opening it again ends the old run,
  // so nothing from an old run (a late camera, a late reading) can act any more
  let run = 0;

  function stop() {
    run += 1;
    clearTimeout(timer);
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.srcObject = null;
    view.hidden = true;
    start.hidden = false;
  }

  function problem(text) {
    stop();
    message.textContent = text;
    message.hidden = false;
    message.focus();
  }

  async function look(zxing, mine) {
    if (mine !== run) return;
    const { videoWidth: width, videoHeight: height } = video;
    if (width && height) {
      const scale = Math.min(1, LARGEST / Math.max(width, height));
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      const picture = context.getImageData(0, 0, canvas.width, canvas.height);
      let found;
      try {
        [found] = await zxing.readBarcodes(picture, {
          formats: ["EAN13", "UPCA"],
          tryHarder: true,
          maxNumberOfSymbols: 1,
        });
      } catch {
        if (mine === run) problem(view.dataset.failed);
        return;
      }
      if (mine !== run) return;
      if (found?.isValid && /^\d{12,13}$/.test(found.text)) {
        status.textContent = view.dataset.found.replace("{code}", found.text);
        stop();
        location.assign(`/admin/games/find?ean=${found.text}`);
        return;
      }
    }
    timer = setTimeout(() => look(zxing, mine), EVERY);
  }

  start.addEventListener("click", async () => {
    stop(); // ends any earlier run
    const mine = run;
    message.hidden = true;
    start.hidden = true;
    view.hidden = false;
    view.querySelector("[data-live-stop]").focus();
    status.textContent = view.dataset.starting;
    let camera;
    try {
      // The back camera, in a size that reads barcodes well
      camera = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
    } catch (error) {
      if (mine === run) {
        problem(error?.name === "NotAllowedError" ? view.dataset.denied : view.dataset.failed);
      }
      return;
    }
    if (mine !== run) {
      camera.getTracks().forEach((track) => track.stop()); // closed while it was opening
      return;
    }
    stream = camera;
    video.srcObject = stream;
    try {
      await video.play();
      const zxing = await loadReader();
      if (mine !== run) return;
      status.textContent = view.dataset.looking;
      look(zxing, mine);
    } catch {
      if (mine === run) problem(view.dataset.failed);
    }
  });

  view.querySelector("[data-live-stop]").addEventListener("click", () => {
    stop();
    start.focus();
  });
  // The camera is switched off when the page is left, and the button is back when it returns
  addEventListener("pagehide", stop);
}
