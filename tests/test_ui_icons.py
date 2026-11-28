"""Verify panel and dialog icons remain decorative and survive translation."""

import json
import re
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

    def test_mobile_viewport_and_css_foundations_are_present(self):
        markup = (Path(__file__).resolve().parents[1] / "public/index.html").read_text()
        stylesheet = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        script = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        self.assertIn('width=device-width, initial-scale=1, viewport-fit=cover', markup)
        self.assertIn('overflow-x: hidden;', stylesheet)
        self.assertIn('touch-action: manipulation;', stylesheet)
        self.assertIn('font-size: 16px;', stylesheet)
        self.assertIn('visualViewport?.addEventListener("resize"', script)

    def test_city_section_is_visible_and_video_is_hidden(self):
        markup = (Path(__file__).resolve().parents[1] / "public/index.html").read_text()
        stylesheet = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        city_section = markup.index('id="city-section"')
        city_tag = markup[markup.rfind("<section", 0, city_section):markup.index(">", city_section)]
        video_section = markup.index('id="city-video-section"')
        video_tag = markup[markup.rfind("<section", 0, video_section):markup.index(">", video_section)]
        self.assertNotIn(" hidden", city_tag)
        self.assertIn(" hidden", video_tag)
        self.assertIn("#city-video-section", stylesheet)
        self.assertIn("display: none !important;", stylesheet.split("#city-video-section", 1)[1].split("}", 1)[0])

    def test_analytics_consent_is_a_separate_labeled_account_preference(self):
        checkbox = self.page.ids["analytics-consent"]
        self.assertEqual(checkbox.attrs.get("type"), "checkbox")
        self.assertEqual(checkbox.parent.tag, "label")
        self.assertEqual(checkbox.parent.attrs.get("for"), "analytics-consent")
        self.assertEqual(checkbox.parent.parent.tag, "fieldset")
        self.assertEqual(checkbox.parent.parent.parent.attrs.get("id"), "profile-preferences")

    def test_first_visit_analytics_prompt_has_explicit_allow_and_decline_actions(self):
        banner = self.page.ids["analytics-consent-banner"]
        self.assertEqual(banner.tag, "section")
        self.assertIn("hidden", banner.attrs)
        self.assertEqual(self.page.ids["analytics-consent-banner-title"].attrs.get("data-i18n"), "analyticsConsentPromptTitle")
        self.assertEqual(self.page.ids["analytics-consent-accept"].attrs.get("type"), "button")
        self.assertEqual(self.page.ids["analytics-consent-decline"].attrs.get("type"), "button")
        self.assertEqual(self.page.ids["analytics-consent-accept"].attrs.get("data-i18n"), "analyticsConsentAllow")
        self.assertEqual(self.page.ids["analytics-consent-decline"].attrs.get("data-i18n"), "analyticsConsentDecline")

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
            "notification-dialog": "bi-info-circle",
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

    def test_notification_dialog_has_localized_message_and_close_action(self):
        dialog = self.page.ids["notification-dialog"]
        self.assertEqual(dialog.attrs.get("aria-labelledby"), "notification-dialog-title")
        self.assertEqual(dialog.attrs.get("aria-describedby"), "notification-dialog-message")
        self.assertIn("notification-dialog-message", self.page.ids)
        close = self.page.ids["notification-dialog-close"]
        self.assertTrue(any(child.attrs.get("data-i18n") == "closeHistory" for child in descendants(close)))

    def test_simulation_results_dialog_is_bounded_and_scrolls_safely(self):
        css = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        start = css.index(".history-dialog.simulation-dialog {")
        end = css.index("\n}", start) + 2
        dialog_styles = css[start:end]

        self.assertIn("inset: 5%;", dialog_styles)
        self.assertIn("width: auto;", dialog_styles)
        self.assertIn("max-width: 1180px;", dialog_styles)
        self.assertIn("max-height: 90vh;", dialog_styles)
        self.assertIn("overflow: auto;", dialog_styles)
        self.assertIn("overscroll-behavior: contain;", dialog_styles)
        self.assertIn(".history-dialog.simulation-dialog > .history-header", css)

    def test_leaderboard_result_dialog_is_wide_and_building_icons_are_styled(self):
        css = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        start = css.index(".history-dialog.leaderboard-result-dialog {")
        end = css.index("\n}", start) + 2
        dialog_styles = css[start:end]

        self.assertIn("width: min(94vw, 1080px);", dialog_styles)
        self.assertIn("max-height: min(90vh, 960px);", dialog_styles)
        self.assertIn("overflow: auto;", dialog_styles)
        self.assertIn(".leaderboard-result-building-icon", css)
        self.assertIn(".leaderboard-result-building-count", css)

    def test_simulation_summary_header_has_compact_mobile_layouts(self):
        css = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        mobile = css.split("@media (max-width: 600px) {", 1)[1].split("\n.run #pal", 1)[0]
        narrow = css.split("@media (max-width: 380px) {", 1)[1].split(
            "@media (prefers-reduced-motion: reduce)", 1
        )[0]

        self.assertIn("grid-template-columns: minmax(0, 1fr) minmax(5rem, 6rem);", mobile)
        self.assertIn("overflow-wrap: anywhere;", mobile)
        self.assertIn("grid-template-columns: minmax(0, 1fr);", narrow)
        self.assertIn(".simulation-summary-score p", narrow)

    def test_account_mode_buttons_have_bootstrap_icons(self):
        expected = {
            "modal-login": "bi-box-arrow-in-right",
            "modal-register": "bi-person-plus",
            "modal-google": "bi-google",
        }
        for button_id, icon_class in expected.items():
            with self.subTest(button_id=button_id):
                button = self.page.ids[button_id]
                icons = [
                    child for child in descendants(button)
                    if icon_class in child.attrs.get("class", "").split()
                ]
                self.assertEqual(len(icons), 1)
                self.assertEqual(icons[0].attrs.get("aria-hidden"), "true")

    def test_profile_details_rendering_defines_an_icon_for_each_field(self):
        source_root = Path(__file__).resolve().parents[1] / "public"
        source = "".join(
            (source_root / path).read_text()
            for path in ("app.js", "mapview.js", "building-models/BuildingMarkerLayer.js")
        )
        for icon_class in (
            "bi-person", "bi-fingerprint", "bi-envelope", "bi-shield-check",
            "bi-calendar3", "bi-bar-chart", "bi-trophy",
        ):
            with self.subTest(icon_class=icon_class):
                self.assertIn(icon_class, source)

    def test_map_legend_uses_semantic_bootstrap_icons(self):
        legend = self.page.ids["city-section"]
        icons = {
            child.attrs.get("class", "").split()[1]
            for child in descendants(legend)
            if "legend-icon" in child.attrs.get("class", "").split()
        }
        self.assertEqual(
            icons,
            {"bi-droplet-fill", "bi-shield-fill-check", "bi-buildings-fill", "bi-tree-fill"},
        )
        for child in descendants(legend):
            if "legend-icon" in child.attrs.get("class", "").split():
                self.assertEqual(child.attrs.get("aria-hidden"), "true")

    def test_map_legend_has_localized_accessible_label(self):
        legend = self.page.ids["city-section"]
        map_legend = next(
            element for element in descendants(legend)
            if "map-legend" in element.attrs.get("class", "").split()
        )
        self.assertEqual(map_legend.attrs.get("data-i18n-aria-label"), "mapLegend")

    def test_building_details_dialog_includes_city_metrics_and_building_impacts(self):
        dialog = self.page.ids["building-details-dialog"]
        self.assertEqual(dialog.attrs.get("aria-labelledby"), "building-details-title")
        for element_id in (
            "building-details-name", "building-details-facts", "building-details-metrics",
            "building-details-impacts", "building-details-remove", "building-details-remove-warning",
        ):
            self.assertIn(element_id, self.page.ids)
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        self.assertIn("onBuildingSelected:", source)
        self.assertIn("building.impactScores", source)

    def test_city_canvas_has_catalog_icon_overlay_and_hover_labels(self):
        city = self.page.ids["city-section"]
        map_stage = next(
            element for element in descendants(city)
            if "map-stage" in element.attrs.get("class", "").split()
        )
        self.assertIn("city3d", {element.attrs.get("id") for element in descendants(map_stage)})
        markers = self.page.ids["city-building-markers"]
        self.assertIn(markers, list(descendants(map_stage)))
        self.assertEqual(markers.attrs.get("aria-hidden"), "true")

        source_root = Path(__file__).resolve().parents[1] / "public"
        source = "".join(
            (source_root / path).read_text()
            for path in ("app.js", "mapview.js", "building-models/BuildingMarkerLayer.js")
        )
        for marker in ("worldToScreen", "definition.icon", "city-building-marker-label",
                       "is-hovered", "MIN_MAP_PITCH"):
            with self.subTest(marker=marker):
                self.assertIn(marker, source)

    def test_energy_card_has_accessible_balance_and_low_energy_feedback(self):
        card = self.page.ids["energy-card"]
        self.assertIn("energy-card", card.attrs.get("class", "").split())
        self.assertEqual(card.attrs.get("aria-labelledby"), "energy-card-title")
        energy_value = self.page.ids["en"]
        self.assertEqual(energy_value.attrs.get("aria-live"), "polite")
        icon = next(
            element for element in descendants(card)
            if "bi-lightning-charge-fill" in element.attrs.get("class", "").split()
        )
        self.assertEqual(icon.attrs.get("aria-hidden"), "true")
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        styles = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        self.assertIn('toggleClass("energy-card-low", energy < 2)', source)
        self.assertIn(".energy-card.energy-card-low", styles)
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                self.assertTrue(json.loads(path.read_text())["ui"]["energyCardHint"])

    def test_simulation_actions_are_centered_grouped_and_responsive(self):
        controls = next(
            element for element in descendants(self.page.ids["simulation-section"])
            if "simulation-actions" in element.attrs.get("class", "").split()
        )
        self.assertEqual(controls.attrs.get("role"), "group")
        self.assertEqual(controls.attrs.get("data-i18n-aria-label"), "simulationActions")
        button_ids = {"history-open", "simulation-results-open", "fin"}
        buttons = [
            element for element in descendants(controls)
            if element.tag == "button"
        ]
        self.assertEqual({button.attrs.get("id") for button in buttons}, button_ids)
        self.assertTrue(all(any(
            child.tag == "span" and child.attrs.get("data-i18n")
            for child in descendants(button)
        ) for button in buttons))
        css = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        self.assertIn("justify-content: center;", css[css.index(".simulation-actions {"):css.index(".simulation-summary-card {")])
        self.assertIn(".simulation-actions #fin { flex: 1 1 100%; }", css)
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                self.assertTrue(json.loads(path.read_text())["ui"]["simulationActions"])

    def test_simulation_summary_lists_missing_essential_buildings_in_each_locale(self):
        html = (Path(__file__).resolve().parents[1] / "public/index.html").read_text()
        start = html.index('<script id="simulation-summary-template"')
        end = html.index("</script>", start)
        template = html[start:end]
        self.assertIn("{{#each missingBuildings}}", template)
        for icon in ("bi-building-check", "bi-building-add"):
            self.assertIn(f'<i class="bi {icon}" aria-hidden="true"></i>', template)
        app = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        self.assertIn("simulationSummary.essential_infrastructure", app)
        self.assertIn("missingBuildings", app)
        expected = {
            "essentialBuildingsTitle", "essentialServicesSufficient",
            "essentialBuildingsNoRecommendation", "infrastructureCapacityGap",
            "infrastructurePriorityCritical", "infrastructurePriorityHigh",
            "infrastructurePriorityMedium", "infrastructurePriorityLow",
            "infrastructureWater", "infrastructureFood", "infrastructureEnergy",
            "infrastructureWastewater", "infrastructureWaste", "infrastructureHousing",
            "infrastructureHealthcare", "infrastructureEmergencyResponse",
            "infrastructureTransportation", "infrastructureEducation",
            "infrastructurePublicSafety", "infrastructureGreenSpace",
            "infrastructureRiverCrossing",
        }
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                locale = json.loads(path.read_text())
                self.assertTrue(expected <= locale["ui"].keys())

    def test_simulation_generated_media_uses_centered_image_and_bootstrap_loading_icon(self):
        html = (Path(__file__).resolve().parents[1] / "public/index.html").read_text()
        start = html.index('<script id="simulation-summary-template"')
        end = html.index("</script>", start)
        template = html[start:end]
        self.assertIn(
            '<i class="bi bi-arrow-repeat simulation-summary-image-generating"',
            template,
        )
        self.assertIn(
            '<i class="bi bi-exclamation-triangle simulation-summary-image-error"',
            template,
        )
        css = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        image_rule = css[
            css.index(".simulation-summary-generated-media > img {"):
            css.index(".simulation-summary-image-status {")
        ]
        self.assertIn("width: 100%;", image_rule)
        self.assertIn("aspect-ratio: 16 / 9;", image_rule)
        self.assertIn("object-fit: contain;", image_rule)
        self.assertIn("justify-items: center;", css[
            css.index(".simulation-summary-generated-media {"):
            css.index(".simulation-summary-generated-media > figcaption {")
        ])

    def test_map_help_documents_building_inspection_and_removal_in_each_language(self):
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                ui = json.loads(path.read_text())["ui"]
                for key in ("mapPanHelp", "mapRotateHelp"):
                    self.assertTrue(ui[key])
                    self.assertTrue("remove" in ui[key].lower() or "xóa" in ui[key].lower())

    def test_building_removal_is_only_available_from_the_details_dialog(self):
        root = Path(__file__).resolve().parents[1]
        dialog = self.page.ids["building-details-dialog"]
        remove_button = self.page.ids["building-details-remove"]
        danger_zone = self.page.ids["building-details-danger-title"].parent.parent.parent
        self.assertNotIn("hidden", remove_button.attrs)
        self.assertEqual(remove_button.attrs.get("aria-describedby"), "building-details-remove-warning")
        self.assertEqual(self.page.ids["building-details-remove-warning"].attrs.get("role"), "note")
        self.assertIn("building-details-remove-warning", {
            description for description in danger_zone.attrs.get("aria-describedby", "").split()
        })
        self.assertEqual(danger_zone.tag, "section")
        styles = (root / "public/app.css").read_text()
        self.assertIn(".building-details-danger-zone {", styles)
        self.assertIn("background: #b91c1c;", styles)
        for filename in ("public/index.html", "public/app.js", "public/app.css"):
            source = (root / filename).read_text()
            self.assertNotIn("remove-building-mode", source)
            self.assertNotIn("remove-mode-notice", source)
        self.assertIn("buildingRemovalWarning", (root / "public/app.js").read_text())
        self.assertEqual(dialog.tag, "dialog")

    def test_language_change_persists_preference_and_reloads_without_waiting_for_network(self):
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        start = source.index("      handleLanguageChange()")
        end = source.index("      async initialize()", start)
        handler = source[start:end]

        self.assertIn('localStorage.setItem("eudapolis.language", requestedLanguage)', handler)
        self.assertIn('reloadUrl.searchParams.set("language", requestedLanguage)', handler)
        self.assertIn("writeProgressShadow(gameSnapshot(), progressLastAttempt)", handler)
        self.assertIn("window.location.reload()", handler)
        self.assertLess(
            handler.index('reloadUrl.searchParams.set("language", requestedLanguage)'),
            handler.index("window.location.reload()"),
        )
        self.assertNotIn("await flushGameProgress()", handler)
        self.assertNotIn("await loadLanguage(requestedLanguage)", handler)
        self.assertIn('searchParams.get("language")', source)
        self.assertNotIn('if (run || tq || !requestedLanguage', handler)

    def test_lesson_locales_use_lesson_wording_and_keys(self):
        lesson_keys = ("chooseLesson", "lessonNumber", "lessonTitle")
        copy_keys = ("stepStart", "chooseLesson", "lowEnergy", "lessonNumber", "lessonTitle", "needThreePoints")
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                ui = json.loads(path.read_text())["ui"]
                for key in lesson_keys:
                    self.assertIn(key, ui)
                for key in ("chooseBook", "bookNumber", "bookTitle"):
                    self.assertNotIn(key, ui)
                for key in copy_keys:
                    self.assertNotRegex(ui[key].lower(), r"\bbooks?\b")
                    self.assertNotIn("sách", ui[key].lower())

    def test_lesson_reader_and_quiz_use_accessible_bootstrap_icons(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "public/app.js").read_text()
        source += (root / "public/index.html").read_text()
        for icon_class in (
            "bi-journal-richtext", "bi-tag-fill", "bi-lightbulb-fill",
            "bi-bookmark-check-fill", "bi-pencil-square", "bi-journal-plus",
            "bi-patch-question-fill", "bi-journal-check", "bi-list-ol",
            "bi-question-circle-fill", "bi-circle", "bi-arrow-repeat",
            "bi-arrow-right-circle-fill", "bi-trophy-fill",
            "bi-lightning-charge-fill", "bi-unlock-fill",
            "bi-chat-left-text-fill", "bi-journal-bookmark-fill", "bi-journal-x",
        ):
            with self.subTest(icon_class=icon_class):
                self.assertIn(icon_class, source)
        self.assertIn('role="progressbar"', source)
        self.assertIn('aria-pressed="{{selected}}"', source)
        self.assertIn('aria-live="polite"', source)

        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                ui = json.loads(path.read_text())["ui"]
                self.assertTrue(ui["lessonKeyIdeas"])
                self.assertTrue(ui["checkingAnswer"])

    def test_building_category_unlocks_use_icons_for_summary_and_list_items(self):
        details = self.page.ids["building-category-unlocks"]
        icons = [
            element for element in descendants(details)
            if element.tag == "i"
        ]
        icon_classes = {
            icon_class
            for icon in icons
            for icon_class in icon.attrs.get("class", "").split()
            if icon_class.startswith("bi-")
        }
        self.assertIn("bi-unlock-fill", icon_classes)
        self.assertIn("bi-chevron-down", icon_classes)
        hint = next(
            element for element in descendants(details)
            if "building-category-hint" in element.attrs.get("class", "").split()
        )
        self.assertIn("bi-hand-index-thumb-fill", hint.children[0].attrs.get("class", ""))
        for icon in icons:
            self.assertEqual(icon.attrs.get("aria-hidden"), "true")

        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        for icon_class in (
            "bi-house", "bi-shop", "bi-building-gear", "bi-signpost-2", "bi-bus-front",
            "bi-tree", "bi-heart-pulse", "bi-mortarboard", "bi-people",
            "bi-palette", "bi-droplet", "bi-recycle", "bi-lightning-charge",
            "bi-life-preserver", "bi-shield-check", "bi-basket", "bi-water",
            "bi-tree-fill", "bi-wifi", "bi-building", "bi-buildings", "bi-grid",
            "bi-building-fill", "bi-check-circle-fill",
        ):
            with self.subTest(icon_class=icon_class):
                self.assertIn(icon_class, source)
        self.assertIn("building-category-badge-icon", source)
        self.assertIn("building-category-badge-selected", source)
        self.assertIn("aria-hidden", source[source.index("const categoryBadges"):source.index('$("#building-selection")')])

    def test_quiz_render_does_not_disable_language_selector(self):
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        start = source.index("    function renderQuizQuestion(")
        end = source.index("    function renderQuizFeedback()", start)
        self.assertNotIn('#language-select").prop("disabled", true)', source[start:end])

    def test_lesson_cards_show_unlock_previews(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "public/app.js").read_text()
        markup = (root / "public/index.html").read_text()
        for marker in ("lessonUnlockData", "lessonUnlockPass", "lessonUnlockEarned", "lessonUnlockMissed"):
            with self.subTest(marker=marker):
                self.assertIn(marker, source)
        for marker in ("lesson-cards-template", "lesson-unlock-buildings", "lesson-unlock-none"):
            with self.subTest(marker=marker):
                self.assertIn(marker, markup)

    def test_reset_view_is_next_to_rotate_and_separate_from_zoom_controls(self):
        city = self.page.ids["city-section"]
        toolbar = next(
            element for element in descendants(city)
            if "map-toolbar" in element.attrs.get("class", "").split()
        )
        view_actions = next(
            element for element in descendants(toolbar)
            if "map-view-actions" in element.attrs.get("class", "").split()
        )
        action_ids = {
            element.attrs.get("id") for element in descendants(view_actions)
            if element.attrs.get("id")
        }
        self.assertEqual(action_ids, {"map-mode", "map-mode-label", "camera-reset"})
        secondary_actions = next(
            element for element in descendants(toolbar)
            if "map-action-group" in element.attrs.get("class", "").split()
        )
        self.assertEqual(
            {
                element.attrs.get("id") for element in descendants(secondary_actions)
                if element.attrs.get("id")
            },
            {"city-screenshot-download", "zoom-in", "zoom-out"},
        )
        reset = self.page.ids["camera-reset"]
        self.assertTrue(any("bi-arrow-counterclockwise" in child.attrs.get("class", "").split()
                            for child in descendants(reset)))
        self.assertTrue(any(child.attrs.get("data-i18n") == "resetView"
                            for child in descendants(reset)))

    def test_mobile_map_controls_are_compact_icons_with_a_larger_viewport(self):
        expected_zoom_icons = {
            "zoom-in": "bi-zoom-in",
            "zoom-out": "bi-zoom-out",
        }
        for button_id, icon_class in expected_zoom_icons.items():
            with self.subTest(button_id=button_id):
                button = self.page.ids[button_id]
                icons = [
                    child for child in descendants(button)
                    if icon_class in child.attrs.get("class", "").split()
                ]
                self.assertEqual(len(icons), 1)
                self.assertEqual(icons[0].attrs.get("aria-hidden"), "true")
                self.assertEqual(button.attrs.get("data-i18n-aria-label"),
                                 "zoomIn" if button_id == "zoom-in" else "zoomOut")

        stylesheet = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        mobile_rules = stylesheet.rsplit("@media (max-width: 767px) {", 1)[1].split(
            "@media (max-width: 767px) and (max-height: 500px)", 1
        )[0]
        self.assertIn("height: clamp(400px, 58dvh, 560px)", mobile_rules)
        self.assertIn("grid-template-columns: minmax(0, 1fr) auto", mobile_rules)
        self.assertIn("width: 44px;", mobile_rules)
        self.assertIn("flex-wrap: nowrap;", mobile_rules)
        self.assertIn("clip-path: inset(50%);", mobile_rules)

    def test_account_actions_and_leaderboard_are_separate(self):
        account = {element.attrs.get("id") for element in descendants(self.page.ids["account-section"])}
        leaderboard = {element.attrs.get("id") for element in descendants(self.page.ids["leaderboard-section"])}
        self.assertTrue({"account-register", "account-login", "account-profile", "account-logout"} <= account)
        self.assertNotIn("account-google", account)
        self.assertTrue({"lb", "leaderboard-refresh", "leaderboard-prev", "leaderboard-next"} <= leaderboard)
        self.assertNotIn("lb", account)
        main_actions = self.page.ids["account-main-actions"]
        self.assertIn("account-main-actions", main_actions.attrs.get("id", ""))
        self.assertIn("account-register", {element.attrs.get("id") for element in descendants(main_actions)})
        self.assertIn("account-login", {element.attrs.get("id") for element in descendants(main_actions)})
        self.assertIn("account-profile", {element.attrs.get("id") for element in descendants(main_actions)})
        self.assertIn("account-logout", {element.attrs.get("id") for element in descendants(main_actions)})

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

    def test_content_loading_dialog_is_accessible_and_localized(self):
        dialog = self.page.ids["content-loading-dialog"]
        self.assertEqual(dialog.attrs.get("aria-labelledby"), "content-loading-title")
        self.assertEqual(dialog.attrs.get("aria-describedby"), "content-loading-message")
        self.assertTrue(any(
            "bi-arrow-repeat" in child.attrs.get("class", "").split()
            and child.attrs.get("aria-hidden") == "true"
            for child in descendants(dialog)
        ))
        keys = {
            element.attrs["data-i18n"]
            for element in descendants(dialog)
            if "data-i18n" in element.attrs
        }
        self.assertEqual(
            keys,
            {"loadingContentTitle", "loadingContentHelp", "loadingContent"},
        )
        self.assertTrue(any(
            element.attrs.get("data-i18n-aria-label") == "loadingContentProgress"
            for element in descendants(dialog)
        ))
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                locale = json.loads(path.read_text())
                self.assertTrue(keys <= locale["ui"].keys())
                self.assertIn("loadingContentProgress", locale["ui"])

    def test_low_energy_dialog_is_accessible_and_localized(self):
        dialog = self.page.ids["low-energy-dialog"]
        self.assertEqual(dialog.attrs.get("role"), "alertdialog")
        self.assertEqual(dialog.attrs.get("aria-labelledby"), "low-energy-title")
        self.assertEqual(dialog.attrs.get("aria-describedby"), "low-energy-message")
        self.assertTrue(any(
            "bi-lightning-charge" in child.attrs.get("class", "").split()
            and child.attrs.get("aria-hidden") == "true"
            for child in descendants(dialog)
        ))
        keys = {
            element.attrs["data-i18n"]
            for element in descendants(dialog)
            if "data-i18n" in element.attrs
        }
        expected = {
            "lowEnergyTitle", "lowEnergyCurrent", "lowEnergyEarnGuidance",
            "lowEnergyRefundGuidance", "lowEnergyGoToLessons", "lowEnergyDismiss",
        }
        self.assertEqual(keys, expected)
        self.assertTrue({"low-energy-lessons", "low-energy-dismiss"} <= {
            element.attrs.get("id") for element in descendants(dialog)
        })
        for path in (Path(__file__).resolve().parents[1] / "data/locales").glob("*.json"):
            with self.subTest(locale=path.name):
                locale = json.loads(path.read_text())
                self.assertTrue(expected <= locale["ui"].keys())

    def test_low_energy_modal_is_shown_only_below_two_energy(self):
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        start = source.index("    function showLowEnergyGuidance")
        end = source.index("    const categoryLesson", start)
        logic = source[start:end]
        self.assertIn("energy >= 2", logic)
        self.assertIn("lowEnergyDialogShown", logic)
        self.assertIn("dialog.showModal()", logic)

    def test_low_energy_guidance_reopens_from_palette_building_selection(self):
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        start = source.index("    function selectPaletteBuilding(")
        end = source.index("    function openLessonBook(", start)
        selection = source[start:end]
        self.assertIn("if (energy < 2) showLowEnergyGuidance(true)", selection)

        start = source.index("    function handleGameAction(event)")
        end = source.index("    // ── Century simulation", start)
        handler = source[start:end]
        self.assertIn('button.closest("#pal")', handler)
        self.assertIn("selectPaletteBuilding(data.t)", handler)

    def test_low_energy_dialog_is_not_opened_by_general_interface_renders(self):
        source = (Path(__file__).resolve().parents[1] / "public/app.js").read_text()
        start = source.index("    function renderInterface()")
        end = source.index("    function renderBuildingMenu()", start)
        self.assertNotIn("showLowEnergyGuidance(", source[start:end])

    def test_content_loading_dialog_is_centered_and_fits_small_viewports(self):
        stylesheet = (Path(__file__).resolve().parents[1] / "public/app.css").read_text()
        css_rules = re.findall(r"([^{}]+)\{([^{}]*)\}", stylesheet)
        dialog_rules = [
            declarations
            for selectors, declarations in css_rules
            if ".content-loading-dialog" in {selector.strip() for selector in selectors.split(",")}
        ]
        rules = next(rule for rule in dialog_rules if "position: fixed;" in rule)

        self.assertIn("position: fixed", rules)
        self.assertIn("inset: 50% auto auto 50%", rules)
        self.assertIn("transform: translate(-50%, -50%)", rules)
        self.assertIn("width: min(calc(100vw - 2rem), 430px)", rules)
        self.assertIn("max-height: calc(100dvh - 2rem)", rules)
        self.assertIn("overflow-y: auto", rules)
        backdrop = next(
            declarations
            for selectors, declarations in css_rules
            if ".content-loading-dialog::backdrop"
            in {selector.strip() for selector in selectors.split(",")}
        )
        self.assertIn("radial-gradient(", backdrop)
        self.assertIn("linear-gradient(", backdrop)
        self.assertIn("backdrop-filter: blur(10px) saturate(140%)", backdrop)


class AdminIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = PageParser()
        cls.page.feed((Path(__file__).resolve().parents[1] / "public/admin.html").read_text())

    def test_admin_mobile_menu_is_accessible_and_scroll_safe(self):
        markup = (Path(__file__).resolve().parents[1] / "public/admin.html").read_text()
        stylesheet = (Path(__file__).resolve().parents[1] / "public/admin.css").read_text()
        script = (Path(__file__).resolve().parents[1] / "public/admin.js").read_text()
        self.assertIn('aria-controls="adminSidebar"', markup)
        self.assertIn('aria-expanded="false"', markup)
        self.assertIn('overflow: hidden;', stylesheet)
        self.assertIn("aria-expanded', 'true'", script)
        self.assertIn("admin-mobile-menu-open", script)

    def _admin_buttons_have_bootstrap_icons(self):
        buttons = [
            element for element in descendants(self.page.root)
            if element.tag == "button"
        ]
        self.assertTrue(buttons)
        for button in buttons:
            with self.subTest(button_id=button.attrs.get("id", "anonymous")):
                self.assertTrue(
                    any(any(token.startswith("bi-") for token in child.attrs.get("class", "").split())
                        for child in descendants(button))
                )

    def test_admin_tables_share_accessible_responsive_structure(self):
        tables = [
            element for element in descendants(self.page.root)
            if element.tag == "table"
        ]
        self.assertEqual(len(tables), 4)
        for table in tables:
            with self.subTest(table_id=table.attrs.get("id")):
                self.assertIn("admin-table", table.attrs.get("class", "").split())
                self.assertTrue(any(child.tag == "caption" for child in descendants(table)))
                headers = [child for child in descendants(table) if child.tag == "th"]
                self.assertTrue(headers)
                self.assertTrue(all(header.attrs.get("scope") == "col" for header in headers))
                self.assertEqual(table.parent.attrs.get("role"), "region")

        admin_html = (Path(__file__).resolve().parents[1] / "public/admin.html").read_text()
        profile_template = admin_html.split('id="admin-template-profiles-table"', 1)[1].split("</script>", 1)[0]
        profile_rows = profile_template.split("{{else}}", 1)[0].split("{{#each items}}", 1)[1]
        self.assertEqual(profile_rows.count("<td"), 10)
        self.assertIn("{{stateRevision}}", profile_rows)
        self.assertIn("{{statusMarkup}}", profile_rows)
        self.assertIn("{{lastLoginAt}}", profile_rows)

    def test_building_and_lesson_filters_share_responsive_catalog_layout(self):
        wrappers = [
            element for element in descendants(self.page.root)
            if "admin-catalog-filters" in element.attrs.get("class", "").split()
        ]
        self.assertEqual(len(wrappers), 2)
        for wrapper in wrappers:
            self.assertIn("grid-cols-2", wrapper.attrs.get("class", "").split())
            self.assertIn("sm:flex", wrapper.attrs.get("class", "").split())

        for filter_id in (
            "lessonStatusFilter", "lessonDifficultyFilter", "lessonLanguageFilter",
            "buildingLanguageFilter", "buildingCategoryPurposeCodeFilter", "buildingCreatorFilter",
        ):
            filter_element = self.page.ids[filter_id]
            self.assertTrue(filter_element.attrs.get("aria-controls"))
            parent = filter_element.parent
            while parent and "admin-catalog-filters" not in parent.attrs.get("class", "").split():
                parent = parent.parent
            self.assertIsNotNone(parent, filter_id)

    def test_admin_section_headings_have_bootstrap_icons(self):
        headings = [
            element for element in descendants(self.page.root)
            if element.tag == "h1"
        ]
        self.assertEqual(len(headings), 4)
        for heading in headings:
            self.assertTrue(
                any(any(token.startswith("bi-") for token in child.attrs.get("class", "").split())
                    for child in descendants(heading))
            )

    def test_admin_dynamic_actions_have_bootstrap_icons(self):
        source = (Path(__file__).resolve().parents[1] / "public/admin.js").read_text()
        template_markup = (Path(__file__).resolve().parents[1] / "public/admin.html").read_text()
        for icon_class in ("bi-pencil-square", "bi-trash3", "bi-eye", "bi-key"):
            with self.subTest(icon_class=icon_class):
                self.assertIn(icon_class, source + template_markup)
        self.assertIn("adminDeleteModal", source)
        self.assertNotIn("window.confirm", source)
        self.assertIn("btn-danger", source)

    def test_password_reset_modal_is_admin_only_and_confirms_new_password(self):
        modal = self.page.ids["resetPasswordModal"]
        self.assertEqual(modal.attrs.get("data-required-role"), "admin")
        for element_id in ("resetPasswordValue", "resetPasswordConfirm"):
            field = self.page.ids[element_id]
            with self.subTest(element_id=element_id):
                self.assertEqual(field.attrs.get("type"), "password")
                self.assertEqual(field.attrs.get("autocomplete"), "new-password")
                self.assertEqual(field.attrs.get("minlength"), "12")
        self.assertEqual(self.page.ids["resetPasswordError"].attrs.get("role"), "alert")

        source = (Path(__file__).resolve().parents[1] / "public/admin.js").read_text()
        self.assertIn("/reset-password", source)
        self.assertIn("confirmPassword", source)
        self.assertIn("has_local_password", source)

    def test_admin_search_and_account_profile_controls_are_wired(self):
        source = (Path(__file__).resolve().parents[1] / "public/admin.js").read_text()
        self.assertIn("globalSearchClear", source)
        self.assertIn("setAdminProfileDetails", source)
        self.assertIn("adminProfileModal", (Path(__file__).resolve().parents[1] / "public/admin.html").read_text())

    def test_player_snapshot_is_readonly_and_performance_report_is_rendered(self):
        admin_html = (Path(__file__).resolve().parents[1] / "public/admin.html").read_text()
        source = (Path(__file__).resolve().parents[1] / "public/admin.js").read_text()
        self.assertIn('id="playerDetailGameState"', admin_html)
        self.assertIn("readonly", admin_html)
        for marker in ("playerPerformanceMastery", "playerPerformanceScore", "renderPerformanceReport"):
            with self.subTest(marker=marker):
                self.assertIn(marker, source if marker == "renderPerformanceReport" else admin_html + source)

    def test_json_editors_have_accessible_format_validation_and_copy_controls(self):
        editable_fields = [
            element for element in descendants(self.page.root)
            if element.tag == "textarea" and "data-json-input" in element.attrs
        ]
        self.assertEqual(len(editable_fields), 9)
        for field in editable_fields:
            with self.subTest(field=field.attrs.get("id")):
                self.assertIn("aria-describedby", field.attrs)
                self.assertIn("data-json-label", field.attrs)
                self.assertTrue(
                    any("data-json-editor" in parent.attrs
                        for parent in self._ancestors(field))
                )
                actions = {
                    element.attrs.get("data-json-action")
                    for element in descendants(self.page.root)
                    if element.tag == "button"
                    and element.attrs.get("data-json-target") == field.attrs.get("id")
                }
                self.assertEqual(actions, {"format", "copy"})

        game_state = self.page.ids["playerDetailGameState"]
        self.assertIn("readonly", game_state.attrs)
        self.assertIn("disabled", self.page.ids["playerGameStateCopy"].attrs)
        source = (Path(__file__).resolve().parents[1] / "public/admin.js").read_text()
        self.assertIn("parseJsonField", source)
        self.assertIn("navigator.clipboard.writeText", source)

    @staticmethod
    def _ancestors(element):
        while element.parent is not None:
            yield element.parent
            element = element.parent


if __name__ == "__main__":
    unittest.main()
