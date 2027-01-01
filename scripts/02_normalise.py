"""Normalise downloaded assets to the house standard (see CLAUDE.md).

Format and size only — NEVER recolour, crop into, or restyle a mark.
  - SVG: run SVGO (svgo.config.mjs) in place, at the version pinned in
    package-lock.json. SVGO missing is an error (run `npm ci`): an SVG committed
    without it comes back minified, and looks changed, on the next CI rebuild.
    A file SVGO cannot process is kept as it is, with a warning.
  - Raster (png/jpg/gif/webp/bmp): trim to the non-transparent bounding box,
    cap the longest edge, force a transparent RGBA PNG, strip metadata, and
    write a small derivative (<id>.small.png) for the ~100 px header slot.

Works through data/provenance.json, and only on the assets 01_fetch.py has just
written: those without a normalisedSha256, which is added here once the file is
done. Rasters are rewritten as PNG, so a converted original (e.g. <id>.jpg) is
removed in favour of <id>.png.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from _registry import PROVENANCE_PATH, REPO_ROOT, normalised_files, sha256_file
from PIL import Image

# The locally installed, pinned SVGO; never a global one of some other version.
SVGO = REPO_ROOT / "node_modules" / ".bin" / "svgo"
MAX_EDGE = 512  # longest edge of the primary raster
SMALL_EDGE = 200  # longest edge of the header derivative (~100px slot, retina)


def _normalise_svg(path: Path) -> None:
    # Best-effort: a single SVGO failure must not abort the batch. Keep the
    # original (still a valid SVG) and warn.
    r = subprocess.run(
        [str(SVGO), "--config", "svgo.config.mjs", "-i", str(path), "-o", str(path)],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        msg = (r.stderr or r.stdout or "").strip().splitlines()
        print(f"  warn: SVGO failed on {path.name}, left un-minified: {msg[0] if msg else '?'}")
        return
    print(f"  svgo: {path.name}")


def _normalise_raster(path: Path) -> None:
    with Image.open(path) as im:
        img = im.convert("RGBA")
    bbox = img.getchannel("A").getbbox()  # None only if fully transparent
    if bbox:
        img = img.crop(bbox)
    img.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)

    primary = path.with_suffix(".png")
    img.save(primary, format="PNG", optimize=True)  # re-encode strips metadata
    if path.suffix.lower() != ".png":
        path.unlink()

    small = primary.with_suffix(".small.png")
    derivative = img.copy()
    derivative.thumbnail((SMALL_EDGE, SMALL_EDGE), Image.LANCZOS)
    derivative.save(small, format="PNG", optimize=True)
    print(f"  raster: {primary.name} (+ {small.name})")


def main() -> int:
    if not PROVENANCE_PATH.is_file():
        print("no data/provenance.json — run 01_fetch.py first.", file=sys.stderr)
        return 1
    if not SVGO.is_file():
        print("SVGO is not installed — run `npm ci` first.", file=sys.stderr)
        return 1

    provenance = json.loads(PROVENANCE_PATH.read_text(encoding="utf-8"))
    todo = [a for a in provenance["assets"] if "normalisedSha256" not in a]
    for asset in todo:
        path = REPO_ROOT / asset["file"]
        if asset["fetchedFormat"] == "svg":
            _normalise_svg(path)
        else:
            _normalise_raster(path)
        asset["normalisedSha256"] = sha256_file(normalised_files(asset)[0])

    # Written once, at the end: if a file above fails, none is marked as done and
    # the next fetch writes them all again.
    if todo:
        PROVENANCE_PATH.write_text(
            json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(f"normalised {len(todo)} asset(s), left {len(provenance['assets']) - len(todo)} as is.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
