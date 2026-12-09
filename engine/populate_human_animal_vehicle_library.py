#!/usr/bin/env python3
"""Build an asset library restricted to human characters, animals, and vehicles."""
from __future__ import annotations

import hashlib
import json
import re
import time
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "assets" / "library"
REGISTRY_PATH = ROOT / "assets" / "asset_registry.json"
INDEX_PATH = ROOT / "assets" / "asset_library_index.json"
OUTPUT_DIR = ROOT / "output" / "asset_library"
BUNDLE_PATH = OUTPUT_DIR / "3D-Docs-Humans-Animals-Vehicles.zip"

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "FRFR-3D-Docs-AssetLibrary/2.0 (licensed GLB research and Blender import)"
})
TIMEOUT = (20, 90)
MIN_BYTES = 12


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.images: list[str] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attrs_dict = dict(attrs)
        if tag.lower() == "a" and attrs_dict.get("href"):
            self._href = attrs_dict["href"]
            self._text = []
        if tag.lower() == "model-viewer" and attrs_dict.get("src"):
            self.images.append(attrs_dict["src"])
        if tag.lower() == "script" and attrs_dict.get("src"):
            self.images.append(attrs_dict["src"])

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, " ".join(" ".join(self._text).split())))
            self._href = None
            self._text = []


def fetch_text(url: str) -> str:
    response = SESSION.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    if "text/html" not in response.headers.get("content-type", "").lower():
        raise ValueError(f"Expected HTML at {url}")
    return response.text


def parse_page(html: str) -> PageParser:
    parser = PageParser()
    parser.feed(html)
    return parser


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_glb(path: Path) -> tuple[dict, int]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{path.name}: invalid GLB header")
    version = int.from_bytes(data[4:8], "little")
    declared = int.from_bytes(data[8:12], "little")
    if version != 2 or declared != len(data):
        raise ValueError(f"{path.name}: invalid GLB v2 version or file length")
    cursor = 12
    document = None
    while cursor < len(data):
        if cursor + 8 > len(data):
            raise ValueError(f"{path.name}: truncated chunk header")
        length = int.from_bytes(data[cursor:cursor + 4], "little")
        kind = int.from_bytes(data[cursor + 4:cursor + 8], "little")
        cursor += 8
        if length <= 0 or cursor + length > len(data):
            raise ValueError(f"{path.name}: invalid GLB chunk length")
        chunk = data[cursor:cursor + length]
        cursor += length
        if kind == 0x4E4F534A:
            document = json.loads(chunk.decode("utf-8").rstrip())
    if cursor != len(data) or not isinstance(document, dict):
        raise ValueError(f"{path.name}: missing GLB JSON chunk")
    skins = document.get("skins") or []
    animations = document.get("animations") or []
    joints = max((len(skin.get("joints") or []) for skin in skins), default=0)
    clips = [
        str(animation.get("name") or f"Animation_{i + 1}")
        for i, animation in enumerate(animations)
    ]
    metadata = {
        "rigged": bool(skins and joints > 0),
        "bone_count": joints,
        "animation_clip_names": clips,
        "animation_clip_count": len(clips),
        "mesh_count": len(document.get("meshes") or []),
        "extensions_required": document.get("extensionsRequired") or [],
        "extensions_used": document.get("extensionsUsed") or [],
        "generator": (document.get("asset") or {}).get("generator", ""),
    }
    return metadata, len(data)


def download_file(url: str, target: Path) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"Refusing non-HTTPS model URL: {url}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size > MIN_BYTES:
        try:
            read_glb(target)
            return
        except Exception:
            target.unlink(missing_ok=True)

    partial = target.with_suffix(target.suffix + ".part")
    error = None
    for attempt in range(1, 4):
        try:
            with SESSION.get(url, stream=True, timeout=TIMEOUT) as response:
                response.raise_for_status()
                with partial.open("wb") as out:
                    for chunk in response.iter_content(1024 * 1024):
                        if chunk:
                            out.write(chunk)
            if partial.stat().st_size <= MIN_BYTES:
                raise IOError("Empty or implausibly small model download")
            read_glb(partial)
            partial.replace(target)
            error = None
            break
        except Exception as exc:
            error = exc
            partial.unlink(missing_ok=True)
            if attempt < 3:
                time.sleep(attempt * 2)
    if error:
        raise RuntimeError(f"Download failed for {url}: {error}") from error


