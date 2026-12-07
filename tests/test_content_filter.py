import pytest

from app.services.content_filter import is_safe_for_children, mask_contact_info

CONTACTS = [
    ("mon mail est lea.dupont@exemple.com", "mon mail est [masqué]"),
    ("va sur http://exemple.com/page", "va sur [masqué]"),
    ("va sur https://exemple.com", "va sur [masqué]"),
    ("regarde www.exemple.com vite", "regarde [masqué] vite"),
    ("appelle le 06 12 34 56 78 ce soir", "appelle le [masqué] ce soir"),
    ("appelle le 0612345678", "appelle le [masqué]"),
    ("06.12.34.56.78 et kiko@exemple.com", "[masqué] et [masqué]"),
]


@pytest.mark.parametrize("text, expected", CONTACTS)
def test_mask_contact_info(text, expected):
    assert mask_contact_info(text) == expected


@pytest.mark.parametrize("text, _", CONTACTS)
def test_same_inputs_are_still_unsafe(text, _):
    assert not is_safe_for_children(text)


@pytest.mark.parametrize("text", ["", "J'aime les dinosaures !", "3 + 4 = 7", "J'ai 10 ans"])
def test_text_without_contact_is_unchanged(text):
    assert mask_contact_info(text) == text
    assert is_safe_for_children(text)
