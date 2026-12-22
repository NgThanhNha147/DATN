#!/usr/bin/env python3
"""Prepare / verify TUMTraf-Accid3nD train1.zip ingest (Phase E).

Honesty rules
-------------
* Do NOT claim labeled Accid3nD ingested until:
  1) zip size matches expected complete size, AND
  2) zip integrity passes, AND
  3) OpenLABEL JSON (+ matching images) are unpacked under data/labels/tumtraf/.
* Website demo MP4 is visualization only — never counts as labeled ingest.
* Do NOT flip international_labeled / present_sources to include TUMTraf until
  labels exist on disk.

Usage
-----
  python scripts/prep_tumtraf_ingest.py              # status + size check
  python scripts/prep_tumtraf_ingest.py --list        # list top-level zip members (needs complete zip)
  python scripts/prep_tumtraf_ingest.py --verify      # CRC test when complete
  python scripts/prep_tumtraf_ingest.py --extract-sample  # small OpenLABEL+images subset if detectable
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = REPO_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "train1.zip"
LABEL_ROOT = REPO_ROOT / "data" / "labels" / "tumtraf"
VIDEO_ROOT = REPO_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd"
DEMO_MP4 = REPO_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd_website_demo_r09_s01.mp4"
STATUS_MD = REPO_ROOT / "data" / "labels" / "TUMTRAF_STATUS.md"
RUNBOOK_MD = VIDEO_ROOT / "INGEST_RUNBOOK.md"

# Exact Nextcloud PROPFIND getcontentlength for accid3nd_dataset/train1.zip
# (see data/runs/_tumtraf_propfind.xml). ~9.44 GB / ~8999–9003 MiB.
EXPECTED_BYTES = 9_436_619_494
SIZE_TOLERANCE_BYTES = 0  # require exact match for "complete"
SAMPLE_MAX_LABELS = 80
SAMPLE_MAX_IMAGES = 80

# Path-token heuristics for Accid3nD / TUMTraf OpenLABEL packages.
OPENLABEL_TOKENS = ("openlabel", "open_label", "labels_openlabel", "annotations_openlabel")
IMAGE_TOKENS = ("images", "image", "camera", "rgb", "frames")
LABEL_EXT = (".json",)
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


@dataclass
class ZipStatus:
    path: str
    exists: bool
    bytes: int
    expected_bytes: int
    pct_of_expected: float
    complete_by_size: bool
    downloading_or_incomplete: bool
    demo_mp4_present: bool
    openlabel_on_disk: bool
    labeled_ingest_claimed: bool
    note: str


def _human(n: int) -> str:
    if n < 0:
        return "n/a"
    gb = n / (1000**3)
    mib = n / (1024**2)
    return f"{n} bytes ({gb:.3f} GB / {mib:.1f} MiB)"


def openlabel_present(label_root: Path = LABEL_ROOT) -> bool:
    if not label_root.is_dir():
        return False
    for p in label_root.rglob("*.json"):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")[:4000].lower()
        except OSError:
            continue
        if "openlabel" in text or "open_label" in text or '"frames"' in text:
            return True
    return False


def assess_zip(path: Path = ZIP_PATH) -> ZipStatus:
    exists = path.is_file()
    size = path.stat().st_size if exists else 0
    complete = exists and size == EXPECTED_BYTES
    labels = openlabel_present()
    if labels and complete:
        note = (
            "zip complete + OpenLABEL sample on disk — keep international_labeled partial; "
            "do not claim full Accid3nD ingest or Chapter 4 box accuracy"
        )
    elif complete:
        note = "zip complete by size — run --verify then --list / --extract-sample"
    elif exists:
        note = "download in progress or incomplete — do not claim labeled ingest"
    else:
        note = "zip missing — start/resume WebDAV download (see INGEST_RUNBOOK.md)"
    return ZipStatus(
        path=str(path),
        exists=exists,
        bytes=size,
        expected_bytes=EXPECTED_BYTES,
        pct_of_expected=round(100.0 * size / EXPECTED_BYTES, 2) if exists else 0.0,
        complete_by_size=complete,
        downloading_or_incomplete=exists and not complete,
        demo_mp4_present=DEMO_MP4.is_file(),
        openlabel_on_disk=labels,
        labeled_ingest_claimed=False,  # this script never claims full ingest
        note=note,
    )


def list_top_level(zf: zipfile.ZipFile, limit: int = 80) -> list[str]:
    tops: set[str] = set()
    for name in zf.namelist():
        parts = name.split("/")
        if parts[0]:
            tops.add(parts[0] + ("/" if name.endswith("/") or len(parts) > 1 else ""))
        if len(tops) >= limit:
            break
    return sorted(tops)


def classify_member(name: str) -> str | None:
    lower = name.replace("\\", "/").lower()
    base = Path(lower).name
    if any(tok in lower for tok in OPENLABEL_TOKENS) and base.endswith(LABEL_EXT):
        return "openlabel"
    if base.endswith(LABEL_EXT) and any(
        tok in lower for tok in ("label", "annotation", "gt", "openlabel")
    ):
        return "openlabel"
    if any(tok in lower for tok in IMAGE_TOKENS) and base.endswith(IMAGE_EXT):
        return "image"
    if base.endswith(IMAGE_EXT):
        return "image_loose"
    return None


def plan_sample_extract(names: list[str]) -> dict[str, list[str]]:
    openlabels: list[str] = []
    images: list[str] = []
    loose_images: list[str] = []
    for name in names:
        kind = classify_member(name)
        if kind == "openlabel" and len(openlabels) < SAMPLE_MAX_LABELS:
            openlabels.append(name)
        elif kind == "image" and len(images) < SAMPLE_MAX_IMAGES:
            images.append(name)
        elif kind == "image_loose" and len(loose_images) < SAMPLE_MAX_IMAGES:
            loose_images.append(name)
    if images:
        chosen_images = images
    else:
        chosen_images = loose_images[:SAMPLE_MAX_IMAGES]
    return {"openlabel": openlabels, "images": chosen_images}


def required_layout_doc() -> str:
    return f"""Required extract layout (when zip structure is unknown or sample extract skipped)