def code_collection_models(slug: str) -> list[tuple[str, str]]:
    collection_url = f"https://models.codelove.in/models/collection/{slug}/"
    html = fetch_text(collection_url)
    parser = parse_page(html)
    found: dict[str, str] = {}
    for href, label in parser.links:
        absolute = urljoin(collection_url, href)
        parsed = urlparse(absolute)
        if parsed.netloc != "models.codelove.in":
            continue
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) != 2 or parts[0] != "models":
            continue
        model_slug = parts[1]
        if model_slug in {"models", "collection"} or "mannequin" in model_slug.lower():
            continue
        found[model_slug] = absolute
    return sorted(found.items())


def parsed_model_host(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.netloc == "models.codelove.in"


def code_model_download(model_page: str) -> tuple[str, str]:
    html = fetch_text(model_page)
    parser = parse_page(html)
    for href, label in parser.links:
        absolute = urljoin(model_page, href)
        path = urlparse(absolute).path.lower()
        if path.endswith(".glb") and parsed_model_host(absolute):
            return absolute, html
    raise ValueError(f"No direct GLB download link found on {model_page}")


def model_record(
    *,
    asset_id: str,
    label: str,
    source_page: str,
    source_url: str,
    target: Path,
    category: str,
    license_name: str,
    creator: str,
    age_group: str = "",
    gender: str = "",
    rig_expected: bool = False,
) -> dict:
    download_file(source_url, target)
    metadata, size = read_glb(target)
    if rig_expected and not metadata["rigged"]:
        raise ValueError(f"{asset_id}: source advertises a rig, but GLB has no skin/armature")
    if "mannequin" in asset_id.casefold() or "mannequin" in label.casefold():
        raise ValueError("Mannequin asset rejected by project policy")
    if category not in {"human", "animal", "vehicle"}:
        raise ValueError(f"Rejected non-permitted asset category: {category}")

    attribution = (
        "CC0 1.0 Universal; attribution is not required."
        if "CC0" in license_name
        else "MIT-licensed model. Retain the embedded/source MIT copyright and permission notice."
    )
    record = {
        "id": asset_id,
        "name": label,
        "category": category,
        "local_path": target.relative_to(ROOT).as_posix(),
        "source_url": source_url,
        "source_page": source_page,
        "creator": creator,
        "license": license_name,
        "attribution": attribution,
        "sha256": sha256(target),
        "file_size_bytes": size,
        "format": "glTF Binary (GLB)",
        **metadata,
    }
    if age_group:
        record["age_group"] = age_group
    if gender:
        record["gender"] = gender
    if category == "human" and not metadata["rigged"]:
        record["notes"] = "Static full human model; no rig, skin weights, or animation clips in the source GLB."
    return record


def code_records(collection_slug: str, category: str, license_name: str,
                 folder: str, creator: str, allow_slugs: set[str] | None = None,
                 block_terms: tuple[str, ...] = ()) -> list[dict]:
    output: list[dict] = []
    try:
        models = code_collection_models(collection_slug)
    except Exception as exc:
        print(f"[collection-skip] {collection_slug}: {str(exc)[:300]}")
        return output
    for slug, page in models:
        lower = slug.casefold()
        if any(term in lower for term in block_terms):
            continue
        if category == "vehicle":
            # Restrict vehicle packs to complete vehicle models. Skip track,
            # road, pit, barrier, flag, buoy, wheel, tyre and loose-part meshes.
            if any(term in lower for term in (
                "debris", "wheel", "tire", "tyre", "cone", "bolt", "bumper",
                "drivetrain", "axle", "plate", "spoiler", "window", "barrier",
                "billboard", "fence", "flag", "grand_stand", "grass", "light_",
                "overhead", "pits_", "radar", "rail", "road_", "track",
                "spline", "buoy", "cargo_container", "cargo_pile", "gate", "ramp"
            )):
                continue
            if collection_slug == "racing-kit" and "race_car" not in lower:
                continue
            if collection_slug == "train-kit" and not any(term in lower for term in (
                "train_carriage", "train_diesel", "train_electric", "train_locomotive", "train_tram"
            )):
                continue
            if collection_slug == "watercraft-kit" and not any(term in lower for term in (
                "boat_", "ship_"
            )):
                continue
            if collection_slug == "car-kit" and not any(term in lower for term in (
                "ambulance", "delivery", "firetruck", "garbage_truck", "hatchback",
                "kart_", "race", "sedan", "suv", "taxi", "tractor", "truck", "van", "police"
            )):
                continue
        canonical_slug = slug.removeprefix("q-animated-characters-")
        if allow_slugs is not None and canonical_slug not in allow_slugs:
            continue
        # Models must remain inside the requested human/animal/vehicle scope.
        if any(term in lower for term in ("mannequin", "robot", "mech", "skeleton-warrior")):
            continue
        try:
            direct_url, page_html = code_model_download(page)
            parser = parse_page(page_html)
            title = slug.replace("-", " ").title()
            # Prefer a visible heading if present; the slug remains a stable ID.
            heading_match = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, flags=re.I | re.S)
            if heading_match:
                title = re.sub(r"<[^>]+>", " ", heading_match.group(1))
                title = " ".join(title.split())
            age = ""
            if "child" in lower or "children" in collection_slug:
                age = "child"
            elif any(word in lower for word in ("old", "elder")):
                age = "old"
            elif any(word in lower for word in ("young", "adult")):
                age = "young" if "young" in lower else "adult"
            gender = ("female" if ("female" in lower or "girl" in lower) else
                      ("male" if ("male" in lower or "boy" in lower) else ""))
            asset_id = f"{folder}_{slug.replace('-', '_')}"
            target = LIBRARY / folder / f"{slug}.glb"
            output.append(model_record(
                asset_id=asset_id,
                label=title,
                source_page=page,
                source_url=direct_url,
                target=target,
                category=category,
                license_name=license_name,
                creator=creator,
                age_group=age,
                gender=gender,
                rig_expected=(category == "human" or collection_slug == "rigged-animals"),
            ))
            print(f"[asset-ok] {asset_id}: {target.stat().st_size:,} bytes; "
                  f"rigged={output[-1]['rigged']}; clips={output[-1]['animation_clip_count']}")
        except Exception as exc:
            print(f"[asset-skip] {collection_slug}/{slug}: {str(exc)[:300]}")
        time.sleep(0.03)
    return output


