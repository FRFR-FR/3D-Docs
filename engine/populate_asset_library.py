#!/usr/bin/env python3
"""Populate a curated CC0 Poly Haven library and package licence-traceable assets."""
from __future__ import annotations

import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))

# Import the repository's tested downloader and reuse its API, hash, validation,
# resolution-selection, provenance, and registry-writing helpers.
import polyhaven_sync as ph  # noqa: E402

MAX_MODELS = max(1, int(os.getenv("ASSET_LIBRARY_MAX_MODELS", "32")))
POLYGON_BUDGET = max(1000, int(os.getenv("ASSET_LIBRARY_POLYGON_BUDGET", "120000")))
ALLOWED_ROOTS = {
    "furniture",
    "nature",
    "lighting",
    "architecture",
    "electronics & appliances",
    "office & stationery",
}
PINNED_IDS = [
    "metal_office_desk",
    "ArmChair_01",
    "hanging_industrial_lamp",
    "wooden_crate_01",
    "gothic_coffee_table",
    "vintage_grandfather_clock_01",
    "vintage_microscope",
    "vintage_microwave",
    "vintage_stapler",
    "vintage_suitcase",
    "metal_stool_01",
    "BarberShopChair_01",
    "vintage_pocket_watch",
    "vintage_telephone_wall_clock",
    "vintage_video_camera",
]
INDEX_PATH = ROOT / "assets" / "asset_library_index.json"
REGISTRY_PATH = ROOT / "assets" / "asset_registry.json"
BUNDLE_DIR = ROOT / "output" / "asset_library"
BUNDLE_PATH = BUNDLE_DIR / "3D-Docs-Fern-Inspired-Asset-Library.zip"


def root_category(item: dict) -> str:
    category = str(item.get("category") or "").split("/", 1)[0].strip().casefold()
    if category:
        return category
    # Category fallbacks are only used if the API does not provide its full
    # human-readable category path.
    for value in item.get("categories") or []:
        candidate = str(value).strip().casefold()
        if candidate in ALLOWED_ROOTS:
            return candidate
    return ""


def choose_candidates(models: dict) -> list[str]:
    pinned = [asset_id for asset_id in PINNED_IDS if asset_id in models and root_category(models[asset_id]) in ALLOWED_ROOTS]
    ranked: list[tuple[int, str]] = []
    for asset_id, item in models.items():
        if asset_id in pinned:
            continue
        if root_category(item) not in ALLOWED_ROOTS:
            continue
        polycount = item.get("polycount")
        if isinstance(polycount, (int, float)) and polycount > POLYGON_BUDGET:
            continue
        ranked.append((int(item.get("download_count") or 0), asset_id))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]))
    ordered = pinned + [asset_id for _, asset_id in ranked]
    return ordered[:MAX_MODELS]


def write_index(records: list[dict], failures: list[dict]) -> None:
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "powered_by": "Poly Haven",
        "polyhaven_resolution_target": os.getenv("POLYHAVEN_RESOLUTION", "2k"),
        "requested_model_limit": MAX_MODELS,
        "downloaded_model_count": sum(1 for r in records if r.get("type") != "hdri" and r.get("id") != "fern_mannequin_man"),
        "downloaded_character_count": sum(1 for r in records if r.get("id") in {"fern_mannequin_man", "bake3d_fox", "bake3d_old_man", "bake3d_trex"}),
        "downloaded_hdri_count": sum(1 for r in records if r.get("type") == "hdri"),
        "failed_downloads": failures,
        "assets": records,
    }
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_bundle_readme(records: list[dict]) -> Path:
    lines = [
        "3D-Docs Fern-Inspired Documentary Asset Library",
        "Generated: " + datetime.now(timezone.utc).isoformat(),
        "",
        "This bundle contains only assets whose source records are included in asset_registry.json.",
        "Poly Haven assets are CC0. The live Poly Haven API requires a unique User-Agent and a clear Powered by Poly Haven credit.",
        "The included mannequin is CC BY 4.0 and must retain its attribution when redistributed.",
        "",
        "Asset provenance:",
    ]
    for asset in records:
        lines.extend([
            "",
            f"- {asset.get('id', 'unknown')}",
            f"  Source: {asset.get('source_url', '')}",
            f"  Creator: {asset.get('creator', '')}",
            f"  Licence: {asset.get('license', '')}",
            f"  Attribution: {asset.get('attribution', '')}",
            f"  Local path: {asset.get('local_path', '')}",
            f"  SHA-256: {asset.get('sha256', '')}",
        ])
    path = BUNDLE_DIR / "ASSET_LICENSES_AND_ATTRIBUTION.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def package_library(records: list[dict]) -> None:
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    readme = write_bundle_readme(records)
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    files: set[Path] = {REGISTRY_PATH, INDEX_PATH, readme}
    for record in records:
        path = (ROOT / record["local_path"]).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Registered file missing at package time: {record['id']} -> {path}")
        files.add(path)
        # Include local dependency files next to each downloaded model.
        parent = path.parent
        for dependency in parent.rglob("*"):
            if dependency.is_file() and dependency.suffix.lower() not in {".part", ".tmp"}:
                files.add(dependency)
    with zipfile.ZipFile(BUNDLE_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for path in sorted(files):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT).as_posix())
    if not BUNDLE_PATH.is_file() or BUNDLE_PATH.stat().st_size == 0:
        raise RuntimeError("Asset library package was not created")
    print(f"[bundle] {BUNDLE_PATH} ({BUNDLE_PATH.stat().st_size:,} bytes)")
    print(f"[bundle] packaged {len(files)} files; {len(registry.get('assets', []))} registry entries")