================================================================================
Labels (OpenLABEL JSON):
  {LABEL_ROOT.as_posix()}/
    <sequence_or_split>/
      *.json                 # ASAM OpenLABEL frames / objects

Images / camera frames paired with labels:
  {VIDEO_ROOT.as_posix()}/
    images/                  # or keep relative paths mirroring the zip
      <sequence_or_split>/
        *.jpg|*.png

Do NOT place OpenLABEL under data/raw_videos only.
Do NOT register TUMTraf in international_labeled.present_sources until
OpenLABEL JSON files exist under data/labels/tumtraf/.
Website demo MP4 ({DEMO_MP4.name}) is NOT labeled data.
"""


def verify_zip(path: Path) -> str | None:
    """Return first bad member name, or None if OK."""
    with zipfile.ZipFile(path, "r") as zf:
        return zf.testzip()


def extract_sample(path: Path) -> dict:
    LABEL_ROOT.mkdir(parents=True, exist_ok=True)
    (VIDEO_ROOT / "images").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        tops = list_top_level(zf)
        plan = plan_sample_extract(names)
        if not plan["openlabel"]:
            return {
                "extracted": False,
                "reason": "no OpenLABEL-like JSON members detected by path heuristics",
                "top_level": tops,
                "layout": required_layout_doc(),
            }
        extracted: list[str] = []
        for member in plan["openlabel"]:
            target = LABEL_ROOT / Path(member).name
            with zf.open(member) as src, target.open("wb") as dst:
                dst.write(src.read())
            extracted.append(f"label:{member} -> {target}")
        # Prefer images whose basename stem matches an extracted OpenLABEL JSON.
        label_stems = {Path(m).stem for m in plan["openlabel"]}
        paired_images: list[str] = []
        for name in names:
            if classify_member(name) not in {"image", "image_loose"}:
                continue
            if Path(name).stem in label_stems:
                paired_images.append(name)
            if len(paired_images) >= SAMPLE_MAX_IMAGES:
                break
        image_members = paired_images or plan["images"]
        for member in image_members:
            rel = Path(member)
            # Keep a shallow, collision-safe name under images/
            out = VIDEO_ROOT / "images" / f"{rel.parent.name}__{rel.name}"
            out.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, out.open("wb") as dst:
                dst.write(src.read())
            extracted.append(f"image:{member} -> {out}")
        manifest = {
            "extracted": True,
            "count_openlabel": len(plan["openlabel"]),
            "count_images": len(image_members),
            "paired_to_labels": bool(paired_images),
            "members": extracted,
            "top_level": tops,
            "warning": (
                "sample only — NOT full Accid3nD ingest; "
                "do not mark international_labeled complete"
            ),
        }
        (LABEL_ROOT / "SAMPLE_EXTRACT_MANIFEST.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        return manifest


def print_status(st: ZipStatus) -> None:
    print("=== TUMTraf Accid3nD ingest prep ===")
    print(f"zip:              {st.path}")
    print(f"exists:           {st.exists}")
    print(f"size:             {_human(st.bytes)}")
    print(f"expected:         {_human(st.expected_bytes)}")
    print(f"progress:         {st.pct_of_expected}% of expected")
    print(f"complete_by_size: {st.complete_by_size}")
    print(f"demo_mp4:         {st.demo_mp4_present} ({DEMO_MP4})")
    print(f"openlabel_on_disk:{st.openlabel_on_disk}")
    print(f"labeled_claimed:  {st.labeled_ingest_claimed} (always false here)")
    print(f"note:             {st.note}")
    print(f"status_md:        {STATUS_MD}")
    print(f"runbook:          {RUNBOOK_MD}")
    print()
    print(required_layout_doc())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list top-level zip members")
    parser.add_argument("--verify", action="store_true", help="CRC-verify complete zip")
    parser.add_argument(
        "--extract-sample",
        action="store_true",
        help="extract small OpenLABEL+images subset if structure looks known",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit ZipStatus as JSON (and action results)",
    )
    args = parser.parse_args(argv)

    st = assess_zip()
    result: dict = {"status": asdict(st)}

    if args.verify or args.list or args.extract_sample:
        if not st.complete_by_size:
            msg = (
                f"refusing action: zip not complete by size "
                f"({st.bytes} != {EXPECTED_BYTES})"
            )
            if args.json:
                result["error"] = msg
                print(json.dumps(result, indent=2))
            else:
                print(msg, file=sys.stderr)
                print_status(st)
            return 2
        try:
            with zipfile.ZipFile(ZIP_PATH, "r") as zf:
                zf.getinfo(zf.namelist()[0] if zf.namelist() else "")
        except (zipfile.BadZipFile, IndexError) as exc:
            msg = f"zip unreadable: {exc}"
            if args.json:
                result["error"] = msg
                print(json.dumps(result, indent=2))
            else:
                print(msg, file=sys.stderr)
            return 3

    if args.verify:
        bad = verify_zip(ZIP_PATH)
        result["verify"] = {"ok": bad is None, "bad_member": bad}
        if bad is not None:
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"CRC failure at member: {bad}", file=sys.stderr)
            return 4
        if not args.json:
            print("verify: OK (testzip returned None)")

    if args.list:
        with zipfile.ZipFile(ZIP_PATH, "r") as zf:
            tops = list_top_level(zf)
            # Also show a few sample member paths for structure discovery
            samples = zf.namelist()[:40]
        result["top_level"] = tops
        result["member_samples"] = samples
        if not args.json:
            print("top-level:")
            for t in tops:
                print(f"  {t}")
            print("member samples:")
            for s in samples:
                print(f"  {s}")

    if args.extract_sample:
        # Prefer verify first when extracting
        bad = verify_zip(ZIP_PATH)
        if bad is not None:
            result["verify"] = {"ok": False, "bad_member": bad}
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"CRC failure at member: {bad}", file=sys.stderr)
            return 4
        extracted = extract_sample(ZIP_PATH)
        result["extract_sample"] = extracted
        if not args.json:
            print(json.dumps(extracted, indent=2))
            if not extracted.get("extracted"):
                print(extracted.get("layout", required_layout_doc()))

    if args.json:
        print(json.dumps(result, indent=2))
    elif not (args.verify or args.list or args.extract_sample):
        print_status(st)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
