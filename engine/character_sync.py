"""Download the CC BY 4.0 rigged mannequin and its embedded motion clips."""
from __future__ import annotations
import hashlib, json, struct
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "assets" / "library" / "characters" / "mannequin-man.glb"
REGISTRY = ROOT / "assets" / "asset_registry.json"
ASSET_ID = "fern_mannequin_man"
SOURCE_URL = "https://models.vinish.dev/animations/mannequin-man.glb"
PAGE_URL = "https://vinish.dev/free-3d-models/character-animations"
CREDIT = '"Mannequin Man" by vinish.dev (https://vinish.dev/free-3d-models/), CC BY 4.0'
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "FRFR-3D-Docs-AssetPipeline/1.0"})

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def valid_glb(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 100_000:
        return False
    with path.open("rb") as f:
        header = f.read(12)
    return len(header) == 12 and header[:4] == b"glTF" and int.from_bytes(header[4:8], "little") == 2



def retain_documentary_clips(path: Path) -> list[str]:
    """Keep only the documented everyday clips required by this production."""
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("Character asset is not a valid GLB")

    cursor = 12
    chunks: list[tuple[int, bytes]] = []
    document = None
    while cursor < len(data):
        if cursor + 8 > len(data):
            raise ValueError("Truncated GLB chunk header")
        length, chunk_type = struct.unpack_from("<II", data, cursor)
        cursor += 8
        if length < 1 or cursor + length > len(data):
            raise ValueError("Invalid GLB chunk length")
        chunk = data[cursor:cursor + length]
        cursor += length
        if chunk_type == 0x4E4F534A:
            document = json.loads(chunk.decode("utf-8").rstrip(" \\t\\r\\n\\0"))
        chunks.append((chunk_type, chunk))

    if cursor != len(data) or not isinstance(document, dict):
        raise ValueError("Character GLB has no valid JSON document")

    animations = document.get("animations") or []
    allowed_names = {"walk", "idle", "pickup"}
    kept = []
    for animation in animations:
        name = str(animation.get("name", "")).casefold()
        normalized = "".join(character for character in name if character.isalnum())
        if normalized in allowed_names:
            kept.append(animation)
    if not kept:
        raise ValueError("Character GLB contains none of the approved documentary action clips")

    document["animations"] = kept
    json_bytes = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((-len(json_bytes)) % 4)

    rebuilt_chunks: list[bytes] = []
    json_written = False
    for chunk_type, chunk in chunks:
        if chunk_type == 0x4E4F534A:
            if json_written:
                raise ValueError("Character GLB contains multiple JSON chunks")
            payload = json_bytes
            json_written = True
        else:
            payload = chunk
        rebuilt_chunks.append(struct.pack("<II", len(payload), chunk_type) + payload)

    if not json_written:
        raise ValueError("Character GLB JSON chunk not found")
    body = b"".join(rebuilt_chunks)
    output = struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body
    temporary = path.with_suffix(path.suffix + ".filtered")
    temporary.write_bytes(output)
    temporary.replace(path)
    return [str(item.get("name") or "Unnamed") for item in kept]


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    registry = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {"schema_version": 1, "assets": []}
    old = next((a for a in registry.get("assets", []) if a.get("id") == ASSET_ID), None)
    if valid_glb(TARGET) and old and digest(TARGET) == old.get("sha256"):
        print(f"[cache] verified character: {TARGET}")
        return

    partial = TARGET.with_suffix(".glb.part")
    try:
        with SESSION.get(SOURCE_URL, stream=True, timeout=(30, 180)) as response:
            response.raise_for_status()
            with partial.open("wb") as output:
                for chunk in response.iter_content(1024 * 1024):
                    if chunk:
                        output.write(chunk)
        if not valid_glb(partial):
            raise IOError("Downloaded character is not a valid GLB v2 file")
        partial.replace(TARGET)
    finally:
        partial.unlink(missing_ok=True)

    clip_names = retain_documentary_clips(TARGET)
    record = {
        "id": ASSET_ID,
        "local_path": TARGET.relative_to(ROOT).as_posix(),
        "source_url": SOURCE_URL,
        "source_page": PAGE_URL,
        "creator": "vinish.dev",
        "license": "CC BY 4.0",
        "attribution": CREDIT,
        "sha256": digest(TARGET),
        "file_size_bytes": TARGET.stat().st_size,
        "format": "glTF Binary (GLB)",
        "description": "Faceless rigged mannequin with a 65-bone Mixamo-compatible skeleton. The import pipeline retains only the everyday Walk, Idle and Pick Up animation clips.",
        "rigged": True,
        "category": "character",
        "animation_clip_names": clip_names,
        "animation_clip_count": len(clip_names),
        "animation_policy": "Everyday documentary actions only"
    }
    obsolete_ids = {ASSET_ID, "fern_casual_human", "innerscene_abstract_white_man"}
    kept = [a for a in registry.get("assets", []) if a.get("id") not in obsolete_ids]
    registry["schema_version"] = max(1, int(registry.get("schema_version", 1)))
    registry["assets"] = kept + [record]
    encoded = json.dumps(registry, indent=2) + "\n"
    json.loads(encoded)
    temporary = REGISTRY.with_suffix(".json.tmp")
    temporary.write_text(encoded, encoding="utf-8")
    json.loads(temporary.read_text(encoding="utf-8"))
    temporary.replace(REGISTRY)
    print(f"[download] {TARGET} ({TARGET.stat().st_size:,} bytes)")
    print(f"[license] {CREDIT}")

if __name__ == "__main__":
    main()
