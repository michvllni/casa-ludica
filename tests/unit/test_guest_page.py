import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "build_guest_page.py"


def load():
    spec = importlib.util.spec_from_file_location("build_guest_page", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_guest_page_is_built_in_both_languages(tmp_path):
    load().build(tmp_path, "https://example.test/")
    german = (tmp_path / "index.html").read_text()
    english = (tmp_path / "en" / "index.html").read_text()
    assert '<html lang="de">' in german and "Deine Spielvorlieben" in german
    assert '<html lang="en">' in english and "Your game preferences" in english
    assert 'data-app="https://example.test"' in english
    # Every feature and level, named by slug: three choices per feature, sliders for levels
    for slug in ("dice", "bluffing", "complexity", "communication"):
        assert f'data-slug="{slug}"' in english
    assert english.count('value="-1"') == english.count('class="feature"') > 0
    assert 'data-slug="board"' not in english
    assert 'name="minutes"' in english
    assert 'href="../static/style.css"' in english and 'href="static/style.css"' in german
    for name in ("style.css", "sliders.js", "guest.js", "icon.svg"):
        assert (tmp_path / "static" / name).is_file()
    # Nothing that needs the app: no links to its pages, no forms sent to it
    for page in (german, english):
        assert 'action="/' not in page and 'href="/' not in page
