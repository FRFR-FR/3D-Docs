#!/usr/bin/env python3
"""Research-gated downloader for the independent warehouse logistics render."""
from __future__ import annotations
import hashlib, json, struct, time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "assets" / "library" / "warehouse_logistics"
REGISTRY = ROOT / "assets" / "warehouse_logistics" / "asset_registry.json"
WAREHOUSE_PAGE = "https://grab3d.com/models/buildings/warehouse-interior/"
WAREHOUSE_MANIFEST = "https://grab3d.com/dl/warehouse-interior/manifest.json"
WAREHOUSE_LICENSE = "https://grab3d.com/dl/warehouse-interior/LICENSE.txt"
WAREHOUSE_GLB = "https://grab3d.com/dl/warehouse-interior/warehouse-interior.glb"
HAND_TRUCK_PAGE = "https://grab3d.com/models/tools/hand-truck/"
HAND_TRUCK_MANIFEST = "https://grab3d.com/dl/hand-truck/manifest.json"
HAND_TRUCK_LICENSE = "https://grab3d.com/dl/hand-truck/LICENSE.txt"
HAND_TRUCK_GLB = "https://grab3d.com/dl/hand-truck/hand-truck.glb"
MANNEQUIN_PAGE = "https://quaternius.com/packs/universalanimationlibrary.html"
MANNEQUIN_LICENSE = "https://github.com/WaviestSun/atelier-packs/releases/download/characters-1/License.txt"
MANNEQUIN_GLB = "https://github.com/WaviestSun/atelier-packs/releases/download/characters-1/UAL1_Standard.glb"
MANNEQUIN_SHA256 = "69591853d817488edaa8fd9bf8fc1d821eaeaf789f8627b3cd23b41c4ed67997"
MANNEQUIN_BYTES = 7618436

def log(message: str) -> None:
    print(f"[WAREHOUSE_ASSETS] {message}", flush=True)

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def fetch_bytes(url: str, referer: str | None = None, timeout: int = 90) -> bytes:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FRFR-3D-Docs/1.0; asset-audit)", "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    request = Request(url, headers=headers)
    last_error = None
    for attempt in range(1, 4):
        try:
            with urlopen(request, timeout=timeout) as response:
                if getattr(response, "status", 200) != 200:
                    raise RuntimeError(f"HTTP status {response.status} for {url}")
                parts, total = [], 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    parts.append(chunk)
                    total += len(chunk)
                if total == 0:
                    raise RuntimeError(f"Empty response from {url}")
                return b"".join(parts)
        except (HTTPError, URLError, TimeoutError, OSError, RuntimeError) as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(attempt * 2)
    raise RuntimeError(f"Could not retrieve {url}: {last_error}") from last_error

def download(url: str, target: Path, *, referer: str | None = None,
             expected_size: int | None = None, expected_sha256: str | None = None) -> dict:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size > 0:
        cached_size = target.stat().st_size
        cached_hash = sha256(target)
        if (expected_size is None or cached_size == expected_size) and (expected_sha256 is None or cached_hash == expected_sha256):
            log(f"[cache] {target.name}: {cached_size:,} bytes; SHA-256 {cached_hash}")
            return {"path": target, "sha256": cached_hash, "bytes": cached_size}
        target.unlink()
        log(f"[cache] rejected stale/corrupt {target.name}; re-downloading")
    payload = fetch_bytes(url, referer=referer)
    if expected_size is not None and len(payload) != expected_size:
        raise RuntimeError(f"{target.name}: expected {expected_size:,} bytes, got {len(payload):,}")
    digest = hashlib.sha256(payload).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise RuntimeError(f"{target.name}: SHA-256 mismatch; expected {expected_sha256}, got {digest}")
    partial = target.with_suffix(target.suffix + ".part")
    partial.write_bytes(payload)
    partial.replace(target)
    log(f"[download] {target.name}: {len(payload):,} bytes; SHA-256 {digest}")
    return {"path": target, "sha256": digest, "bytes": len(payload)}

