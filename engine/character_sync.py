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

def strip_extension_recursive(value, extension_name: str) -> None:
    """Remove one unsupported glTF extension wherever it is declared."""
    if isinstance(value, dict):
        value.pop(extension_name, None)
        for child in list(value.values()):
            strip_extension_recursive(child, extension_name)
    elif isinstance(value, list):
        for child in value:
            strip_extension_recursive(child, extension_name)


def strip_texture_bindings(value) -> None:
    """Remove glTF texture bindings recursively while preserving material factors."""
    if isinstance(value, dict):
        for key in list(value):
            if str(key).casefold().endswith("texture"):
                del value[key]
            else:
                strip_texture_bindings(value[key])
    elif isinstance(value, list):
        for item in value:
            strip_texture_bindings(item)


def write_blender_compatible_glb(source: Path, destination: Path) -> None:
    """Keep the licensed skinned mesh, rig and clips; remove unsupported texture payloads."""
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
    document = json.loads(json_chunks[0].decode("utf-8").rstrip(" \t\r\n\0"))

    # Preserve all mesh nodes, primitive attributes, skin bindings, skeleton
    # nodes and animation channels. Only texture maps are removed because the
    # Blender build does not decode the source's KHR_texture_basisu payload.
    for material in document.get("materials", []):
        strip_texture_bindings(material)

    for key in ("textures", "images", "samplers"):
        document.pop(key, None)
    strip_extension_recursive(document, "KHR_texture_basisu")

    for key in ("extensionsUsed", "extensionsRequired"):
        if key in document:
            document[key] = [
                name for name in document[key]
                if name != "KHR_texture_basisu"
            ]
            if not document[key]:
                document.pop(key)

    # Fail before Blender import if the source is not a real skinned character.
    mesh_nodes = [
        node for node in document.get("nodes", [])
        if isinstance(node.get("mesh"), int)
    ]
    skinned_mesh_nodes = [
        node for node in mesh_nodes
        if isinstance(node.get("skin"), int)
    ]
    if not document.get("meshes") or not mesh_nodes or not skinned_mesh_nodes:
        raise RuntimeError(
            "Character GLB must retain visible mesh nodes with skin bindings; "
            f"meshes={len(document.get('meshes', []))}, "
            f"mesh_nodes={len(mesh_nodes)}, skinned_nodes={len(skinned_mesh_nodes)}"
        )

    accessors = document.get("accessors", [])
    skins = document.get("skins", [])
    if len(skinned_mesh_nodes) != len(mesh_nodes):
        raise RuntimeError(
            f"Every visible character mesh must be skinned; "
            f"mesh nodes={len(mesh_nodes)}, skinned nodes={len(skinned_mesh_nodes)}"
        )
    for node in mesh_nodes:
        if not 0 <= node["mesh"] < len(document["meshes"]):
            raise RuntimeError(f"Character node has an invalid mesh index: {node.get('name')}")
        if not 0 <= node["skin"] < len(skins):
            raise RuntimeError(f"Character node has an invalid skin index: {node.get('name')}")
    for skin_index, skin in enumerate(skins):
        joints = skin.get("joints", [])
        if len(joints) < 50 or any(not isinstance(joint, int) or not 0 <= joint < len(document["nodes"]) for joint in joints):
            raise RuntimeError(f"Character skin {skin_index} has invalid or incomplete joint references")
        skeleton = skin.get("skeleton")
        if skeleton is not None and not 0 <= skeleton < len(document["nodes"]):
            raise RuntimeError(f"Character skin {skin_index} has an invalid skeleton node")
    vertex_count = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            attributes = primitive.get("attributes", {})
            position_index = attributes.get("POSITION")
            joints_index = attributes.get("JOINTS_0")
            weights_index = attributes.get("WEIGHTS_0")
            for label, index in (("POSITION", position_index), ("JOINTS_0", joints_index), ("WEIGHTS_0", weights_index)):
                if not isinstance(index, int) or not 0 <= index < len(accessors):
                    raise RuntimeError(f"Character mesh primitive has no valid {label} accessor")
            vertex_counts = {
                int(accessors[position_index].get("count", 0)),
                int(accessors[joints_index].get("count", 0)),
                int(accessors[weights_index].get("count", 0)),
            }
            if len(vertex_counts) != 1:
                raise RuntimeError(f"Character mesh skin attributes have mismatched vertex counts: {vertex_counts}")
            vertex_count += int(accessors[position_index].get("count", 0))
    if vertex_count < 1000:
        raise RuntimeError(f"Character mesh is unexpectedly small: {vertex_count} vertices")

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
    print(
        f"[human] Preserved skinned geometry: meshes={len(document['meshes'])}, "
        f"skinned nodes={len(skinned_mesh_nodes)}, vertices={vertex_count}"
    )

