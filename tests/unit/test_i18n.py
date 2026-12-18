import re
from pathlib import Path

import pytest

import casa_ludica
from casa_ludica import i18n


@pytest.mark.parametrize(
    "cookie, header, expected",
    [
        (None, "", "en"),
        (None, "de-DE,de;q=0.9,en;q=0.8", "de"),
        (None, "en;q=0.5, de;q=0.9", "de"),
        (None, "fr,en;q=0.5,de;q=0.4", "en"),
        (None, "de;q=nonsense", "en"),
        ("en", "de", "en"),
        ("xx", "de", "de"),
    ],
)
def test_choose_language(cookie, header, expected):
    assert i18n.choose_language(cookie, header) == expected


def test_both_languages_use_the_same_placeholders():
    for key, texts in i18n.TEXTS.items():
        german, english = (sorted(re.findall(r"{(\w+)}", text)) for text in texts)
        assert german == english, key
        assert all(texts), key


def test_texts_used_in_templates_exist():
    templates = Path(casa_ludica.__file__).parent.rglob("templates/**/*.html")
    used = {key for file in templates for key in re.findall(r"\bt\('(\w+)'[,)]", file.read_text())}
    assert used
    assert used <= i18n.TEXTS.keys()


@pytest.mark.parametrize(
    "target", ["//evil.example", "/\\evil.example", "https://evil.example", ""]
)
def test_language_switch_stays_on_this_site(device, target):
    phone = device()
    phone.follow_redirects = False
    response = phone.post("/language", data={"language": "de", "next": target})
    assert response.headers["location"] == "/"


@pytest.mark.parametrize("language, expected", [("de", ["2,5", "3"]), ("en", ["2.5", "3"])])
def test_numbers(language, expected):
    number = i18n.number_formatter(language)
    assert [number(2.5), number(3.0)] == expected
