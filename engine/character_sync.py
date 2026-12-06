"""Fetch the externally authored, pre-rigged Vinish.Dev Casual People pack."""
from __future__ import annotations
import hashlib
import json
import os
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "assets" / "library" / "characters" / "casual_people"
REGISTRY = ROOT / "assets" / "asset_registry.json"
ZIP_URL = "https://vinish-models.pages.dev/casual-people/casual-people.zip"
PAGE_URL = "https://vinish.dev/free-3d-models/casual-people"
EXPECTED = {
    "man-in-hoodie.glb",
    "woman-in-summer-dress.glb",
    "man-in-shorts-and-cap.glb",
    "woman-in-denim-jacket.glb",
    "man-in-flannel-shirt.glb",
    "woman-in-oversized-sweater.glb",
    "older-man-in-cardigan.glb",
    "woman-in-puffer-jacket.glb",
    "man-with-backpack.glb",
    "woman-in-dungarees.glb",
    "man-in-polo-shirt.glb",
    "woman-in-tracksuit.glb",
}
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "FRFR-3D-Docs-AssetPipeline/1.0"})

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def is_glb(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 100_000:
        return False
    with path.open("rb") as stream:
        header = stream.read(12)
    return (
        len(header) == 12
        and header[:4] == b"glTF"
        and int.from_bytes(header[4:8], "little") == 2
        and int.from_bytes(header[8:12], "little") == path.stat().st_size
    )

def download_pack() -> None:
    LIB.mkdir(parents=True, exist_ok=True)
    cached = all(is_glb(LIB / name) for name in EXPECTED)
    if not cached:
        archive_path = LIB / "casual-people-pack.zip.part"
        try:
            for attempt in range(1, 4):
                try:
                    with SESSION.get(ZIP_URL, stream=True, timeout=(30, 180)) as response:
                        response.raise_for_status()
                        with archive_path.open("wb") as output:
                            for chunk in response.iter_content(1024 * 1024):
                                if chunk:
                                    output.write(chunk)
                    break
                except Exception:
                    archive_path.unlink(missing_ok=True)
                    if attempt == 3:
                        raise
                    time.sleep(attempt * 2)
            if not zipfile.is_zipfile(archive_path):
                raise IOError("The downloaded Casual People pack is not a valid ZIP archive")
            found = set()
            with zipfile.ZipFile(archive_path) as archive:
                for info in archive.infolist():
                    if info.is_dir() or not info.filename.lower().endswith(".glb"):
                        continue
                    basename = Path(info.filename).name
                    if basename not in EXPECTED:
                        continue
                    # Extract by basename only; do not trust paths inside the ZIP.
                    target = LIB / basename
                    with archive.open(info) as source, target.open("wb") as output:
                        while True:
                            chunk = source.read(1024 * 1024)
                            if not chunk:
                                break
                            output.write(chunk)
                    if not is_glb(target):
                        target.unlink(missing_ok=True)
                        raise IOError(f"Invalid glTF binary downloaded for {basename}")
                    found.add(basename)
            missing = sorted(EXPECTED - found)
            if missing:
                raise RuntimeError(f"Casual People pack is missing expected GLBs: {missing}")
        finally:
            archive_path.unlink(missing_ok=True)

def main() -> None:
    download_pack()
    registry = (
        json.loads(REGISTRY.read_text(encoding="utf-8"))
        if REGISTRY.exists()
        else {"schema_version": 1, "assets": []}
    )
    retained = [
        entry for entry in registry.get("assets", [])
        if not str(entry.get("id", "")).startswith("fern_human_casual_")
    ]
    records = []
    for filename in sorted(EXPECTED):
        path = LIB / filename
        if not is_glb(path):
            raise IOError(f"Character GLB failed validation: {path}")
        title = filename[:-4].replace("-", " ").title()
        slug = filename[:-4].replace("-", "_")
        records.append({
            "id": "fern_human_casual_" + slug,
            "local_path": path.relative_to(ROOT).as_posix(),
            "source_url": ZIP_URL,
            "source_page": PAGE_URL,
            "creator": "vinish.dev",
            "license": "CC BY 4.0",
            "attribution": f'"{title}" by vinish.dev (https://vinish.dev/free-3d-models/), CC BY 4.0',
            "sha256": sha256(path),
            "file_size_bytes": path.stat().st_size,
            "format": "glTF Binary (GLB)",
            "description": "Externally authored, pre-rigged and animated human character; 17-bone humanoid rig with Idle, Walk and Run clips."
        })
    registry["schema_version"] = max(1, int(registry.get("schema_version", 1)))
    registry["assets"] = retained + records
    registry["powered_by"] = "Poly Haven"
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    temp = REGISTRY.with_suffix(".json.tmp")
    temp.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
    json.loads(temp.read_text(encoding="utf-8"))
    temp.replace(REGISTRY)
    print(f"Verified {len(records)} pre-rigged Casual People GLBs from vinish.dev.")
    for record in records:
        print(f"[character] {record['id']} {record['file_size_bytes']:,} bytes sha256={record['sha256']}")
        print(f"[license] {record['attribution']}")

if __name__ == "__main__":
    main()