def main() -> int:
    print(f"[asset-library] target models={MAX_MODELS}; polygon budget={POLYGON_BUDGET:,}")
    print(f"[asset-library] resolution target={ph.RESOLUTION}")
    models = ph.get_json(f"{ph.API}/assets?t=models")
    candidates = choose_candidates(models)
    if not candidates:
        raise RuntimeError("No Poly Haven assets matched the approved category filter")

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8")) if REGISTRY_PATH.exists() else {
        "schema_version": 1,
        "assets": [],
    }
    existing = {item.get("id"): item for item in registry.get("assets", [])}
    records_by_id: dict[str, dict] = {}
    failures: list[dict] = []

    # Keep a known, previously verified project set at the front. If a model
    # cannot be retrieved in the requested format, record the failure and move
    # to the next candidate rather than stopping the entire library build.
    for asset_id in candidates:
        try:
            record = ph.model_record(asset_id, models[asset_id])
            records_by_id[asset_id] = record
            print(f"[asset-ok] {asset_id} {record.get('file_size_bytes', 0):,} bytes")
        except Exception as exc:  # report per-item failures, keep other assets
            failures.append({"id": asset_id, "error": str(exc)[:500]})
            print(f"[asset-skip] {asset_id}: {exc}")
        if len(records_by_id) >= MAX_MODELS:
            break

    if not records_by_id:
        raise RuntimeError("No models were downloaded successfully")

    # The existing production HDRI is included once and stays provenance-tracked.
    try:
        hdris = ph.get_json(f"{ph.API}/assets?t=hdris")
        if ph.HDRI_ID not in hdris:
            raise RuntimeError(f"Configured HDRI not found: {ph.HDRI_ID}")
        records_by_id[ph.HDRI_ID] = ph.hdri_record()
    except Exception as exc:
        failures.append({"id": ph.HDRI_ID, "error": str(exc)[:500]})
        print(f"[hdri-skip] {ph.HDRI_ID}: {exc}")

    replaced_ids = set(records_by_id)
    merged = [entry for entry in existing.values() if entry.get("id") not in replaced_ids]
    merged.extend(records_by_id.values())
    registry["schema_version"] = max(1, int(registry.get("schema_version", 1)))
    registry["assets"] = merged
    registry["powered_by"] = "Poly Haven"
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")

    all_records = list(records_by_id.values())
    # Retain the existing verified mannequin in the asset package and index.
    character_ids = {"fern_mannequin_man", "bake3d_fox", "bake3d_old_man", "bake3d_trex"}
    characters = [item for item in merged if item.get("id") in character_ids]
    all_records.extend(characters)

    write_index(all_records, failures)
    package_library(all_records)
    print(
        f"[asset-library] complete: {len(records_by_id) - (1 if ph.HDRI_ID in records_by_id else 0)} models, "
        f"{1 if ph.HDRI_ID in records_by_id else 0} HDRI, "
        f"{len(characters)} rigged characters/animals, {len(failures)} item failures"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
