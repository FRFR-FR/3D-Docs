"""Fetch and validate the smooth CC0 clothed human used by the documentary test."""
from __future__ import annotations
import hashlib
import json
import struct
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
SOURCE_CACHE = ROOT / "assets" / "library" / "characters" / "casual-walker-source.glb"
TARGET = ROOT / "assets" / "library" / "characters" / "casual-walker-rig.glb"
REGISTRY = ROOT / "assets" / "asset_registry.json"
ASSET_ID = "fern_casual_human"
SOURCE_URL = "https://tevy.dev/models/casual-walker/v1/lod0.glb"
SOURCE_PAGE = "https://tevy.dev/models/casual-walker"
EXPECTED_SHA256 = "60f7fec2c35fc46b848d99da4c67f43213eea6d8464aa05ac683ffacf2a576d7"
EXPECTED_BYTES = 1_789_516
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "FRFR-3D-Docs-AssetPipeline/1.0"})

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def read_glb_document(path: Path) -> dict:
    with path.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b"glTF":
            raise IOError("Character asset is not a GLB file")
        version, total_length = struct.unpack("<II", header[4:12])
        if version != 2 or total_length != path.stat().st_size:
            raise IOError("Character asset has an invalid GLB v2 header")
        remaining = total_length - 12
        while remaining >= 8:
            chunk_header = stream.read(8)
            if len(chunk_header) != 8:
                break
            chunk_length, chunk_type = struct.unpack("<II", chunk_header)
            chunk = stream.read(chunk_length)
            remaining -= 8 + chunk_length
            if chunk_type == 0x4E4F534A:
                return json.loads(chunk.decode("utf-8").rstrip(" \t\r\n\0"))
    raise IOError("Character GLB has no JSON document")

def write_animation_only_glb(source: Path, destination: Path) -> None:
    """Remove donor geometry and texture extensions; retain skeleton, skin and animation data."""
    chunks = []
    with source.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b"glTF":
            raise IOError("Source character asset is not a GLB file")
        version, total_length = struct.unpack("<II", header[4:12])
        if version != 2 or total_length != source.stat().st_size:
            raise IOError("Source character asset has an invalid GLB v2 header")
        remaining = total_length - 12
        while remaining:
            chunk_header = stream.read(8)
            if len(chunk_header) != 8:
                raise IOError("Truncated GLB chunk header")
            chunk_length, chunk_type = struct.unpack("<II", chunk_header)
            chunk = stream.read(chunk_length)
            if len(chunk) != chunk_length:
                raise IOError("Truncated GLB chunk")
            chunks.append((chunk_type, chunk))
            remaining -= 8 + chunk_length
    json_chunks = [chunk for kind, chunk in chunks if kind == 0x4E4F534A]
    if len(json_chunks) != 1:
        raise IOError("Expected exactly one GLB JSON chunk")
    document = json.loads(json_chunks[0].decode("utf-8").rstrip())
    # The donor's display mesh is discarded by the scene builder. Strip it before import
    # so Blender never needs the donor's KHR_texture_basisu-compressed display textures.
    for node in document.get("nodes", []):
        node.pop("mesh", None)
    for key in ("meshes", "materials", "textures", "images", "samplers"):
        document.pop(key, None)
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in document:
            document[key] = [name for name in document[key] if name != "KHR_texture_basisu"]
            if not document[key]:
                document.pop(key)
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    output_chunks = [(0x4E4F534A, encoded)]
    output_chunks.extend((kind, chunk) for kind, chunk in chunks if kind != 0x4E4F534A)
    total = 12 + sum(8 + len(chunk) for _kind, chunk in output_chunks)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as stream:
        stream.write(b"glTF" + struct.pack("<II", 2, total))
        for kind, chunk in output_chunks:
            stream.write(struct.pack("<II", len(chunk), kind))
            stream.write(chunk)

def validate_character(path: Path) -> tuple[int, list[str], list[str]]:
    document = read_glb_document(path)
    skins = document.get("skins", [])
    nodes = document.get("nodes", [])
    animations = document.get("animations", [])
    bone_count = max((len(skin.get("joints", [])) for skin in skins), default=0)
    animation_names = [str(action.get("name", "")) for action in animations]
    normalized = {name.casefold() for name in animation_names}
    if bone_count < 50:
        raise RuntimeError(f"Expected a full humanoid rig (50+ bones); found {bone_count}")
    if not {"walk", "idle"}.issubset(normalized):
        raise RuntimeError(f"Character is missing native Walk/Idle clips: {animation_names}")
    joint_names = sorted({
        str(nodes[index].get("name", ""))
        for skin in skins
        for index in skin.get("joints", [])
        if 0 <= index < len(nodes) and nodes[index].get("name")
    })
    def norm(value: str) -> str:
        return "".join(ch for ch in value.casefold() if ch.isalnum()).replace("mixamorig", "")
    names = {norm(name) for name in joint_names}
    required_aliases = (
        {"righthand", "handr", "rhand"},
        {"leftfoot", "footl", "lfoot"},
        {"rightfoot", "footr", "rfoot"},
    )
    missing = [sorted(group) for group in required_aliases if not any(
        any(name == alias or name.endswith(alias) for alias in group) for name in names
    )]
    if missing:
        raise RuntimeError(f"Character bone map is incomplete; missing aliases {missing}; found: {joint_names}")
    return bone_count, animation_names, joint_names