def mint_static_records(model_slugs: list[str]) -> list[dict]:
    output: list[dict] = []
    for slug in model_slugs:
        page = f"https://mint.gg/free-3d-models/{slug}"
        try:
            html = fetch_text(page)
            # Mint publishes the original GLB in the model-viewer src attribute.
            match = re.search(
                r"""<model-viewer[^>]+src=["'](https://cdn\.mint\.gg/owned-artifacts/[^"']+)""",
                html,
                flags=re.I,
            )
            if not match:
                match = re.search(
                    r"https://cdn\.mint\.gg/owned-artifacts/[a-f0-9]+",
                    html,
                    flags=re.I,
                )
            if not match:
                raise ValueError("Mint page did not expose its original GLB URL")
            direct_url = match.group(1) if match.lastindex else match.group(0)
            title = slug.replace("-", " ").title()
            target = LIBRARY / "humans" / "mint" / f"{slug}.glb"
            gender = (
                "male" if any(x in slug for x in ("boy", "male"))
                else ("female" if any(x in slug for x in ("girl", "female")) else "")
            )
            age_group = (
                "infant" if any(x in slug for x in ("baby", "newborn"))
                else ("child" if any(x in slug for x in ("toddler", "boy", "girl", "school")) else "")
            )
            output.append(model_record(
                asset_id=f"mint_{slug.replace('-', '_')}",
                label=title,
                source_page=page,
                source_url=direct_url,
                target=target,
                category="human",
                license_name="CC0 1.0 Universal",
                creator="Mint Modeler",
                age_group=age_group,
                gender=gender,
                rig_expected=False,
            ))
            print(f"[asset-ok] mint_{slug}: {target.stat().st_size:,} bytes; static human model")
        except Exception as exc:
            print(f"[asset-skip] Mint {slug}: {str(exc)[:300]}")
        time.sleep(0.08)
    return output

