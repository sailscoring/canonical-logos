"""Shared helpers for loading and checking sources/registry.yaml.

registry.yaml is the curation decision (the hand-maintained canonical set).
Both the pipeline scripts and the tests load it through here so the schema is
defined in one place.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = REPO_ROOT / "sources" / "registry.yaml"
LOGOS_DIR = REPO_ROOT / "logos"
DATA_DIR = REPO_ROOT / "data"
MANIFEST_PATH = DATA_DIR / "manifest.json"
UNRESOLVED_PATH = DATA_DIR / "unresolved.json"
PROVENANCE_PATH = DATA_DIR / "provenance.json"

# A "venue" is a non-club racing location; a "sailing-club" is the club itself.
# A club is often the venue, but the scorer picks the club logo when configuring
# a venue, so the two are tracked as distinct classes. A "regatta" is a recurring
# regatta-series brand (Cork Week, Volvo Dún Laoghaire Regatta) — its stable mark,
# not the one-off year-stamped artwork, which belongs in a per-workspace library.
VALID_CLASSES = {"governing-body", "sailing-club", "class-assoc", "sponsor", "venue", "regatta"}
VALID_SOURCE_KINDS = {"brand-portal", "direct", "wikimedia"}
REQUIRED_FIELDS = {"id", "class", "displayName", "source", "sourceKind"}
# "ok" (default, absent) = meets the quality bar; "provisional" = sub-par but the
# best available, kept deliberately and flagged for replacement. The latter must
# carry a qualityNote explaining the limitation.
VALID_QUALITY = {"ok", "provisional"}
# Only an entity that is somewhere can have a position: a club or a venue, not a
# class association or a sponsor (nor a regatta, which may move between clubs).
POSITIONED_CLASSES = {"sailing-club", "venue"}
POSITION_LIMITS = {"lat": 90, "lng": 180}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalised_files(asset: dict[str, Any]) -> list[Path]:
    """The file(s) 02_normalise.py leaves for a provenance record, primary first."""
    eid = asset["id"]
    if asset["fetchedFormat"] == "svg":
        return [LOGOS_DIR / f"{eid}.svg"]
    return [LOGOS_DIR / f"{eid}.png", LOGOS_DIR / f"{eid}.small.png"]


def load_registry() -> dict[str, Any]:
    """Parse registry.yaml into {'logos': [...], 'denylist': [...]}."""
    data = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8")) or {}
    data.setdefault("logos", [])
    data.setdefault("denylist", [])
    return data


def check_position(entry: dict[str, Any]) -> list[str]:
    """Problems with an entry's optional position / positionSource. Empty == OK."""
    position = entry.get("position")
    source = entry.get("positionSource")
    if position is None:
        return ["positionSource given without a position"] if source is not None else []

    problems: list[str] = []
    if entry["class"] not in POSITIONED_CLASSES:
        problems.append(f"position is only allowed on class {sorted(POSITIONED_CLASSES)}")
    if not (isinstance(source, str) and source.strip()):
        problems.append("position requires a positionSource")

    if not isinstance(position, dict) or position.keys() != POSITION_LIMITS.keys():
        problems.append("position must be a mapping of exactly lat and lng")
        return problems
    for key, limit in POSITION_LIMITS.items():
        value = position[key]
        # bool is an int in Python, so `lat: yes` would otherwise pass as 1.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            problems.append(f"position {key} must be a number")
        elif not -limit <= value <= limit:
            problems.append(f"position {key} must be between -{limit} and {limit}")
    return problems


def check_registry(data: dict[str, Any]) -> list[str]:
    """Return a list of human-readable problems with the registry. Empty == OK.

    Shape only — this does not touch the network or the logos/ files.
    """
    problems: list[str] = []
    seen_ids: set[str] = set()

    # A denylisted id may still appear in `logos` — the denylist exists to
    # override (suppress) a curation row when an owner asks for removal, not to
    # require deleting it. The fetch step skips denylisted ids; coexistence is
    # expected, so it is not flagged here.
    for i, entry in enumerate(data.get("logos", [])):
        where = f"logos[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{where}: not a mapping")
            continue

        missing = REQUIRED_FIELDS - entry.keys()
        if missing:
            problems.append(f"{where}: missing field(s): {', '.join(sorted(missing))}")
            continue

        eid = entry["id"]
        where = f"{where} (id={eid!r})"
        if eid in seen_ids:
            problems.append(f"{where}: duplicate id")
        seen_ids.add(eid)

        if entry["class"] not in VALID_CLASSES:
            problems.append(f"{where}: class must be one of {sorted(VALID_CLASSES)}")
        if entry["sourceKind"] not in VALID_SOURCE_KINDS:
            problems.append(f"{where}: sourceKind must be one of {sorted(VALID_SOURCE_KINDS)}")

        quality = entry.get("quality", "ok")
        if quality not in VALID_QUALITY:
            problems.append(f"{where}: quality must be one of {sorted(VALID_QUALITY)}")
        if quality == "provisional" and not entry.get("qualityNote"):
            problems.append(f"{where}: quality 'provisional' requires a qualityNote")
        if "candidateUrls" in entry and not isinstance(entry["candidateUrls"], list):
            problems.append(f"{where}: candidateUrls must be a list")
        homepage = entry.get("homepageUrl")
        if homepage is not None and not (
            isinstance(homepage, str) and homepage.startswith(("http://", "https://"))
        ):
            problems.append(f"{where}: homepageUrl must be an http(s) URL")
        problems.extend(f"{where}: {p}" for p in check_position(entry))

    return problems