def parse_glb(path: Path) -> dict:
    size = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b"glTF":
            raise RuntimeError(f"{path.name} is not a GLB file")
        version, declared_size = struct.unpack("<II", header[4:12])
        if version != 2 or declared_size != size:
            raise RuntimeError(f"{path.name} has invalid GLB v2 header/length")
        cursor, document, chunk_count = 12, None, 0
        while cursor < size:
            stream.seek(cursor)
            chunk_header = stream.read(8)
            if len(chunk_header) != 8:
                raise RuntimeError(f"{path.name} has truncated GLB chunk header")
            chunk_length, chunk_type = struct.unpack("<II", chunk_header)
            cursor += 8
            if chunk_length <= 0 or cursor + chunk_length > size:
                raise RuntimeError(f"{path.name} has invalid GLB chunk length")
            if chunk_type == 0x4E4F534A:
                if document is not None:
                    raise RuntimeError(f"{path.name} contains multiple JSON chunks")
                stream.seek(cursor)
                raw = stream.read(chunk_length)
                document = json.loads(raw.decode("utf-8").rstrip(" \t\r\n\x00"))
            cursor += chunk_length
            chunk_count += 1
    if cursor != size or chunk_count < 2 or not isinstance(document, dict):
        raise RuntimeError(f"{path.name} failed GLB v2 structure validation")
    nodes = document.get("nodes", [])
    skins = document.get("skins", [])
    animations = document.get("animations", [])
    joint_counts = [len(skin.get("joints", [])) for skin in skins]
    return {
        "version": version,
        "file_size_bytes": size,
        "node_count": len(nodes),
        "mesh_count": len(document.get("meshes", [])),
        "skin_count": len(skins),
        "joint_counts": joint_counts,
        "max_joint_count": max(joint_counts, default=0),
        "animation_count": len(animations),
        "animation_names": [a.get("name", "") for a in animations],
        "node_names": [n.get("name", "") for n in nodes if n.get("name")],
    }