def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    old_registry = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {
        "schema_version": 1, "assets": []
    }
    if SOURCE_CACHE.is_file() and SOURCE_CACHE.stat().st_size == EXPECTED_BYTES:
        current_sha = sha256(SOURCE_CACHE)
    else:
        current_sha = ""
    if current_sha.lower() != EXPECTED_SHA256:
        partial = SOURCE_CACHE.with_suffix(".glb.part")
        try:
            with SESSION.get(SOURCE_URL, stream=True, timeout=(30, 180)) as response:
                response.raise_for_status()
                with partial.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        if chunk:
                            output.write(chunk)
            if partial.stat().st_size != EXPECTED_BYTES:
                raise IOError(f"Unexpected character file size: {partial.stat().st_size}; expected {EXPECTED_BYTES}")
            downloaded_sha = sha256(partial)
            if downloaded_sha.lower() != EXPECTED_SHA256:
                raise IOError(f"Character SHA-256 mismatch: {downloaded_sha}")
            read_glb_document(partial)
            partial.replace(SOURCE_CACHE)
        finally:
            partial.unlink(missing_ok=True)
    if SOURCE_CACHE.stat().st_size != EXPECTED_BYTES or sha256(SOURCE_CACHE).lower() != EXPECTED_SHA256:
        raise IOError("Cached source character failed size/SHA-256 verification")

    write_animation_only_glb(SOURCE_CACHE, TARGET)
    bone_count, animation_names, joint_names = validate_character(TARGET)
    output_document = read_glb_document(TARGET)
    used = output_document.get("extensionsUsed", [])
    required = output_document.get("extensionsRequired", [])
    if "KHR_texture_basisu" in used or "KHR_texture_basisu" in required:
        raise RuntimeError("Animation-only GLB still declares unsupported KHR_texture_basisu")
    if any("KHR_texture_basisu" in json.dumps(node) for node in output_document.get("nodes", [])):
        raise RuntimeError("Animation-only GLB retained unsupported texture extension references")

    record = {
        "id": ASSET_ID,
        "local_path": TARGET.relative_to(ROOT).as_posix(),
        "source_url": SOURCE_URL,
        "source_page": SOURCE_PAGE,
        "creator": "tevy.dev",
        "license": "CC0 1.0",
        "attribution": "Casual Walker by tevy.dev (CC0 1.0; attribution not required)",
        "sha256": sha256(TARGET),
        "file_size_bytes": TARGET.stat().st_size,
        "format": "glTF Binary (GLB), animation-only donor (display geometry and textures stripped)",
        "description": "Imported humanoid skeleton and native animation clips; display geometry is stripped because the separate faceless character mesh is used.",
        "bone_count": bone_count,
        "animation_names": animation_names,
        "joint_names": joint_names,
        "purpose": "animation_rig_source",
    }
    preserved = [item for item in old_registry.get("assets", []) if item.get("id") not in {ASSET_ID, "fern_mannequin_man", "fern_pickup_motion_source"}]
    old_registry["schema_version"] = max(1, int(old_registry.get("schema_version", 1)))
    old_registry["assets"] = preserved + [record]
    encoded_registry = json.dumps(old_registry, indent=2) + "\n"
    json.loads(encoded_registry)
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    temporary_registry = REGISTRY.with_suffix(".json.tmp")
    temporary_registry.write_text(encoded_registry, encoding="utf-8")
    json.loads(temporary_registry.read_text(encoding="utf-8"))
    temporary_registry.replace(REGISTRY)
    print(f"[human] Verified {bone_count}-bone animation rig; embedded clips: {animation_names}")
    print(f"[human] Source SHA-256: {EXPECTED_SHA256}")
    print(f"[human] Stripped rig SHA-256: {sha256(TARGET)}; bytes={TARGET.stat().st_size}")
    print("[license] CC0 1.0; no attribution required")

if __name__ == "__main__":
    main()
