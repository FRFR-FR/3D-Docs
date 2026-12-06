"""Download a curated CC0 Poly Haven pack into the ignored local asset library."""
from __future__ import annotations
import gzip, hashlib, json, os, shutil, subprocess, time
from pathlib import Path
from typing import Any
import requests

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "assets" / "library" / "polyhaven"
REGISTRY = ROOT / "assets" / "asset_registry.json"
API = "https://api.polyhaven.com"
USER_AGENT = "FRFR-3D-Docs-AssetPipeline/1.0"
RESOLUTION = (os.getenv("POLYHAVEN_RESOLUTION") or "2k").strip().lower()
DEFAULT_MODEL_IDS = ("metal_office_desk", "ArmChair_01", "hanging_industrial_lamp", "wooden_crate_01")
MODEL_IDS = tuple(
    item.strip() for item in os.getenv("POLYHAVEN_MODEL_IDS", ",".join(DEFAULT_MODEL_IDS)).split(",")
    if item.strip()
)
INCLUDE_HDRI = os.getenv("POLYHAVEN_INCLUDE_HDRI", "true").strip().lower() in {"1", "true", "yes", "on"}
HDRI_ID = "abandoned_factory_canteen_01"
if not MODEL_IDS:
    raise RuntimeError("POLYHAVEN_MODEL_IDS resolved to an empty asset list")
if len(set(MODEL_IDS)) != len(MODEL_IDS):
    raise RuntimeError(f"POLYHAVEN_MODEL_IDS contains duplicates: {MODEL_IDS}")
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": USER_AGENT})

def get_json(url: str) -> dict[str, Any]:
    response = SESSION.get(url, timeout=(20, 90))
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise TypeError(f"Expected JSON object from {url}")
    return data

