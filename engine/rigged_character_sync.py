#!/usr/bin/env python3
"""Sync licensed, animated documentary character assets from their original sources."""
from __future__ import annotations

import hashlib
import json
import struct
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"
LIBRARY = ROOT / "assets" / "library" / "characters"

# Only add assets whose specific model page states its licence and embedded clips.
SOURCES = [
    {
        "id": "bake3d_fox",
        "filename": "bake3d-fox-animated.glb",
        "url": "https://bake3d.ai/samples/free/bake3d-fox-animated.glb",
        "page": "https://bake3d.ai/free-3d-models",
        "creator": "Bake3D",
        "license": "CC BY 4.0",
        "attribution": '"Fox" by Bake3D (https://bake3d.ai), licensed under CC BY 4.0',
        "description": "Textured, rigged fox with 29 bones and three embedded clips: walk, tail wag, and look around. 2K base-colour texture.",
        "minimum_animations": 3,
        "category": "animal",
    },
    {
        "id": "bake3d_old_man",
        "filename": "bake3d-person-animated.glb",
        "url": "https://bake3d.ai/samples/free/bake3d-person-animated.glb",
        "page": "https://bake3d.ai/free-3d-models",
        "creator": "Bake3D",
        "license": "CC BY 4.0",
        "attribution": '"Old Man" by Bake3D (https://bake3d.ai), licensed under CC BY 4.0',
        "description": "Textured, rigged fictional older adult with 27 bones and five embedded clips: walk, run, idle, look around, and a short intro. 2K base-colour texture.",
        "minimum_animations": 5,
        "category": "character",
    },
    {
        "id": "bake3d_trex",
        "filename": "bake3d-trex-animated.glb",
        "url": "https://bake3d.ai/samples/free/bake3d-trex-animated.glb",
        "page": "https://bake3d.ai/free-3d-models",
        "creator": "Bake3D",
        "license": "CC BY 4.0",
        "attribution": '"T. rex" by Bake3D (https://bake3d.ai), licensed under CC BY 4.0',
        "description": "Textured, rigged Tyrannosaurus model with 36 bones and four embedded everyday movement clips: walk, idle, look around, and intro. 2K base-colour texture.",
        "minimum_animations": 4,
        "category": "animal",
    },
]

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "FRFR-3D-Docs-AssetPipeline/1.0"})


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_glb(path: Path) -> dict:
    size = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b"glTF":
            raise ValueError(f"{path.name}: invalid GLB header")
        version, declared_size = struct.unpack("<II", header[4:12])
        if version != 2 or declared_size != size:
            raise ValueError(f"{path.name}: invalid GLB v2 version or byte length")

        document = None
        cursor = 12
        while cursor < size:
            stream.seek(cursor)
            chunk_header = stream.read(8)
            if len(chunk_header) != 8:
                raise ValueError(f"{path.name}: truncated GLB chunk header")
            chunk_length, chunk_type = struct.unpack("<II", chunk_header)
            cursor += 8
            if chunk_length < 1 or cursor + chunk_length > size:
                raise ValueError(f"{path.name}: invalid GLB chunk length")
            chunk = stream.read(chunk_length)
            if len(chunk) != chunk_length:
                raise ValueError(f"{path.name}: truncated GLB chunk")
            if chunk_type == 0x4E4F534A:
                document = json.loads(chunk.decode("utf-8").rstrip(" \t\r\n\0"))
            cursor += chunk_length

        if cursor != size or not isinstance(document, dict):
            raise ValueError(f"{path.name}: missing or malformed GLB JSON document")

    animations = document.get("animations") or []
    skins = document.get("skins") or []
    meshes = document.get("meshes") or []
    nodes = document.get("nodes") or []
    if not animations or not skins or not meshes or not nodes:
        raise ValueError(f"{path.name}: expected a skinned mesh with embedded animations")
    clip_names = [str(item.get("name") or f"Animation_{i+1}") for i, item in enumerate(animations)]
    bone_count = max((len(skin.get("joints") or []) for skin in skins), default=0)
    return {
        "animation_clip_names": clip_names,
        "animation_clip_count": len(animations),
        "bone_count": bone_count,
        "mesh_count": len(meshes),
    }


def download(source: dict) -> dict:
    target = LIBRARY / source["filename"]
    target.parent.mkdir(parents=True, exist_ok=True)

    if not target.is_file():
        partial = target.with_suffix(target.suffix + ".part")
        error = None
        for attempt in range(1, 4):
            try:
                with SESSION.get(source["url"], stream=True, timeout=(30, 180)) as response:
                    response.raise_for_status()
                    with partial.open("wb") as output:
                        for block in response.iter_content(1024 * 1024):
                            if block:
                                output.write(block)
                inspect_glb(partial)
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

    inspection = inspect_glb(target)
    if inspection["animation_clip_count"] < source["minimum_animations"]:
        raise ValueError(
            f"{source['id']} has {inspection['animation_clip_count']} clips; "
            f"expected at least {source['minimum_animations']}"
        )
    return {
        "id": source["id"],
        "local_path": target.relative_to(ROOT).as_posix(),
        "source_url": source["url"],
        "source_page": source["page"],
        "creator": source["creator"],
        "license": source["license"],
        "attribution": source["attribution"],
        "sha256": sha256(target),
        "file_size_bytes": target.stat().st_size,
        "format": "glTF Binary (GLB)",
        "category": source["category"],
        "rigged": True,
        "description": source["description"],
        **inspection,
        "validation": "GLB v2, skinned mesh and embedded animation clips verified",
    }


def main() -> None:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {
        "schema_version": 1,
        "assets": [],
    }
    records = []
    for source in SOURCES:
        record = download(source)
        records.append(record)
        print(
            f"[asset-ok] {record['id']}: {record['bone_count']} bones, "
            f"{record['animation_clip_count']} clips, {record['file_size_bytes']:,} bytes"
        )

    replaced = {record["id"] for record in records}
    retained = [item for item in registry.get("assets", []) if item.get("id") not in replaced]
    registry["schema_version"] = max(1, int(registry.get("schema_version", 1)))
    registry["assets"] = retained + records
    temporary = REGISTRY.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
    json.loads(temporary.read_text(encoding="utf-8"))
    temporary.replace(REGISTRY)
    print(f"[asset-library] registered {len(records)} Bake3D rigged characters")


if __name__ == "__main__":
    main()
