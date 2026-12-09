"""Import registered external assets; never procedurally create subjects."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "assets" / "asset_registry.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_asset(asset_id: str) -> dict:
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    matches = [item for item in data.get("assets", []) if item.get("id") == asset_id]
    if len(matches) != 1:
        raise ValueError(f"Expected one registry record for {asset_id}; found {len(matches)}")
    asset = matches[0]
    required = ("local_path", "source_url", "creator", "license", "attribution")
    missing = [key for key in required if not asset.get(key)]
    if missing:
        raise ValueError(f"{asset_id} missing metadata: {', '.join(missing)}")
    return asset


def import_asset(asset_id: str):
    import bpy
    asset = get_asset(asset_id)
    if asset.get("category") not in {"human", "animal", "vehicle", "furniture", "environment", "decor"}:
        raise ValueError(f"Asset category is not permitted by current library policy: {asset.get('category')}")
    if "mannequin" in asset_id.casefold() or "mannequin" in str(asset.get("name", "")).casefold():
        raise ValueError("Mannequin assets are forbidden by the current documentary asset policy")
    path = (ROOT / asset["local_path"]).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Missing asset file: {path}. No procedural substitute will be generated.")
    expected = asset.get("sha256")
    if expected and sha256_file(path).lower() != expected.lower():
        raise ValueError(f"SHA-256 mismatch for asset {asset_id}")
    ext = path.suffix.lower()
    if ext == ".blend":
        with bpy.data.libraries.load(str(path), link=False) as (source, target):
            target.objects = list(source.objects)
        objects = [obj for obj in target.objects if obj]
        for obj in objects:
            bpy.context.scene.collection.objects.link(obj)
        return objects
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    else:
        raise ValueError(f"Unsupported format: {ext}")
    return list(bpy.context.selected_objects)


def import_episode_assets(asset_ids: list[str]) -> dict:
    return {asset_id: import_asset(asset_id) for asset_id in asset_ids}