def hash_file(path: Path, algorithm: str = "sha256") -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def validate_download(path: Path) -> None:
    """Verify native and compressed Blender project files before importing them."""
    if path.suffix.lower() != ".blend" and not path.name.lower().endswith(".blend.part"):
        return
    with path.open("rb") as stream:
        header = stream.read(12)
    if len(header) < 12:
        raise IOError(f"Truncated Blender project file: {path.name}")

    if header[:7] == b"BLENDER":
        print(f"[validate] {path.name}: native Blender signature OK")
        return

    # Recent Poly Haven .blend downloads can use Zstandard framing.
    if header[:4] == bytes((0x28, 0xB5, 0x2F, 0xFD)):
        zstd = shutil.which("zstd")
        if not zstd:
            raise RuntimeError("The zstd verifier is required for compressed Poly Haven .blend files")
        test = subprocess.run([zstd, "-t", str(path)], check=False, capture_output=True, text=True)
        if test.returncode != 0:
            raise IOError(
                f"Invalid Zstandard Blender payload: {path.name}; "
                f"{test.stderr.strip() or test.stdout.strip()}"
            )
        # Also make sure the decompressed payload is actually a Blender project.
        process = subprocess.Popen(
            [zstd, "-dcq", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            inner_header = process.stdout.read(12) if process.stdout else b""
        finally:
            if process.stdout:
                process.stdout.close()
            process.terminate()
            process.wait(timeout=10)
        if inner_header[:7] != b"BLENDER":
            raise IOError(f"Zstandard payload does not contain a Blender project: {path.name}")
        print(f"[validate] {path.name}: Zstandard stream and Blender payload OK")
        return

    # Older Poly Haven projects may be GZIP-wrapped .blend files.
    if header[:2] == bytes((0x1F, 0x8B)):
        gzip_bin = shutil.which("gzip")
        if not gzip_bin:
            raise RuntimeError("The gzip verifier is required for compressed Poly Haven .blend files")
        test = subprocess.run([gzip_bin, "-t", str(path)], check=False, capture_output=True, text=True)
        if test.returncode != 0:
            raise IOError(
                f"Invalid GZIP Blender payload: {path.name}; "
                f"{test.stderr.strip() or test.stdout.strip()}"
            )
        with gzip.open(path, "rb") as stream:
            inner_header = stream.read(12)
        if inner_header[:7] != b"BLENDER":
            raise IOError(f"GZIP payload does not contain a Blender project: {path.name}")
        print(f"[validate] {path.name}: GZIP stream and Blender payload OK")
        return

    raise IOError(f"Invalid Blender project file: {path.name}; header={header[:12]!r}")

def download(info: dict[str, Any], target: Path) -> None:
    url = info.get("url")
    if not url or not url.startswith("https://"):
        raise ValueError("Refusing invalid asset URL")
    target.parent.mkdir(parents=True, exist_ok=True)
    expected = info.get("md5")
    if target.is_file() and target.stat().st_size and (not expected or hash_file(target, "md5") == expected):
        validate_download(target)
        print(f"[cache] {target}")
        return
    partial = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, 4):
        try:
            with SESSION.get(url, stream=True, timeout=(30, 180)) as response:
                response.raise_for_status()
                with partial.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        if chunk:
                            output.write(chunk)
            if partial.stat().st_size == 0:
                raise IOError("Empty download")
            if expected and hash_file(partial, "md5") != expected:
                raise IOError(f"MD5 mismatch: {target.name}")
            validate_download(partial)
            partial.replace(target)
            print(f"[download] {target} ({target.stat().st_size:,} bytes)")
            return
        except Exception:
            partial.unlink(missing_ok=True)
            if attempt == 3:
                raise
            time.sleep(attempt * 2)

def select_resolution(variants: dict, requested: str | None) -> str:
    requested = (requested or "2k").strip().lower()
    if not requested.endswith("k") or not requested[:-1].isdigit():
        print(f"[warning] Invalid resolution {requested!r}; using 2k.")
        requested = "2k"
    available = []
    for key, value in variants.items():
        if isinstance(value, dict) and key.endswith("k") and key[:-1].isdigit():
            available.append((int(key[:-1]), key))
    if not available:
        raise RuntimeError("No numeric downloadable resolution variants found")
    available.sort()
    requested_size = int(requested[:-1])
    eligible = [key for size, key in available if size <= requested_size]
    selected = eligible[-1] if eligible else available[0][1]
    if selected != requested:
        print(f"[resolution] Requested {requested}; using available {selected}.")
    return selected

def model_record(asset_id: str, metadata: dict) -> dict:
    files = get_json(f"{API}/files/{asset_id}")
    variants = files.get("blend", {})
    resolution = select_resolution(variants, RESOLUTION)
    blend_info = variants[resolution].get("blend")
    if not blend_info:
        raise RuntimeError(f"{asset_id}: no .blend file at {resolution}")
    folder = LIB / asset_id
    blend_path = folder / f"{asset_id}.blend"
    download(blend_info, blend_path)
    for relative, dependency in (blend_info.get("include") or {}).items():
        relative_path = Path(relative)
        if relative_path.is_absolute() or ".." in relative_path.parts:
            raise ValueError(f"Unsafe dependency path: {relative}")
        download(dependency, folder / relative_path)
    authors = metadata.get("authors") or {}
    creator = ", ".join(authors.keys()) if authors else "Poly Haven contributor"
    return {
        "id": asset_id, "local_path": blend_path.relative_to(ROOT).as_posix(),
        "source_url": f"https://polyhaven.com/a/{asset_id}", "creator": creator,
        "license": "CC0 1.0", "attribution": f"{creator} / Poly Haven (CC0 1.0)",
        "sha256": hash_file(blend_path), "resolution": resolution,
        "file_size_bytes": blend_path.stat().st_size,
        "polyhaven_metadata": {
            "name": metadata.get("name", asset_id),
            "description": metadata.get("description", ""),
            "polycount": metadata.get("polycount"),
            "max_resolution": metadata.get("max_resolution")
        }
    }

def hdri_record() -> dict:
    files = get_json(f"{API}/files/{HDRI_ID}")
    variants = files.get("hdri", {})
    resolution = select_resolution(variants, RESOLUTION)
    info = variants[resolution].get("hdr")
    if not info:
        raise RuntimeError(f"{HDRI_ID}: HDR unavailable at {resolution}")
    target = LIB / HDRI_ID / f"{HDRI_ID}_{resolution}.hdr"
    download(info, target)
    return {
        "id": HDRI_ID, "local_path": target.relative_to(ROOT).as_posix(),
        "source_url": f"https://polyhaven.com/a/{HDRI_ID}",
        "creator": "Poly Haven contributor", "license": "CC0 1.0",
        "attribution": "Poly Haven (CC0 1.0)", "sha256": hash_file(target),
        "resolution": resolution, "file_size_bytes": target.stat().st_size, "type": "hdri"
    }

def main() -> None:
    LIB.mkdir(parents=True, exist_ok=True)
    models = get_json(f"{API}/assets?t=models")
    missing = [asset_id for asset_id in MODEL_IDS if asset_id not in models]
    if missing:
        raise RuntimeError(f"Poly Haven model IDs not found: {missing}")
    records = [model_record(asset_id, models[asset_id]) for asset_id in MODEL_IDS]
    replaced = set(MODEL_IDS)
    if INCLUDE_HDRI:
        hdris = get_json(f"{API}/assets?t=hdris")
        if HDRI_ID not in hdris:
            raise RuntimeError(f"{HDRI_ID} HDRI not found")
        records.append(hdri_record())
        replaced.add(HDRI_ID)
    registry = json.loads(REGISTRY.read_text(encoding="utf-8")) if REGISTRY.exists() else {"schema_version": 1, "assets": []}
    retained = [entry for entry in registry.get("assets", []) if entry.get("id") not in replaced]
    registry["schema_version"] = max(1, int(registry.get("schema_version", 1)))
    registry["assets"] = retained + records
    registry["powered_by"] = "Poly Haven"
    encoded = json.dumps(registry, indent=2) + "\n"
    json.loads(encoded)
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    temporary = REGISTRY.with_suffix(".json.tmp")
    temporary.write_text(encoded, encoding="utf-8")
    json.loads(temporary.read_text(encoding="utf-8"))
    temporary.replace(REGISTRY)
    hdri_count = 1 if INCLUDE_HDRI else 0
    print(
        f"Imported asset files: {len(MODEL_IDS)} models + {hdri_count} HDRI(s). "
        f"Resolution={RESOLUTION}. Powered by Poly Haven."
    )

if __name__ == "__main__":
    main()