def validate_character(path: Path) -> tuple[int, list[str], list[str], int, int]:
    document = read_glb_document(path)
    skins = document.get("skins", [])
    nodes = document.get("nodes", [])
    animations = document.get("animations", [])
    mesh_defs = document.get("meshes", [])
    mesh_nodes = [node for node in nodes if isinstance(node.get("mesh"), int)]
    skinned_mesh_nodes = [node for node in mesh_nodes if isinstance(node.get("skin"), int)]
    if not mesh_defs or not mesh_nodes or not skinned_mesh_nodes:
        raise RuntimeError(
            f"Expected visible skinned character geometry; meshes={len(mesh_defs)}, "
            f"mesh_nodes={len(mesh_nodes)}, skinned_nodes={len(skinned_mesh_nodes)}"
        )
    accessors = document.get("accessors", [])
    if len(skinned_mesh_nodes) != len(mesh_nodes):
        raise RuntimeError("At least one visible character mesh is not bound to a skin")
    for node in mesh_nodes:
        if not 0 <= node["mesh"] < len(mesh_defs):
            raise RuntimeError(f"Character node has invalid mesh index: {node.get('name')}")
        if not 0 <= node["skin"] < len(document.get("skins", [])):
            raise RuntimeError(f"Character node has invalid skin index: {node.get('name')}")
    vertex_count = 0
    for mesh in mesh_defs:
        for primitive in mesh.get("primitives", []):
            attributes = primitive.get("attributes", {})
            indexes = [attributes.get(name) for name in ("POSITION", "JOINTS_0", "WEIGHTS_0")]
            if any(not isinstance(index, int) or not 0 <= index < len(accessors) for index in indexes):
                raise RuntimeError("Character mesh primitive has invalid POSITION/JOINTS_0/WEIGHTS_0 accessors")
            counts = {int(accessors[index].get("count", 0)) for index in indexes}
            if len(counts) != 1:
                raise RuntimeError(f"Character mesh skin attributes have mismatched vertex counts: {counts}")
            vertex_count += int(accessors[indexes[0]].get("count", 0))
    if vertex_count < 1000:
        raise RuntimeError(f"Character mesh is unexpectedly small: {vertex_count} vertices")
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
    return bone_count, animation_names, joint_names, len(mesh_defs), vertex_count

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

    write_blender_compatible_glb(SOURCE_CACHE, TARGET)
    bone_count, animation_names, joint_names, mesh_count, vertex_count = validate_character(TARGET)
    output_document = read_glb_document(TARGET)
    output_accessors = output_document.get("accessors", [])
    output_mesh_nodes = [
        (index, node) for index, node in enumerate(output_document.get("nodes", []))
        if isinstance(node.get("mesh"), int)
    ]
    for node_index, node in output_mesh_nodes:
        mesh_index = node["mesh"]
        mesh = output_document.get("meshes", [])[mesh_index]
        primitive_bounds = []
        for primitive in mesh.get("primitives", []):
            position_index = primitive.get("attributes", {}).get("POSITION")
            accessor = output_accessors[position_index] if isinstance(position_index, int) and position_index < len(output_accessors) else {}
            primitive_bounds.append({
                "position_accessor": position_index,
                "count": accessor.get("count"),
                "min": accessor.get("min"),
                "max": accessor.get("max"),
            })
        print(
            f"[human][glb-source-audit] mesh node={node_index} name={node.get('name')!r}; "
            f"mesh={mesh_index}; skin={node.get('skin')}; "
            f"translation={node.get('translation')}; rotation={node.get('rotation')}; "
            f"scale={node.get('scale')}; matrix={node.get('matrix')}; "
            f"primitive POSITION bounds={primitive_bounds}"
        )
    used = output_document.get("extensionsUsed", [])
    required = output_document.get("extensionsRequired", [])
    if "KHR_texture_basisu" in used or "KHR_texture_basisu" in required:
        raise RuntimeError("Blender-compatible GLB still declares unsupported KHR_texture_basisu")
    if "KHR_texture_basisu" in json.dumps(output_document):
        raise RuntimeError("Blender-compatible GLB retained unsupported KHR_texture_basisu references")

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
        "format": "glTF Binary (GLB), skinned character mesh and native animation clips; texture maps removed for Blender compatibility",
        "description": "Imported Casual Walker clothed character geometry, humanoid skeleton and native animations; original material base colours are retained.",
        "bone_count": bone_count,
        "mesh_count": mesh_count,
        "vertex_count": vertex_count,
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
    print(f"[human] Verified {bone_count}-bone skinned character; meshes={mesh_count}, vertices={vertex_count}; clips={animation_names}")
    print(f"[human] Source SHA-256: {EXPECTED_SHA256}")
    print(f"[human] Blender-compatible character SHA-256: {sha256(TARGET)}; bytes={TARGET.stat().st_size}")
    print("[license] CC0 1.0; no attribution required")

if __name__ == "__main__":
    main()