def merge_registry(records: list[dict]) -> None:
    # The registry is deliberately rebuilt from this run. No old furniture,
    # scenery, props, or mannequin records are carried forward.
    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate asset IDs were generated")
    forbidden = [record for record in records
                 if record.get("category") not in {"human", "animal", "vehicle"}
                 or "mannequin" in record.get("id", "").casefold()
                 or "mannequin" in record.get("name", "").casefold()]
    if forbidden:
        raise ValueError(f"Non-permitted assets found in library: {forbidden[:3]}")
    payload = {
        "schema_version": 2,
        "asset_policy": {
            "permitted_categories": ["human", "animal", "vehicle"],
            "mannequins": False,
            "environment_and_prop_models": False,
        },
        "assets": records,
    }
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = REGISTRY_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    json.loads(temp.read_text(encoding="utf-8"))
    temp.replace(REGISTRY_PATH)


def write_index(records: list[dict], failures: list[str]) -> None:
    counts = {
        category: sum(1 for record in records if record["category"] == category)
        for category in ("human", "animal", "vehicle")
    }
    humans = [item for item in records if item["category"] == "human"]
    human_breakdown = {
        "male": sum(1 for item in humans if item.get("gender") == "male"),
        "female": sum(1 for item in humans if item.get("gender") == "female"),
        "adult_or_young": sum(1 for item in humans if item.get("age_group") in {"adult", "young"}),
        "old": sum(1 for item in humans if item.get("age_group") == "old"),
        "child": sum(1 for item in humans if item.get("age_group") == "child"),
        "infant": sum(1 for item in humans if item.get("age_group") == "infant"),
    }
    index = {
        "schema_version": 1,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "asset_policy": "Humans, animals and vehicles only; no mannequins, environments or props.",
        "counts": counts,
        "human_breakdown": human_breakdown,
        "rigged_count": sum(1 for item in records if item.get("rigged")),
        "with_embedded_animation_count": sum(1 for item in records if item.get("animation_clip_count", 0)),
        "static_human_count": sum(1 for item in humans if not item.get("rigged")),
        "failed_downloads": failures,
        "assets": records,
    }
    INDEX_PATH.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")


def package_library(records: list[dict]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    files: set[Path] = {REGISTRY_PATH, INDEX_PATH}
    for record in records:
        path = (ROOT / record["local_path"]).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Registered file missing: {record['id']}")
        files.add(path)
    readme = OUTPUT_DIR / "ASSET_LICENSES_AND_ATTRIBUTION.txt"
    lines = [
        "3D-Docs Humans, Animals and Vehicles Asset Library",
        "Only human characters, animals and vehicles are included.",
        "No mannequin, scenery, furniture, or prop assets are included.",
        "MIT models: retain the MIT notice embedded in each model/source pack.",
        "CC0 models: public domain dedication; no attribution is required.",
        "",
        "Asset provenance:",
    ]
    for item in records:
        lines.extend([
            "",
            f"- {item['id']} ({item['category']})",
            f"  Name: {item['name']}",
            f"  Source page: {item['source_page']}",
            f"  Source file: {item['source_url']}",
            f"  Creator: {item['creator']}",
            f"  Licence: {item['license']}",
            f"  Attribution: {item['attribution']}",
            f"  Rigged: {item.get('rigged', False)}; embedded clips: {item.get('animation_clip_count', 0)}",
            f"  SHA-256: {item['sha256']}",
        ])
    readme.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.add(readme)
    with zipfile.ZipFile(BUNDLE_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT).as_posix())
    if not BUNDLE_PATH.is_file() or BUNDLE_PATH.stat().st_size <= 100_000:
        raise RuntimeError("The final human/animal/vehicle library bundle is missing or too small")
    print(f"[bundle] {BUNDLE_PATH.stat().st_size:,} bytes")


