"""The seed registry.yaml must parse and conform to its schema."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pytest  # noqa: E402
from _registry import check_registry, load_registry  # noqa: E402


def test_registry_parses():
    data = load_registry()
    assert isinstance(data["logos"], list)
    assert isinstance(data["denylist"], list)


def test_registry_conforms():
    problems = check_registry(load_registry())
    assert problems == [], "registry.yaml problems:\n" + "\n".join(problems)


CLUB = {
    "id": "sample-club",
    "class": "sailing-club",
    "displayName": "Sample Club",
    "source": "https://example.test/",
    "sourceKind": "direct",
    "position": {"lat": 53.3925, "lng": -6.0664},
    "positionSource": "https://example.test/contact",
}


def _problems(**changes) -> list[str]:
    entry = copy.deepcopy(CLUB) | changes
    return check_registry({"logos": [{k: v for k, v in entry.items() if v is not None}]})


def test_position_accepted_on_clubs_and_venues():
    assert _problems() == []
    assert _problems(**{"class": "venue"}) == []
    assert _problems(position={"lat": 53, "lng": -6}) == []
    assert _problems(position=None, positionSource=None) == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"class": "sponsor"}, "position is only allowed on class"),
        ({"class": "regatta"}, "position is only allowed on class"),
        ({"positionSource": None}, "position requires a positionSource"),
        ({"positionSource": " "}, "position requires a positionSource"),
        ({"position": None}, "positionSource given without a position"),
        ({"position": {"lat": 53.3925}}, "exactly lat and lng"),
        ({"position": {"lat": 53.3925, "lon": -6.0664}}, "exactly lat and lng"),
        ({"position": [53.3925, -6.0664]}, "exactly lat and lng"),
        ({"position": {"lat": "53.3925", "lng": -6.0664}}, "lat must be a number"),
        ({"position": {"lat": 53.3925, "lng": True}}, "lng must be a number"),
        ({"position": {"lat": 90.1, "lng": -6.0664}}, "lat must be between"),
        ({"position": {"lat": 53.3925, "lng": -180.1}}, "lng must be between"),
        ({"position": {"lat": float("nan"), "lng": -6.0664}}, "lat must be between"),
    ],
)
def test_bad_position_rejected(changes, expected):
    (problem,) = _problems(**changes)
    assert expected in problem
