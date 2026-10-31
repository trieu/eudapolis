"""Verify panel and dialog icons remain decorative and survive translation."""

import json
import unittest
from html.parser import HTMLParser
from pathlib import Path


class Element:
    def __init__(self, tag, attrs, parent=None):
        self.tag = tag
        self.attrs = dict(attrs)
        self.parent = parent
        self.children = []


class PageParser(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__()
        self.root = Element("root", {})
        self.stack = [self.root]
        self.ids = {}

    def handle_starttag(self, tag, attrs):
        element = Element(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(element)
        if "id" in element.attrs:
            self.ids[element.attrs["id"]] = element
        if tag not in self.VOID:
            self.stack.append(element)

    def handle_endtag(self, tag):
        if self.stack[-1].tag != tag:
            raise ValueError(f"Unexpected closing tag: {tag}")
        self.stack.pop()


def descendants(element):
    for child in element.children:
        yield child
        yield from descendants(child)


class PanelIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = PageParser()
        cls.page.feed((Path(__file__).resolve().parents[1] / "public/index.html").read_text())

    def test_panel_and_dialog_icons_are_decorative_and_outside_translated_text(self):
        for element_id, icon_class in {
            "city-section": "bi-buildings",
            "learning-section": "bi-journal-bookmark",
            "account-section": "bi-person-vcard",
            "simulation-section": "bi-graph-up-arrow",
            "simulation-dialog": "bi-graph-up-arrow",
            "account-dialog": "bi-person-vcard",
            "history-dialog": "bi-clock-history",
            "error-dialog": "bi-exclamation-triangle",
        }.items():
            with self.subTest(element_id=element_id):
                icon = next(
                    child for child in descendants(self.page.ids[element_id])
                    if icon_class in child.attrs.get("class", "").split()
                )
                self.assertEqual(icon.attrs.get("aria-hidden"), "true")
                parent = icon.parent
                while parent:
                    self.assertNotIn("data-i18n", parent.attrs)
                    parent = parent.parent

    def test_dialog_close_buttons_retain_localized_text(self):
        for button_id in ("simulation-close", "account-close", "history-close", "game-rules-close"):
            with self.subTest(button_id=button_id):
                children = list(descendants(self.page.ids[button_id]))
                self.assertTrue(any(child.attrs.get("data-i18n") == "closeHistory" for child in children))
                self.assertTrue(any("bi-x-lg" in child.attrs.get("class", "").split() for child in children))

    def test_account_actions_and_leaderboard_are_separate(self):
        account = {element.attrs.get("id") for element in descendants(self.page.ids["account-section"])}
        leaderboard = {element.attrs.get("id") for element in descendants(self.page.ids["leaderboard-section"])}
        self.assertTrue({"account-register", "account-login", "account-google", "account-profile", "account-logout"} <= account)
        self.assertTrue({"lb", "leaderboard-refresh", "leaderboard-prev", "leaderboard-next"} <= leaderboard)
        self.assertNotIn("lb", account)

    def test_game_rules_dialog_content_is_localized(self):
        dialog = self.page.ids["game-rules-dialog"]
        keys = {
            element.attrs["data-i18n"] for element in descendants(dialog)
            if "data-i18n" in element.attrs
        }
        self.assertIn("gameRules", keys)
        self.assertIn("rulesRetry", keys)
        self.assertEqual(dialog.attrs.get("aria-labelledby"), "game-rules-title")
        self.assertIn("game-rules-content", self.page.ids)
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                locale = json.loads(path.read_text())
                self.assertFalse(keys - locale["ui"].keys())
                self.assertNotIn("rulesLearn", locale["ui"])
                guide = path.parents[1] / "game_rules" / f"{path.stem}.md"
                self.assertTrue(guide.read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    unittest.main()
