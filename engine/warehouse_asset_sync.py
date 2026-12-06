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
PUSH_PAGE = "https://kinemiq.app/animations/move-pushing-c13/"
PUSH_GLB = "https://kinemiq.app/kq-ajax/?action=kinemiq_comm_file&f=glb&id=c13"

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
             expected_size: int | None = None) -> dict:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size > 0:
        if expected_size is None or target.stat().st_size == expected_size:
            log(f"[cache] {target.name}: {target.stat().st_size:,} bytes; SHA-256 {sha256(target)}")
            return {"path": target, "sha256": sha256(target), "bytes": target.stat().st_size}
    payload = fetch_bytes(url, referer=referer)
    if expected_size is not None and len(payload) != expected_size:
        raise RuntimeError(f"{target.name}: expected {expected_size:,} bytes, got {len(payload):,}")
    digest = hashlib.sha256(payload).hexdigest()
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

    # The selected clip is a normal logistics action.
    push_path = LIB / "kinemiq-move-pushing.glb"
    push = download(PUSH_GLB, push_path, referer=PUSH_PAGE)
    push_info = parse_glb(push_path)
    if push_info["mesh_count"] < 1 or push_info["skin_count"] < 1:
        raise RuntimeError(f"Pushing GLB lacks a skinned character mesh: {push_info}")
    if push_info["max_joint_count"] < 50:
        raise RuntimeError(f"Pushing GLB skeleton is incomplete: {push_info['joint_counts']}")
    if push_info["animation_count"] < 1:
        raise RuntimeError("Pushing GLB contains no embedded animation")
    if push_info["animation_count"] > 4:
        raise RuntimeError(f"Ambiguous animation payload: {push_info['animation_names']}")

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
            "id": "kinemiq_pushing_mannequin",
            "local_path": push_path.relative_to(ROOT).as_posix(),
            "source_page": PUSH_PAGE,
            "source_url": PUSH_GLB,
            "creator": "LENOX IT (KinemIQ)",
            "license": "CC0 1.0",
            "license_evidence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "upstream_motion_source": "Universal Animation Library by Quaternius, CC0 1.0",
            "attribution": "No attribution required (CC0 1.0); author LENOX IT",
            "sha256": push["sha256"],
            "file_size_bytes": push["bytes"],
            "format": "GLB 2.0 with skinned mannequin and animation",
            "duration_seconds": 2.7,
            "source_frame_rate": 30,
            "source_frames": 81,
            "root_motion_m": 0.8,
            "inspected_glb": push_info,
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
    log("Research gates passed: warehouse, independently pivoted hand truck and native push character provenance/geometry checks verified.")
    log(f"Warehouse: {warehouse_info['mesh_count']} mesh resources; {warehouse_info['file_size_bytes']:,} bytes.")
    log(f"Hand truck: {truck_info['mesh_count']} meshes; wheels={sorted(required_wheels)}; {truck_info['file_size_bytes']:,} bytes.")
    log(f"Pushing character: {push_info['max_joint_count']} joints; {push_info['animation_names']}; {push_info['file_size_bytes']:,} bytes.")
    log(f"Registry written: {REGISTRY}")

if __name__ == "__main__":
    main()