def main() -> None:
    LIB.mkdir(parents=True, exist_ok=True)
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)

    # Recheck research and license evidence before any model is imported.
    manifest = json.loads(fetch_bytes(WAREHOUSE_MANIFEST).decode("utf-8"))
    license_text = fetch_bytes(WAREHOUSE_LICENSE).decode("utf-8", errors="replace")
    extra = manifest.get("extras", {})
    if extra.get("license") != "CC0-1.0" or "CC0 1.0 Universal" not in license_text:
        raise RuntimeError("Warehouse CC0 license verification failed; refusing import")
    normalized_license = " ".join(license_text.split()).casefold()
    if "no generative ai model produced the geometry or textures directly" not in normalized_license:
        raise RuntimeError("Warehouse origin disclosure differs from researched source")
    if int(manifest.get("triangles", 0)) != 37992 or int(manifest.get("texture_px", 0)) != 2048:
        raise RuntimeError(f"Warehouse technical manifest changed: {manifest}")
    if extra.get("dimensions_m") != "4.000 x 4.000 x 3.000":
        raise RuntimeError(f"Warehouse scale metadata changed: {extra}")

    warehouse_path = LIB / "warehouse-interior.glb"
    warehouse = download(WAREHOUSE_GLB, warehouse_path, referer=WAREHOUSE_PAGE,
                         expected_size=int(manifest["files"]["glb"]["bytes"]))
    warehouse_info = parse_glb(warehouse_path)
    if warehouse_info["mesh_count"] < 3:
        raise RuntimeError(f"Warehouse environment GLB is incomplete: {warehouse_info}")

    # The environment scene has some combined static geometry. The animated
    # hand truck is deliberately sourced as its own separate model so that
    # hand contact and wheel rotation are measurable and independently tested.
    truck_manifest = json.loads(fetch_bytes(HAND_TRUCK_MANIFEST).decode("utf-8"))
    truck_license = fetch_bytes(HAND_TRUCK_LICENSE).decode("utf-8", errors="replace")
    truck_extra = truck_manifest.get("extras", {})
    normalized_truck_license = " ".join(truck_license.split()).casefold()
    if truck_extra.get("license") != "CC0-1.0" or "cc0 1.0 universal" not in normalized_truck_license:
        raise RuntimeError("Hand truck CC0 license verification failed; refusing import")
    if "no generative ai model produced the geometry or textures directly" not in normalized_truck_license:
        raise RuntimeError("Hand truck origin disclosure differs from researched source")
    if int(truck_manifest.get("triangles", 0)) != 11944 or int(truck_manifest.get("texture_px", 0)) != 2048:
        raise RuntimeError(f"Hand truck technical manifest changed: {truck_manifest}")
    if truck_extra.get("dimensions_m") != "0.599 x 0.460 x 1.139":
        raise RuntimeError(f"Hand truck scale metadata changed: {truck_extra}")

    truck_path = LIB / "hand-truck.glb"
    truck = download(HAND_TRUCK_GLB, truck_path, referer=HAND_TRUCK_PAGE,
                     expected_size=int(truck_manifest["files"]["glb"]["bytes"]))
    truck_info = parse_glb(truck_path)
    normalized_nodes = {"".join(ch for ch in name.casefold() if ch.isalnum()) for name in truck_info["node_names"]}
    required_wheels = {"handtruckwheelleft", "handtruckwheelright"}
    if not required_wheels.issubset(normalized_nodes):
        raise RuntimeError(f"Hand truck GLB is missing independently pivoted wheel nodes: {truck_info['node_names']}")
    if truck_info["mesh_count"] < 3:
        raise RuntimeError(f"Hand truck GLB is missing its frame and two wheel meshes: {truck_info}")

    # Import the complete Quaternius UAL1 package file: it contains the
    # actual skinned mannequin and the animation library on the same native rig.
    # This avoids the previous animation-only GLB / missing-character-mesh failure.
    mannequin_license = fetch_bytes(MANNEQUIN_LICENSE).decode("utf-8", errors="replace")
    if "CC0 1.0 Universal" not in mannequin_license:
        raise RuntimeError("Quaternius mannequin licence verification failed")
    mannequin_path = LIB / "ual1-standard-mannequin.glb"
    mannequin = download(MANNEQUIN_GLB, mannequin_path, expected_size=MANNEQUIN_BYTES,
                         expected_sha256=MANNEQUIN_SHA256)
    mannequin_info = parse_glb(mannequin_path)
    if mannequin_info["mesh_count"] < 1 or mannequin_info["skin_count"] < 1:
        raise RuntimeError(f"Quaternius UAL1 mannequin is not skinned: {mannequin_info}")
    if mannequin_info["max_joint_count"] < 50:
        raise RuntimeError(f"Quaternius UAL1 skeleton is incomplete: {mannequin_info['joint_counts']}")
    push_clips = [name for name in mannequin_info["animation_names"] if "push" in name.casefold()]
    if not push_clips:
        raise RuntimeError(f"Quaternius UAL1 file has no native push clip: {mannequin_info['animation_names']}")

    records = [
        {
            "id": "grab3d_warehouse_interior",
            "local_path": warehouse_path.relative_to(ROOT).as_posix(),
            "source_page": WAREHOUSE_PAGE,
            "source_url": WAREHOUSE_GLB,
            "creator": "Grab3D / Cozy Isometric Rooms Kit",
            "license": "CC0-1.0",
            "license_evidence_url": WAREHOUSE_LICENSE,
            "attribution": "No attribution required (CC0 1.0)",
            "sha256": warehouse["sha256"],
            "file_size_bytes": warehouse["bytes"],
            "format": "GLB 2.0",
            "triangles": int(manifest["triangles"]),
            "texture_resolution_px": int(manifest["texture_px"]),
            "dimensions_m": extra["dimensions_m"],
            "description": extra.get("notes", ""),
            "inspected_glb": warehouse_info,
        },
        {
            "id": "grab3d_hand_truck",
            "local_path": truck_path.relative_to(ROOT).as_posix(),
            "source_page": HAND_TRUCK_PAGE,
            "source_url": HAND_TRUCK_GLB,
            "creator": "Grab3D / Cozy Tools & Workshop Kit",
            "license": "CC0-1.0",
            "license_evidence_url": HAND_TRUCK_LICENSE,
            "attribution": "No attribution required (CC0 1.0)",
            "sha256": truck["sha256"],
            "file_size_bytes": truck["bytes"],
            "format": "GLB 2.0",
            "triangles": int(truck_manifest["triangles"]),
            "texture_resolution_px": int(truck_manifest["texture_px"]),
            "dimensions_m": truck_extra["dimensions_m"],
            "description": truck_extra.get("notes", ""),
            "wheel_nodes": ["hand-truck_wheel_left", "hand-truck_wheel_right"],
            "wheel_radius_m": 0.13,
            "inspected_glb": truck_info,
        },
        {
            "id": "quaternius_ual1_pushing_mannequin",
            "local_path": mannequin_path.relative_to(ROOT).as_posix(),
            "source_page": MANNEQUIN_PAGE,
            "source_url": MANNEQUIN_GLB,
            "creator": "Quaternius",
            "license": "CC0-1.0",
            "license_evidence_url": MANNEQUIN_LICENSE,
            "attribution": "No attribution required (CC0 1.0); Quaternius",
            "sha256": mannequin["sha256"],
            "file_size_bytes": mannequin["bytes"],
            "format": "GLB 2.0 with native skinned mannequin and animation library",
            "animation_clips": push_clips,
            "inspected_glb": mannequin_info,
        },
    ]
    payload = {
        "schema_version": 1,
        "render_style": "isometric warehouse logistics diorama",
        "research_policy": "Every imported asset must have a source page, license evidence and SHA-256.",
        "assets": records,
    }
    temp = REGISTRY.with_suffix(".json.tmp")
    temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    json.loads(temp.read_text(encoding="utf-8"))
    temp.replace(REGISTRY)
    log("Research gates passed: warehouse, separate hand truck and complete Quaternius UAL1 mannequin+native push animation verified.")
    log(f"Warehouse: {warehouse_info['mesh_count']} mesh resources; {warehouse_info['file_size_bytes']:,} bytes.")
    log(f"Hand truck: {truck_info['mesh_count']} meshes; wheels={sorted(required_wheels)}; {truck_info['file_size_bytes']:,} bytes.")
    log(f"Native mannequin: {mannequin_info['max_joint_count']} joints; push clips={push_clips}; {mannequin_info['file_size_bytes']:,} bytes.")
    log(f"Registry written: {REGISTRY}")

if __name__ == "__main__":
    main()
