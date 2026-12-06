#!/usr/bin/env python3
"""Download external, licensed room and faceless-clothed character assets for a separate test."""
from __future__ import annotations

import hashlib
import json
import struct
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
LIB = ROOT / "assets" / "library"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "FRFR-3D-Docs-FacelessInterior/1.0"})

SOURCES = [
    {
        "id": "grab3d_hotel_room_2k",
        "path": "assets/library/interiors/grab3d_hotel_room_2k.glb",
        "url": "https://grab3d.com/dl/hotel-room/hotel-room.glb",
        "source_page": "https://grab3d.com/models/furniture/hotel-room/",
        "creator": "Grab3D / Cozy Isometric Rooms Kit",
        "license": "CC0 1.0",
        "attribution": "Hotel Room by Grab3D (CC0 1.0; 2K PBR download)",
        "description": "Complete 3D hotel-room interior with walls, floor, bed, luggage rack, desk, kettle and armchair; full-quality 2K PBR textures."
    },
    {
        "id": "innerscene_abstract_white_man",
        "path": "assets/library/characters/abstract-white-man-standing.glb",
        "url": "https://www.innerscene.com/api/library/abstract-white-man-3d-person-standing-9e06c5d7/download",
        "source_page": "https://www.innerscene.com/tools/library/3d-parts/abstract-white-man-3d-person-standing-9e06c5d7",
        "creator": "Innerscene, adapted from MakeHuman CC0 assets",
        "license": "CC0 1.0",
        "attribution": "Abstract white man by Innerscene, adapted from MakeHuman CC0 assets (CC0 1.0)",
        "description": "Faceless matte-white architectural scale man in a T-shirt, jeans and trainers; static imported mesh, approximately 112k triangles, 1.80 m tall. It will be rigged to an independently imported licensed humanoid skeleton for animation."
    }
]

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def valid_glb(path: Path) -> bool:
    """Validate the complete GLB v2 chunk table and parse its JSON document."""
    if not path.is_file() or path.stat().st_size < 100_000:
        return False
    file_size = path.stat().st_size
    try:
        with path.open("rb") as stream:
            header = stream.read(12)
            if len(header) != 12 or header[:4] != b"glTF":
                return False
            version, declared_size = struct.unpack("<II", header[4:12])
            if version != 2 or declared_size != file_size:
                return False
            cursor = 12
            json_document = None
            chunk_count = 0
            while cursor < file_size:
                stream.seek(cursor)
                chunk_header = stream.read(8)
                if len(chunk_header) != 8:
                    return False
                chunk_length, chunk_type = struct.unpack("<II", chunk_header)
                cursor += 8
                if chunk_length <= 0 or cursor + chunk_length > file_size:
                    return False
                chunk = stream.read(chunk_length)
                if len(chunk) != chunk_length:
                    return False
                if chunk_type == 0x4E4F534A:
                    if json_document is not None:
                        return False
                    json_document = json.loads(
                        chunk.decode("utf-8").rstrip()
                    )
                cursor += chunk_length
                chunk_count += 1
            if cursor != file_size or chunk_count < 1 or not isinstance(json_document, dict):
                return False
            return bool(json_document.get("nodes") and json_document.get("meshes"))
    except (OSError, ValueError, UnicodeDecodeError, struct.error):
        return False

def download(source: dict) -> dict:
    target = ROOT / source["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if valid_glb(target):
        print(f"[asset-cache] {source['id']} {target.stat().st_size:,} bytes", flush=True)
    else:
        partial = target.with_suffix(target.suffix + ".part")
        error = None
        for attempt in range(1, 4):
            try:
                with SESSION.get(source["url"], stream=True, timeout=(30, 180), allow_redirects=True) as response:
                    response.raise_for_status()
                    content_type = response.headers.get("content-type", "").lower()
                    with partial.open("wb") as output:
                        for chunk in response.iter_content(1024 * 1024):
                            if chunk:
                                output.write(chunk)
                if not valid_glb(partial):
                    raise IOError(
                        f"{source['id']} did not resolve to a valid GLB v2 file "
                        f"(size={partial.stat().st_size if partial.exists() else 0}, content-type={content_type})"
                    )
                partial.replace(target)
                error = None
                break
            except Exception as exc:
                error = exc
                partial.unlink(missing_ok=True)
                if attempt < 3:
                    time.sleep(attempt * 2)
        if error:
            raise RuntimeError(f"Could not download {source['id']}: {error}") from error
        print(f"[asset-download] {source['id']} {target.stat().st_size:,} bytes", flush=True)

    record = {
        "id": source["id"],
        "local_path": source["path"],
        "source_url": source["url"],
        "source_page": source["source_page"],
        "creator": source["creator"],
        "license": source["license"],
        "attribution": source["attribution"],
        "sha256": sha256(target),
        "file_size_bytes": target.stat().st_size,
        "format": "glTF Binary (GLB)",
        "description": source["description"],
    }
    return record

def main() -> None:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {"schema_version": 1, "assets": []}
    replacements = {source["id"] for source in SOURCES}
    retained = [item for item in registry.get("assets", []) if item.get("id") not in replacements]
    downloaded = [download(source) for source in SOURCES]
    registry["schema_version"] = max(1, int(registry.get("schema_version", 1)))
    registry["assets"] = retained + downloaded
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(registry, indent=2) + "\n"
    json.loads(encoded)
    temporary = REGISTRY.with_suffix(".json.tmp")
    temporary.write_text(encoded, encoding="utf-8")
    json.loads(temporary.read_text(encoding="utf-8"))
    temporary.replace(REGISTRY)
    print("[asset-manifest] Registered 2 external CC0 assets.", flush=True)

if __name__ == "__main__":
    main()