def main() -> None:
    records: list[dict] = []
    failures: list[str] = []

    # 40 fully rigged adult humans; 4 fully rigged children; both sexes represented.
    records.extend(code_records(
        "rigged-adults", "human", "MIT License", "humans/codelove_adults",
        "CodeLove collection; retain creator and MIT notices embedded in each GLB",
    ))
    records.extend(code_records(
        "rigged-children", "human", "MIT License", "humans/codelove_children",
        "CodeLove collection; retain creator and MIT notices embedded in each GLB",
    ))

    # More human roles, but deliberately omit armed/weapon-focused roles.
    records.extend(code_records(
        "rigged-professions", "human", "MIT License", "humans/codelove_professions",
        "CodeLove collection; retain creator and MIT notices embedded in each GLB",
        block_terms=("soldier", "military", "police", "weapon", "gun", "security", "exosuit"),
    ))

    age_and_everyday = {
        "casual-bald", "casual-female", "casual-male",
        "casual2-female", "casual2-male", "casual3-female", "casual3-male",
        "chef-female", "chef-male", "cowboy-female", "cowboy-male",
        "doctor-female-old", "doctor-female-young",
        "doctor-male-old", "doctor-male-young",
        "old-classy-female", "old-classy-male",
        "kimono-female", "kimono-male", "suit-female", "suit-male",
        "worker-female", "worker-male",
    }
    records.extend(code_records(
        "q-animated-characters", "human", "CC0 1.0 Universal",
        "humans/codelove_animated",
        "CodeLove Animated Characters collection (CC0)",
        allow_slugs=age_and_everyday,
    ))

    # Static, fully modelled infants and children. These are not advertised as rigs.
    records.extend(mint_static_records([
        "baby-in-onesie",
        "realistic-newborn-baby",
        "baby-crawling",
        "baby-sitting-up",
        "realistic-baby",
        "toddler-boy",
        "toddler-character",
        "realistic-boy",
        "realistic-girl",
        "realistic-little-girl",
        "schoolboy-in-uniform",
        "schoolgirl-in-uniform",
        "young-boy-character",
        "young-girl-character",
    ]))

    # Animals only. Rigged collection is first; supplemental groups broaden species.
    records.extend(code_records(
        "rigged-animals", "animal", "MIT License", "animals/codelove_rigged",
        "CodeLove collection; retain creator and MIT notices embedded in each GLB",
    ))
    for slug, lic in [
        ("animated-animals", "CC0 1.0 Universal"),
        ("animated-fish", "CC0 1.0 Universal"),
        ("q-farm-animals", "CC0 1.0 Universal"),
        ("q-low-poly-animals", "CC0 1.0 Universal"),
    ]:
        records.extend(code_records(
            slug, "animal", lic, f"animals/{slug}",
            "CodeLove collection (CC0)",
        ))

    # Real transport only. These are model assets; do not claim embedded
    # vehicle animation unless a GLB actually contains animation clips.
    for slug in [
        "car-kit", "low-poly-cars", "public-transport",
        "racing-kit", "ships", "train-kit", "watercraft-kit",
    ]:
        records.extend(code_records(
            slug, "vehicle", "CC0 1.0 Universal", f"vehicles/{slug}",
            "CodeLove collection (CC0)",
        ))

    # Deduplicate by source file ID (the same model can be linked by several lists).
    unique: dict[str, dict] = {}
    for item in records:
        unique[item["id"]] = item
    records = list(unique.values())

    humans = [item for item in records if item["category"] == "human"]
    rigged_humans = [item for item in humans if item.get("rigged")]
    female = sum(1 for item in humans if item.get("gender") == "female")
    male = sum(1 for item in humans if item.get("gender") == "male")
    if len(humans) < 30 or len(rigged_humans) < 30 or female < 10 or male < 10:
        raise RuntimeError(
            f"Human target not met: {len(humans)} humans, {len(rigged_humans)} rigged, "
            f"{female} female, {male} male. Refusing to publish an incomplete library."
        )

    merge_registry(records)
    write_index(records, failures)
    package_library(records)

    category_counts = {
        key: sum(1 for item in records if item["category"] == key)
        for key in ("human", "animal", "vehicle")
    }
    print(
        f"[library-complete] {len(records)} total assets; "
        f"{category_counts['human']} human, {category_counts['animal']} animal, "
        f"{category_counts['vehicle']} vehicle; "
        f"{len(rigged_humans)} rigged humans; {female} female; {male} male"
    )


if __name__ == "__main__":
    main()
