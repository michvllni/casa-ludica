"""Builds the guest page for GitHub Pages (D104) into the folder given as argument.

The page is rendered with the app's own templates, texts and traits (from the migrations), so it
looks like the Me page and names the same features and levels. German is at the root, English
under en/. The answers become a link to the app address in CASA_LUDICA_GUEST_APP.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

from casa_ludica import db, i18n
from casa_ludica.profiles import MAX_MINUTES
from casa_ludica.web import templates

STATIC = Path(db.__file__).parent / "static"
FILES = ("style.css", "sliders.js", "guest.js", "icon.svg")
DEFAULT_APP = "https://spielen.villani.casa"


def traits() -> tuple[list[dict], list[dict]]:
    """The features and levels a new database starts with, with empty answers."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "traits.db"
        db.migrate(path)
        connection = db.connect(path)
        rows = connection.execute("SELECT * FROM traits ORDER BY position, id").fetchall()
        connection.close()
    features = [{**row, "choice": 0} for row in map(dict, rows)
                if row["kind"] == "feature"]  # fmt: skip
    levels = [{**row, "level": None} for row in map(dict, rows) if row["kind"] == "level"]
    return features, levels


def build(out: Path, app_url: str = DEFAULT_APP) -> None:
    features, levels = traits()
    template = templates.env.get_template("guest_page.html")
    for language, folder in (("de", ""), ("en", "en/")):
        page = template.render(
            language=language,
            t=i18n.translator(language),
            number=i18n.number_formatter(language),
            traits=features,
            levels=levels,
            max_minutes=MAX_MINUTES,
            preferred_minutes=None,
            birth_date="",
            error=None,
            root="../" if folder else "",
            app_url=app_url.rstrip("/"),
        )
        (out / folder).mkdir(parents=True, exist_ok=True)
        (out / folder / "index.html").write_text(page, encoding="utf-8")
    (out / "static").mkdir(exist_ok=True)
    for name in FILES:
        shutil.copyfile(STATIC / name, out / "static" / name)


if __name__ == "__main__":
    build(Path(sys.argv[1]), os.environ.get("CASA_LUDICA_GUEST_APP") or DEFAULT_APP)
