"""Import an episode's registered assets and save a Blender project."""
import json
import sys
from pathlib import Path
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from asset_library import import_episode_assets


def main():
    args = sys.argv
    if "--" not in args or len(args) <= args.index("--") + 1:
        raise SystemExit("Usage: blender -b --python engine/render_scene.py -- path/to/episode.json")
    episode_file = Path(args[args.index("--") + 1]).resolve()
    episode = json.loads(episode_file.read_text(encoding="utf-8"))
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = episode.get("resolution", [1280, 720])
    scene.render.resolution_percentage = 100
    scene.render.fps = int(episode.get("fps", 24))
    scene.frame_start = int(episode.get("frame_start", 1))
    scene.frame_end = int(episode.get("frame_end", 240))
    imported = import_episode_assets(episode.get("assets", []))
    count = sum(len(items) for items in imported.values())
    print(f"Imported {count} objects from {len(imported)} registered assets.")
    out = (ROOT / episode.get("output", "output/example")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    project = out / f"{episode.get('episode_id', 'episode')}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    print(f"Saved project: {project}")


if __name__ == "__main__":
    main()
