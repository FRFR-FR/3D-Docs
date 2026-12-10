#!/usr/bin/env python3
"""Add quality-screened CC0 interiors and high-detail environments to 3D-Docs."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import populate_expanded_asset_library as core  # noqa: E402

REGISTRY = ROOT / "assets" / "asset_registry.json"
BATCH = "external-quality-expansion-2026-12-10"
TEVY_MANIFEST = "https://tevy.dev/models.json"
TEVY_BASE = "https://tevy.dev"
TEVY_TARGET = 36
MIN_ROOMS = 30
MIN_ENVIRONMENTS = 30

COLOURS = [
    ("white", [0.97, 0.97, 0.97, 1.0]),
    ("blue", [0.015, 0.22, 0.95, 1.0]),
    ("yellow", [1.0, 0.78, 0.015, 1.0]),
    ("red", [0.88, 0.025, 0.035, 1.0]),
    ("orange", [1.0, 0.29, 0.01, 1.0]),
]

# These are named room interiors in Mint's realistic 18k-20k triangle collection.
# The source presents each as a complete, textured, preassembled GLB scene.
ROOMS = [
    ("arabic-majlis-sitting-room", "Arabic Majlis Sitting Room"),
    ("art-gallery-interior", "Art Gallery Interior"),
    ("auditorium-hall-interior", "Auditorium Hall Interior"),
    ("baby-nursery-room", "Baby Nursery Room"),
    ("banquet-hall-interior", "Banquet Hall Interior"),
    ("barber-shop-interior", "Barber Shop Interior"),
    ("beauty-salon-interior", "Beauty Salon Interior"),
    ("bedroom-interior", "Bedroom Interior"),
    ("cafe-interior", "Cafe Interior"),
    ("cinema-hall-interior", "Cinema Hall Interior"),
    ("clothing-store-interior", "Clothing Store Interior"),
    ("coffee-shop-interior", "Coffee Shop Interior"),
    ("convenience-store-interior", "Convenience Store Interior"),
    ("cutaway-house-interior", "Cutaway House Interior"),
    ("dance-studio-interior", "Dance Studio Interior"),
    ("dental-clinic-room", "Dental Clinic Room"),
    ("doctor-consultation-room", "Doctor Consultation Room"),
    ("executive-office-interior", "Executive Office Interior"),
    ("fast-food-restaurant-interior", "Fast Food Restaurant Interior"),
    ("home-office-room", "Home Office Room"),
    ("home-theater-room", "Home Theater Room"),
    ("hotel-lobby-interior", "Hotel Lobby Interior"),
    ("industrial-control-room", "Industrial Control Room"),
    ("intensive-care-unit-room", "Intensive Care Unit Room"),
    ("japanese-tatami-room", "Japanese Tatami Room"),
    ("laundry-room-interior", "Laundry Room Interior"),
    ("modern-classroom-interior", "Modern Classroom Interior"),
    ("modular-kitchen-interior", "Modular Kitchen Interior"),
    ("moroccan-house-interior", "Moroccan House Interior"),
    ("music-recording-studio", "Music Recording Studio"),
    ("office-reception-lobby", "Office Reception Lobby"),
    ("photo-studio-interior", "Photo Studio Interior"),
    ("ramen-shop-interior", "Ramen Shop Interior"),
    ("restaurant-interior", "Restaurant Interior"),
    ("restaurant-kitchen-interior", "Restaurant Kitchen Interior"),
    ("retro-diner-interior", "Retro Diner Interior"),
    ("school-cafeteria-interior", "School Cafeteria Interior"),
    ("sci-fi-laboratory-room", "Sci-Fi Laboratory Room"),
    ("sci-fi-room-interior", "Sci-Fi Room Interior"),
    ("server-room-interior", "Server Room Interior"),
    ("shopping-mall-atrium-interior", "Shopping Mall Atrium Interior"),
    ("studio-apartment-interior", "Studio Apartment Interior"),
    ("supermarket-interior", "Supermarket Interior"),
    ("turkish-bath-hammam-interior", "Turkish Bath Hammam Interior"),
    ("woodworking-workshop-interior", "Woodworking Workshop Interior"),
    ("conference-room-interior", "Conference Room Interior"),
    ("dining-room-interior", "Dining Room Interior"),
    ("furnished-living-room", "Furnished Living Room"),
    ("gaming-room-setup", "Gaming Room Setup"),
    ("hotel-room-interior", "Hotel Room Interior"),
    ("modern-kitchen-interior", "Modern Kitchen Interior"),
    ("open-plan-office-interior", "Open Plan Office Interior"),
    ("school-classroom-interior", "School Classroom Interior"),
    ("school-computer-lab", "School Computer Lab"),
    ("football-locker-room", "Football Locker Room"),
    ("indian-pooja-room-interior", "Indian Pooja Room Interior"),
    ("industrial-control-room", "Industrial Control Room"),
    ("intensive-care-unit-room", "Intensive Care Unit Room"),
    ("japanese-tatami-room", "Japanese Tatami Room"),
    ("kebab-shop-interior", "Kebab Shop Interior"),
    ("laundry-room-interior", "Laundry Room Interior"),
    ("medieval-throne-room", "Medieval Throne Room"),
    ("modern-classroom-interior", "Modern Classroom Interior"),
    ("modular-kitchen-interior", "Modular Kitchen Interior"),
    ("moroccan-house-interior", "Moroccan House Interior"),
    ("music-recording-studio", "Music Recording Studio"),
    ("office-reception-lobby", "Office Reception Lobby"),
    ("photo-studio-interior", "Photo Studio Interior"),
    ("ramen-shop-interior", "Ramen Shop Interior"),
    ("restaurant-interior", "Restaurant Interior"),
    ("restaurant-kitchen-interior", "Restaurant Kitchen Interior"),
    ("retro-diner-interior", "Retro Diner Interior"),
    ("school-cafeteria-interior", "School Cafeteria Interior"),
    ("sci-fi-laboratory-room", "Sci-Fi Laboratory Room"),
    ("sci-fi-room-interior", "Sci-Fi Room Interior"),
    ("server-room-interior", "Server Room Interior"),
    ("shopping-mall-atrium-interior", "Shopping Mall Atrium Interior"),
    ("studio-apartment-interior", "Studio Apartment Interior"),
    ("supermarket-interior", "Supermarket Interior"),
    ("turkish-bath-hammam-interior", "Turkish Bath Hammam Interior"),
    ("woodworking-workshop-interior", "Woodworking Workshop Interior"),
    ("conference-room-interior", "Conference Room Interior"),
    ("dining-room-interior", "Dining Room Interior"),
    ("furnished-living-room", "Furnished Living Room"),
    ("gaming-room-setup", "Gaming Room Setup"),
    ("hotel-room-interior", "Hotel Room Interior"),
    ("modern-kitchen-interior", "Modern Kitchen Interior"),
    ("open-plan-office-interior", "Open Plan Office Interior"),
    ("school-classroom-interior", "School Classroom Interior"),
    ("school-computer-lab", "School Computer Lab"),
    ("sci-fi-corridor-section", "Sci-Fi Corridor Section"),
    ("spaceship-cockpit-interior", "Spaceship Cockpit Interior"),
]

BAD_TERMS = re.compile(
    r"abandoned|derelict|ruin(?:ed)?|horror|zombie|warzone|military|weapon|"
    r"firearm|gun|knife|police|prison|torture|blood|gore|low[ -]?poly|lowpoly",
    re.I,
)
LOW_QUALITY_TAGS = re.compile(r"low[ -]?poly|lowpoly|blockout|greybox", re.I)


def model_stats(path: Path) -> dict:
    doc, _ = core.read_glb(path)
    accessors = doc.get("accessors") or []
    triangles = 0
    for mesh in doc.get("meshes") or []:
        for primitive in mesh.get("primitives") or []:
            attrs = primitive.get("attributes") or {}
            pos_accessor = attrs.get("POSITION")
            if pos_accessor is None or pos_accessor >= len(accessors):
                continue
            if primitive.get("indices") is not None:
                accessor_index = primitive["indices"]
                if accessor_index >= len(accessors):
                    continue
                count = int(accessors[accessor_index].get("count", 0))
            else:
                count = int(accessors[pos_accessor].get("count", 0))
            mode = int(primitive.get("mode", 4))
            if mode == 4:
                triangles += count // 3
            elif mode in (5, 6):
                triangles += max(0, count - 2)
    return {
        "triangle_count": triangles,
        "mesh_count": len(doc.get("meshes") or []),
        "material_count": len(doc.get("materials") or []),
        "image_count": len(doc.get("images") or []),
        "texture_count": len(doc.get("textures") or []),
    }


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def recolour_walk_humans(records: list[dict]) -> int:
    qualifying = [
        x for x in records
        if x.get("category") == "human"
        and any(str(c).split("|")[-1].casefold() == "walk"
                for c in (x.get("animation_clip_names") or []))
    ]
    if len(qualifying) < 20:
        raise RuntimeError(f"Only {len(qualifying)} human records list a Walk clip; expected 20+.")

    changed = 0
    for index, item in enumerate(qualifying):
        path = ROOT / item["local_path"]
        before = core.model_details(path)
        if not before["rigged"] or before["bone_count"] < 20:
            raise RuntimeError(f"Walk character lacks a real skeleton: {item['id']}")
        if not any(str(c).split("|")[-1].casefold() == "walk"
                   for c in before["animation_clip_names"]):
            raise RuntimeError(f"GLB does not contain a Walk clip: {item['id']}")

        colour, rgba = COLOURS[index % len(COLOURS)]
        core.flat_material(path, colour, rgba)
        after = core.model_details(path)
        if not after["rigged"] or after["bone_count"] != before["bone_count"]:
            raise RuntimeError(f"Recolour changed the skeleton: {item['id']}")
        if after["animation_clip_names"] != before["animation_clip_names"]:
            raise RuntimeError(f"Recolour changed animation clips: {item['id']}")
        if not any(str(c).split("|")[-1].casefold() == "walk"
                   for c in after["animation_clip_names"]):
            raise RuntimeError(f"Walk clip lost after recolour: {item['id']}")

        item.update(after)
        item["display_colour"] = colour
        item["material_override"] = (
            "All visible character materials replaced with one matte solid colour; "
            "original mesh geometry, skin weights, skeleton and embedded animation clips retained."
        )
        item["human_treatment_batch"] = BATCH
        item["sha256"] = sha256(path)
        item["file_size_bytes"] = path.stat().st_size
        item["flat_colour_validation"] = "passed: skinned GLB, 20+ joints, embedded Walk clip preserved"
        changed += 1

    print(f"[walk-humans-recoloured] {changed}; colours={dict(Counter(x['display_colour'] for x in qualifying))}")
    return changed


def acquire_rooms(records: list[dict]) -> list[dict]:
    added: list[dict] = []
    failures: list[str] = []
    existing_ids = {x.get("id") for x in records}
    core.BATCH = BATCH
    for slug, label in ROOMS:
        expected_id = f"mint_environment_{slug.replace('-', '_')}"
        if expected_id in existing_ids:
            continue
        try:
            item = core.mint_curated(
                slug, label, "environment", "complete-furnished-room",
                "environments/rooms/mint_realistic", "realistic-dioramas-and-room-interiors",
                "Complete, preassembled, textured room/interior GLB from Mint's realistic scene collection. "
                "The source collection lists 18,352-19,986 triangles per model and CC0 licensing."
            )
            item["subcategory"] = "complete-furnished-room"
            item["batch"] = BATCH
            item["quality_tier"] = "realistic textured interior"
            item.update(model_stats(ROOT / item["local_path"]))
            if item["triangle_count"] < 10000 or item["mesh_count"] < 1:
                raise RuntimeError(
                    f"room failed quality threshold: {item['triangle_count']} triangles, "
                    f"{item['mesh_count']} meshes"
                )
            item["notes"] = (
                "Preassembled room or interior scene, not a loose prop or empty shell. "
                "Inspect its openings and wall occlusion when placing cameras; source model is a single GLB."
            )
            added.append(item)
            existing_ids.add(item["id"])
            print(f"[room-ok] {slug}: {item['triangle_count']:,} triangles")
        except Exception as exc:
            failures.append(f"{slug}: {str(exc)[:180]}")
            print(f"[room-skip] {failures[-1]}")
    already_present = sum(
        1 for x in records
        if x.get("batch") == BATCH and x.get("subcategory") == "complete-furnished-room"
    )
    if already_present + len(added) < MIN_ROOMS:
        raise RuntimeError(
            f"Only {already_present + len(added)}/{MIN_ROOMS} room scenes available; failures={failures[-8:]}"
        )
    return added


def choose_tevy_environments(manifest: dict) -> list[dict]:
    models = manifest.get("models") or []
    candidates = []
    for model in models:
        if model.get("deprecated") or model.get("license") not in ("CC0-1.0", "CC0"):
            continue
        category = str(model.get("category", "")).casefold()
        if category not in ("buildings", "nature"):
            continue
        name = str(model.get("name", ""))
        desc = str(model.get("description", ""))
        tags = " ".join(str(t) for t in (model.get("tags") or []))
        combined = f"{name} {desc} {tags}"
        if BAD_TERMS.search(combined) or LOW_QUALITY_TAGS.search(tags):
            continue
        files = model.get("files") or []
        lod0 = next((f for f in files if f.get("lod") == 0 and str(f.get("path", "")).endswith(".glb")), None)
        if not lod0:
            continue
        tri = int(lod0.get("triangles") or 0)
        dims = model.get("dimensions") or {}
        max_dim = max(float(dims.get(k, 0) or 0) for k in ("x", "y", "z"))
        min_dim = min(float(dims.get(k, 0) or 0) for k in ("x", "y", "z"))
        if tri < 7000 or max_dim < 3.0 or min_dim <= 0:
            continue
        # Keep full buildings and large natural scenery; reject tiny components.
        if category == "buildings" and max_dim < 4.0:
            continue
        candidates.append((model, lod0, tri, max_dim))

    # Prefer complete building/environment models, then broad and detailed nature assets.
    candidates.sort(
        key=lambda row: (
            row[0].get("category") != "buildings",
            -row[2],
            -row[3],
            str(row[0].get("name", "")).casefold(),
        )
    )
    return candidates


def fetch_tevy_file(info: dict, target: Path) -> None:
    expected_bytes = int(info.get("bytes") or 0)
    expected_sha = str(info.get("sha256") or "").lower()
    relative = str(info.get("path") or "")
    if not relative.startswith("/models/") or not relative.endswith(".glb"):
        raise ValueError(f"Unapproved Tevy model path: {relative}")
    url = urljoin(TEVY_BASE, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        if (not expected_sha or sha256(target) == expected_sha) and target.read_bytes()[:4] == b"glTF":
            return
        target.unlink()

    part = target.with_suffix(".glb.part")
    try:
        with core.S.get(url, stream=True, timeout=core.TIMEOUT) as response:
            response.raise_for_status()
            with part.open("wb") as f:
                for block in response.iter_content(1024 * 1024):
                    if block:
                        f.write(block)
        if part.read_bytes()[:4] != b"glTF":
            raise ValueError(f"Downloaded file is not a GLB: {url}")
        if expected_bytes and part.stat().st_size != expected_bytes:
            raise ValueError(f"File size mismatch for {url}")
        if expected_sha and sha256(part) != expected_sha:
            raise ValueError(f"SHA-256 mismatch for {url}")
        core.read_glb(part)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def acquire_tevy_environments(records: list[dict]) -> list[dict]:
    response = core.S.get(TEVY_MANIFEST, timeout=core.TIMEOUT)
    response.raise_for_status()
    manifest = response.json()
    candidates = choose_tevy_environments(manifest)
    if len(candidates) < MIN_ENVIRONMENTS:
        raise RuntimeError(
            f"Tevy manifest has only {len(candidates)} high-detail non-low-poly environment candidates; "
            f"need at least {MIN_ENVIRONMENTS}."
        )

    added: list[dict] = []
    failures: list[str] = []
    existing_ids = {x.get("id") for x in records}
    for model, file_info, declared_triangles, max_dim in candidates:
        if len(added) >= TEVY_TARGET:
            break
        slug = str(model["slug"])
        asset_id = f"tevy_environment_{slug.replace('-', '_')}"
        if asset_id in existing_ids or asset_id in {x.get("id") for x in added}:
            continue
        target = ROOT / "assets" / "library" / "environments" / "tevy" / f"{slug}.glb"
        try:
            fetch_tevy_file(file_info, target)
            stats = model_stats(target)
            if stats["triangle_count"] < 7000:
                raise RuntimeError(f"actual triangle count too low: {stats['triangle_count']}")
            if abs(stats["triangle_count"] - declared_triangles) > max(10, int(declared_triangles * 0.03)):
                raise RuntimeError(
                    f"triangle metadata mismatch: manifest={declared_triangles}, "
                    f"GLB={stats['triangle_count']}"
                )
            details = core.model_details(target)
            item = {
                "id": asset_id,
                "name": str(model.get("name") or slug.replace("-", " ").title()),
                "category": "environment",
                "subcategory": "high-detail-environment",
                "local_path": target.relative_to(ROOT).as_posix(),
                "source_url": urljoin(TEVY_BASE, str(file_info["path"])),
                "source_page": f"{TEVY_BASE}/models/{slug}",
                "creator": "Tevy CC0 3D model library; original author metadata remains with the source record.",
                "license": "CC0-1.0",
                "attribution": "CC0-1.0. Attribution is not required; source provenance is retained in this registry.",
                "sha256": sha256(target),
                "file_size_bytes": target.stat().st_size,
                "format": "glTF Binary (GLB)",
                "source_repository": TEVY_MANIFEST,
                "batch": BATCH,
                "quality_tier": "high-detail; LOD0; non-low-poly screen passed",
                "model_version": model.get("version"),
                "dimensions_m": model.get("dimensions"),
                "manifest_triangle_count": declared_triangles,
                **stats,
                **details,
                "notes": "Imported full environment/building or large natural-scene model at LOD0; selected from the CC0 Tevy catalogue by mesh density and scale.",
            }
            added.append(item)
            print(f"[tevy-ok] {slug}: {stats['triangle_count']:,} triangles; {target.stat().st_size:,} bytes")
        except Exception as exc:
            failures.append(f"{slug}: {str(exc)[:180]}")
            print(f"[tevy-skip] {failures[-1]}")
    already_present = sum(
        1 for x in records
        if x.get("batch") == BATCH and x.get("subcategory") == "high-detail-environment"
    )
    if already_present + len(added) < MIN_ENVIRONMENTS:
        raise RuntimeError(
            f"Only {already_present + len(added)}/{MIN_ENVIRONMENTS} Tevy environments available; "
            f"failures={failures[-8:]}"
        )
    return added


def main() -> None:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    records = registry.get("assets") or []
    core.TAKEN.update(Path(x["local_path"]).stem for x in records if x.get("local_path"))

    recoloured_count = recolour_walk_humans(records)
    rooms = acquire_rooms(records)
    environments = acquire_tevy_environments(records)

    ids = {x["id"] for x in records}
    for item in rooms + environments:
        if item["id"] in ids:
            raise RuntimeError(f"Duplicate asset ID: {item['id']}")
        ids.add(item["id"])
        path = ROOT / item["local_path"]
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"Final asset integrity check failed: {item['id']}")
        core.read_glb(path)
    records.extend(rooms)
    records.extend(environments)

    walk_count = sum(
        1 for x in records
        if x.get("category") == "human"
        and x.get("material_override")
        and any(str(c).split("|")[-1].casefold() == "walk"
                for c in (x.get("animation_clip_names") or []))
        and x.get("bone_count", 0) >= 20
    )
    room_count = sum(
        1 for x in records
        if x.get("batch") == BATCH and x.get("subcategory") == "complete-furnished-room"
    )
    env_count = sum(
        1 for x in records
        if x.get("batch") == BATCH and x.get("subcategory") == "high-detail-environment"
    )
    if recoloured_count < 20 or walk_count < 20:
        raise RuntimeError(f"Rigged flat-colour Walk humans failed: recoloured={recoloured_count}, valid={walk_count}")
    if room_count < MIN_ROOMS or env_count < MIN_ENVIRONMENTS:
        raise RuntimeError(f"Scene thresholds failed: rooms={room_count}, environments={env_count}")

    registry["schema_version"] = max(3, int(registry.get("schema_version", 3)))
    policy = registry.setdefault("asset_policy", {})
    policy["mannequins"] = False
    policy["robots_as_people"] = False
    policy["human_flat_colours"] = [x[0] for x in COLOURS]
    policy["human_walk_rig_required_for_animated_set"] = True
    policy["human_walk_rig_validated_count"] = walk_count
    policy["environment_quality_min_triangles"] = 7000
    policy["complete_room_quality_min_triangles"] = 10000
    registry["assets"] = records
    REGISTRY.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")

    core.write_index(records)
    core.write_catalog(records)
    core.write_licences(records)
    # Add a compact audit section to the human-readable catalogue.
    catalog = core.CATALOG.read_text(encoding="utf-8")
    summary = [
        "",
        "## Quality-screened expansion — 10 December 2026",
        "",
        f"- **Pure-colour rigged humans with preserved Walk clips:** {walk_count}",
        f"- **New complete furnished room/interior scenes:** {room_count}",
        f"- **New high-detail, non-low-poly environments from Tevy:** {env_count}",
        "- Human GLBs were re-checked after recolouring for their skin skeleton, joint count and embedded Walk animation.",
        "- New room scenes were screened as preassembled realistic GLBs with at least 10,000 triangles.",
        "- New Tevy environment GLBs were checked against the source manifest's LOD0 byte size, SHA-256 and triangle count; each passed a 7,000-triangle minimum.",
        "- All new Mint and Tevy model records retain their CC0 source and direct model URL.",
        "",
    ]
    core.CATALOG.write_text(catalog.rstrip() + "\n" + "\n".join(summary), encoding="utf-8")
    core.package(records)

    counts = Counter(x.get("category") for x in records)
    print(f"[external-expansion-complete] humans_recoloured={recoloured_count}; rooms={room_count}; tevy_environments={env_count}")
    print(f"[total-category-counts] {dict(counts)}")
    print(f"[total-assets] {len(records)}")
    print(f"[asset-bytes] {sum((ROOT / x['local_path']).stat().st_size for x in records):,}")


if __name__ == "__main__":
    main()
