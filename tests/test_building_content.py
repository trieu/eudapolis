import pytest

from backend.services.building_content import (
    localize_building_content,
    validate_activities,
    validate_history,
)


@pytest.mark.parametrize("activities", [
    {"english": ["Read"]},
    {"en": [""]},
    {"en": [3]},
    {"en": "Read"},
])
def test_invalid_activities_are_rejected(activities):
    with pytest.raises(ValueError):
        validate_activities(activities)


@pytest.mark.parametrize("history", [
    {"events": "1900"},
    {"events": [{"date": "1900", "description": {"en": "Opened"}}]},
    {"events": [{"date": "", "description": {"en": "Opened"}, "source": "Archive"}]},
    {"events": [{"date": "1900", "description": {}, "source": "Archive"}]},
    {"events": [{"date": "1900", "description": {"en": " "}, "source": "Archive"}]},
    {"events": [{"date": "1900", "description": {"en": "Opened"}, "source": ""}]},
])
def test_invalid_history_is_rejected(history):
    with pytest.raises(ValueError):
        validate_history(history)


def test_localization_does_not_fall_back_to_another_language():
    activities = {"en": ["Read"]}
    history = {"events": [{"date": "1900", "description": {"en": "Opened"}, "source": "Archive"}]}
    assert localize_building_content(activities, history, "vi") == ([], [])
