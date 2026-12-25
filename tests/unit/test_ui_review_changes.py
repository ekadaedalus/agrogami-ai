"""The review form refuses corrections that change nothing (an empty correction still withholds the score)."""
import pytest
from agrogami.fixtures import scenarios
from agrogami.ui.app import effective_changes


@pytest.fixture
def event():
    return next(e for events in scenarios().values() for e in events if e.amount is not None)


def test_unchanged_or_empty_fields_are_dropped(event):
    assert effective_changes(event, "") == {}
    assert effective_changes(event, '{"ownership": "%s"}' % event.ownership) == {}
    assert effective_changes(event, '{"amount": "%s"}' % (event.amount * 1)) == {}
    assert effective_changes(event, '{"amount": "%.3f"}' % event.amount) == {}  # same value, different spelling


def test_real_and_unknown_fields_are_kept(event):
    other = "external" if event.ownership != "external" else "own"
    assert effective_changes(event, '{"ownership": "%s"}' % other) == {"ownership": other}
    assert effective_changes(event, '{"not_a_field": 1}') == {"not_a_field": 1}


@pytest.mark.parametrize("text", ["[1]", "not json", '"ownership"'])
def test_non_object_changes_are_invalid(event, text):
    with pytest.raises(ValueError):
        effective_changes(event, text)
