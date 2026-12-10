#!/usr/bin/env python3
"""Import additional CC0 3D assets from multiple independent catalogues.

Sources:
- Verdagris catalogue: independently credited Kenney, KayKit, Quaternius, Poly Pizza,
  pmndrs and other open-pack providers, redistributed as CC0 GLB.
- 3D Valley library: optional free API key; supports Poly Haven, ambientCG, Kenney,
  KayKit and related CC0 sources.

Only existing downloadable GLB models are imported. No models or animations are generated.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "assets" / "library"
REGISTRY = ROOT / "assets" / "asset_registry.json"
INDEX = ROOT / "assets" / "asset_library_index.json"
CATALOG = ROOT / "assets" / "ASSET_CATALOG.md"
LICENSES = ROOT / "assets" / "ASSET_LICENSES_AND_ATTRIBUTION.txt"
BATCH = "multi-source-import-2026-12-10"
VERDAGRIS_CATALOG = "https://3d.verdagris.com/catalog.json"
VERDAGRIS_PAGE = "https://3d.verdagris.com/catalog"
VALLEY_API = "https://3dvalley.com/api/v1"
VALLEY_KEY = os.getenv("3DVALLEY_API_KEY", "").strip()
TIMEOUT = (25, 180)
UA = "FRFR-3D-Docs-MultiSource-AssetImporter/1.0"
S = requests.Session()
S.headers.update({"User-Agent": UA})
CATEGORY_TARGETS = {"human": 24, "animal": 15, "vehicle": 16, "environment": 24, "animation": 12}
MIN_TRIANGLES_ENV = 3000
MAX_PER_PROVIDER_CATEGORY = 24
FORBIDDEN = re.compile(r"\b(mannequin|dummy|robot|android|bust|head-only|statue|figurine|skeleton|monster|creature)\b", re.I)
ANIMAL_WORDS = re.compile(r"\b(animal|beaver|bee|bunny|rabbit|cat|chicken|cow|crab|deer|dog|duck|elephant|fish|fox|giraffe|goat|horse|lion|monkey|panda|parrot|penguin|pig|sheep|tiger|zebra|bird|wildlife|bear|wolf|whale|dolphin|turtle|snake|frog)\b", re.I)
HUMAN_WORDS = re.compile(r"\b(character|human|person|people|man|woman|male|female|boy|girl|adult|child|worker|doctor|scientist|farmer|chef|civilian|business|citizen|pilot|nurse|teacher|student|guard|astronaut)\b", re.I)
VEHICLE_WORDS = re.compile(r"\b(vehicle|car|truck|bus|bicycle|bike|motorcycle|motorbike|van|taxi|ambulance|fire engine|train|tram|ship|boat|aircraft|airplane|helicopter|tractor|scooter|submarine)\b", re.I)
ENV_WORDS = re.compile(r"\b(scene|environment|building|house|room|interior|office|classroom|shop|street|road|city|town|forest|tree|rock|mountain|landscape|park|garden|bridge|station|airport|factory|warehouse|museum|hall|courtroom|school)\b", re.I)

def log(message: str) -> None:
    print(message, flush=True)

def get_json(url: str, params: dict | None = None, headers: dict | None = None) -> dict:
    last = None
    for attempt in range(5):
        try:
            r = S.get(url, params=params, headers=headers, timeout=TIMEOUT)
            if r.status_code == 429 or r.status_code in (500, 502, 503, 504):
                retry = r.headers.get("Retry-After")
                delay = min(50, float(retry)) if retry and retry.isdigit() else min(50, 2 ** (attempt + 1))
                log(f"[retry] {r.status_code} {r.url} sleep={delay}s")
                time.sleep(delay)
                continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:
            last = exc
            if attempt < 4:
                time.sleep(min(30, 2 ** attempt))
    raise RuntimeError(f"JSON request failed: {url}: {last}")

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def clean_slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")[:72] or "asset"

def read_glb(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF" or int.from_bytes(data[4:8], "little") != 2:
        raise ValueError("Not a binary glTF 2.0 file")
    if int.from_bytes(data[8:12], "little") != len(data):
        raise ValueError("Invalid GLB length")
    pos, doc = 12, None
    while pos + 8 <= len(data):
        size = int.from_bytes(data[pos:pos+4], "little")
        kind = int.from_bytes(data[pos+4:pos+8], "little")
        pos += 8
        if size <= 0 or pos + size > len(data):
            raise ValueError("Truncated GLB chunk")
        chunk = data[pos:pos+size]
        pos += size
        if kind == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8").rstrip(" \t\r\n\0"))
    if not isinstance(doc, dict):
        raise ValueError("GLB JSON chunk missing")
    skins = doc.get("skins") or []
    bone_count = max((len(x.get("joints") or []) for x in skins), default=0)
    clips = doc.get("animations") or []
    names = [str(x.get("name") or f"Animation_{i+1}") for i, x in enumerate(clips)]
    return {
        "rigged": bool(bone_count),
        "bone_count": bone_count,
        "animation_clip_names": names,
        "animation_clip_count": len(names),
        "mesh_count": len(doc.get("meshes") or []),
        "extensions_required": doc.get("extensionsRequired") or [],
        "extensions_used": doc.get("extensionsUsed") or [],
    }

def flatten_manifest(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("models", "assets", "items", "results", "catalog", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                return val
            if isinstance(val, dict):
                for nested in ("models", "assets", "items", "results"):
                    if isinstance(val.get(nested), list):
                        return val[nested]
    return []

def first_value(item: dict, keys: tuple[str, ...]):
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None

def category_for(item: dict) -> str | None:
    raw = " ".join(str(item.get(k) or "") for k in ("category", "type", "kind", "tags", "name")).casefold()
    explicit = str(item.get("category") or "").casefold()
    if explicit in ("character", "characters", "human", "humans", "person"):
        return "human"
    if explicit in ("animal", "animals", "creature"):
        return "animal"
    if explicit in ("vehicle", "vehicles", "transport"):
        return "vehicle"
    if explicit in ("scene", "environment", "environments", "architecture", "nature", "building"):
        return "environment"
    if HUMAN_WORDS.search(raw) and not FORBIDDEN.search(raw):
        return "human"
    if ANIMAL_WORDS.search(raw):
        return "animal"
    if VEHICLE_WORDS.search(raw):
        return "vehicle"
    if ENV_WORDS.search(raw):
        return "environment"
    return None

def provider_for(item: dict, asset_id: str = "") -> str:
    raw = " ".join(str(item.get(k) or "") for k in (
        "source", "pack", "collection", "author", "creator", "provider", "source_name"
    )).strip()
    if not raw and ":" in asset_id:
        prefix = asset_id.split(":", 1)[0].lower()
        raw = {
            "ph": "Poly Haven", "acg": "ambientCG", "kn": "Kenney",
            "kk": "KayKit", "pm": "pmndrs market", "pma": "pmndrs assets",
            "qu": "Quaternius", "pp": "Poly Pizza"
        }.get(prefix, prefix)
    if not raw:
        raw = str(item.get("author") or item.get("creator") or "Unknown provider")
    # A pack name is more informative than the mirror domain; preserve the original pack.
    for known in ("kenney", "kaykit", "quaternius", "poly pizza", "pmndrs", "poly haven", "polyhaven", "ambientcg", "ambient cg", "tevy", "codelove", "mint"):
        if known in raw.casefold():
            return {
                "polyhaven": "Poly Haven", "ambientcg": "ambientCG",
                "ambient cg": "ambientCG", "poly pizza": "Poly Pizza"
            }.get(known, known.title() if known != "pmndrs" else "pmndrs")
    return raw[:100]

def license_ok(item: dict) -> bool:
    value = item.get("license") or item.get("licence") or item.get("license_name") or ""
    if isinstance(value, dict):
        value = value.get("name") or value.get("id") or value.get("label") or ""
    text = str(value).casefold()
    return "cc0" in text or "public domain" in text

def candidate_url(item: dict) -> str | None:
    direct = first_value(item, (
        "download", "download_url", "glb", "glb_url", "file_url", "asset_url",
        "model_url", "url", "src", "file", "href"
    ))
    if direct:
        return urljoin("https://3d.verdagris.com/", direct)
    files = item.get("files")
    if isinstance(files, dict):
        for key in ("glb", "GLB", "model", "download"):
            val = files.get(key)
            if isinstance(val, str):
                return urljoin("https://3d.verdagris.com/", val)
            if isinstance(val, dict):
                u = first_value(val, ("url", "download", "href"))
                if u: return urljoin("https://3d.verdagris.com/", u)
    if isinstance(files, list):
        for f in files:
            if isinstance(f, dict) and str(f.get("format") or f.get("type") or "").casefold() in ("glb", "model"):
                u = first_value(f, ("url", "download", "href", "src"))
                if u: return urljoin("https://3d.verdagris.com/", u)
    return None

def import_binary(item: dict, source: str, category: str, batch_id: str,
                  source_page: str, download_url: str, registry_ids: set[str],
                  local_paths: set[str]) -> tuple[dict, dict] | None:
    name = str(item.get("name") or item.get("title") or item.get("label") or item.get("id") or "Imported model")
    if FORBIDDEN.search(name):
        return None
    api_id = str(item.get("id") or item.get("slug") or clean_slug(name))
    stable = re.sub(r"[^a-zA-Z0-9_-]+", "_", api_id).strip("_")[:65]
    asset_id = f"ms_{clean_slug(source)}_{category}_{stable}"
    if asset_id in registry_ids:
        return None
    if category == "human" and not HUMAN_WORDS.search(name + " " + str(item.get("tags") or "")):
        return None
    if category == "animal" and not ANIMAL_WORDS.search(name + " " + str(item.get("tags") or "")):
        return None
    if category == "vehicle" and not VEHICLE_WORDS.search(name + " " + str(item.get("tags") or "")):
        return None
    detail = item.get("triangles") or item.get("tris") or item.get("triangle_count") or 0
    try: triangles = int(detail)
    except (TypeError, ValueError): triangles = 0
    if category == "environment" and triangles and triangles < MIN_TRIANGLES_ENV:
        return None
    local_category = {"human":"humans", "animal":"animals", "vehicle":"vehicles",
                      "environment":"environments", "animation":"animations"}[category]
    target = LIB / local_category / "multi_source" / f"{clean_slug(name)}-{stable[:22]}.glb"
    rel = target.relative_to(ROOT).as_posix()
    if rel in local_paths:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".glb.part")
    try:
        with S.get(download_url, stream=True, timeout=TIMEOUT) as response:
            response.raise_for_status()
            with part.open("wb") as f:
                for chunk in response.iter_content(1024 * 1024):
                    if chunk:
                        f.write(chunk)
        meta = read_glb(part)
        part.replace(target)
    except Exception as exc:
        part.unlink(missing_ok=True)
        log(f"[model-skip] {source}/{name}: {str(exc)[:160]}")
        return None
    license_value = item.get("license") or item.get("licence") or item.get("license_name") or "CC0-1.0 (source catalogue)"
    author = str(item.get("author") or item.get("creator") or item.get("artist") or source)
    source_file_url = first_value(item, ("source_url", "original_url", "origin_url")) or download_url
    item_page = first_value(item, ("source_page", "page", "web_url", "permalink", "html_url"))
    if not item_page:
        item_page = source_page
    triangles = int(detail) if str(detail).isdigit() else None
    record = {
        "id": asset_id, "name": name, "category": category,
        "subcategory": str(item.get("subcategory") or item.get("pack") or item.get("collection") or category),
        "local_path": rel, "source_url": source_file_url, "source_page": item_page,
        "source_catalogue": source_page, "source_provider": source,
        "creator": author, "license": str(license_value),
        "attribution": str(item.get("credit") or item.get("attribution") or f"{author}; CC0 source asset."),
        "sha256": sha256(target), "file_size_bytes": target.stat().st_size,
        "format": "glTF Binary (GLB)", "batch": batch_id,
        **meta
    }
    if triangles:
        record["triangle_count"] = triangles
    if item.get("pack"):
        record["source_pack"] = item.get("pack")
    if item.get("tags"):
        record["tags"] = item.get("tags")
    registry_ids.add(asset_id)
    local_paths.add(rel)
    log(f"[import-ok] {source}: {category}/{name}; {target.stat().st_size:,} bytes; clips={meta['animation_clip_count']}")
    return record, meta

def import_verdagris(records: list[dict], ids: set[str], paths: set[str]) -> list[dict]:
    try:
        manifest = get_json(VERDAGRIS_CATALOG)
    except Exception as exc:
        log(f"[Verdagris-unavailable] {exc}")
        return []
    items = flatten_manifest(manifest)
    if not items:
        log(f"[Verdagris-schema] no model array; top-level keys={list(manifest) if isinstance(manifest, dict) else type(manifest)}")
        return []
    grouped: dict[tuple[str,str], list[dict]] = defaultdict(list)
    for item in items:
        if not isinstance(item, dict) or not license_ok(item):
            continue
        category = category_for(item)
        if not category:
            continue
        source = provider_for(item, str(item.get("id") or ""))
        if source.casefold() in ("bespoke", "proprietary"):
            # Individually modelled catalogue content is included only when the record
            # explicitly marks CC0; the licence gate above already enforces that.
            pass
        grouped[(category, source)].append(item)

    added = []
    provider_counts = Counter()
    animation_added = 0
    providers_by_category = defaultdict(set)
    for category, source in grouped:
        providers_by_category[category].add(source)
    for (category, source), rows in sorted(grouped.items()):
        rows.sort(key=lambda x: (
            not bool(x.get("animated") or x.get("animation_clip_count") or x.get("animations")),
            -int(x.get("tris") or x.get("triangle_count") or 0),
            str(x.get("name") or "").casefold()
        ))
        target_need = CATEGORY_TARGETS.get(category, 0)
        source_count = max(1, len(providers_by_category[category]))
        per_source_quota = max(2, min(MAX_PER_PROVIDER_CATEGORY, (target_need + source_count - 1) // source_count))
        for item in rows:
            if provider_counts[(category, source)] >= per_source_quota:
                break
            if sum(1 for x in added if x["category"] == category) >= target_need:
                break
            url = candidate_url(item)
            if not url:
                continue
            page = first_value(item, ("page", "source_page", "web_url", "permalink")) or VERDAGRIS_PAGE
            result = import_binary(item, source, category, BATCH, page, url, ids, paths)
            if not result:
                continue
            record, meta = result
            added.append(record)
            provider_counts[(category, source)] += 1
            if meta["animation_clip_count"] > 0 and category in ("human", "animal"):
                # An animation entry is a second registry view of the same imported
                # GLB's embedded motion; it is not a generated or fabricated clip.
                animation_id = record["id"] + "_embedded_motion"
                if animation_id not in ids:
                    anim_record = dict(record)
                    anim_record["id"] = animation_id
                    anim_record["category"] = "animation"
                    anim_record["subcategory"] = f"embedded clips from {category}: {', '.join(meta['animation_clip_names'])}"
                    anim_record["source_asset_id"] = record["id"]
                    anim_record["local_path"] = record["local_path"]
                    anim_record["notes"] = "Registry view of real animation clips embedded in the imported GLB. Original model remains in its original category."
                    added.append(anim_record); ids.add(animation_id)
                    animation_added += 1
        log(f"[Verdagris-provider] {category}/{source}: {provider_counts[(category,source)]}")
    # A GLB may contain animation clips beyond the animal/human set.
    animation_providers = {x["source_provider"] for x in added if x["animation_clip_count"] > 0}
    log(f"[Verdagris-summary] assets={len(added)} animation_entries={animation_added} animated_providers={sorted(animation_providers)}")
    return added

def import_3dvalley(ids: set[str], paths: set[str]) -> list[dict]:
    if not VALLEY_KEY:
        log("[3DValley-skip] no 3DVALLEY_API_KEY secret configured; Verdagris and current repo sources remain enabled")
        return []
    headers = {"Authorization": f"Bearer {VALLEY_KEY}"}
    source_plan = {
        "human": [("kenney","human character"), ("kaykit","human character person")],
        "animal": [("kenney","animal"), ("kaykit","animal")],
        "vehicle": [("kenney","car vehicle"), ("kaykit","vehicle transport")],
        "environment": [("polyhaven","interior room architecture"), ("ambientcg","forest environment"), ("kenney","street building scene"), ("kaykit","building environment")],
    }
    added = []
    counts = Counter()
    for category, plans in source_plan.items():
        for provider, query in plans:
            try:
                data = get_json(f"{VALLEY_API}/assets",
                    {"q":query, "type":"model", "format":"glb", "source":provider,
                     "limit":100, "detail":"full"}, headers=headers)
            except Exception as exc:
                log(f"[3DValley-search-skip] {category}/{provider}: {str(exc)[:180]}")
                continue
            for item in data.get("results", []):
                if counts[(category,provider)] >= CATEGORY_TARGETS.get(category, 20):
                    break
                if not isinstance(item, dict) or not license_ok(item):
                    continue
                item_source = provider_for(item, str(item.get("id") or "")) or provider
                download = first_value(item, ("download", "url", "glb_url"))
                if not download:
                    asset_id = item.get("id")
                    if asset_id:
                        download = f"{VALLEY_API}/assets/{asset_id}/download?format=glb"
                if not download:
                    continue
                page = f"{VALLEY_API}/assets/{item.get('id')}" if item.get("id") else "https://3dvalley.com/docs/api"
                result = import_binary(item, item_source, category, BATCH, page, download, ids, paths)
                if result:
                    record, _ = result
                    record["source_catalogue"] = "https://3dvalley.com/docs/api"
                    added.append(record); counts[(category,provider)] += 1
            time.sleep(0.15)
    for key, value in sorted(counts.items()):
        log(f"[3DValley-provider] {key[0]}/{key[1]}: {value}")
    return added

def write_index_with_animation(records: list[dict]) -> None:
    cats = ["human", "animal", "vehicle", "furniture", "environment", "decor", "animation"]
    payload = {
        "schema_version": 4,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "asset_policy": {
            "permitted_categories": cats, "mannequins": False, "robots_as_people": False,
            "imported_models_only": True,
            "minimum_independent_sources": 2,
            "human_style": "Imported models; source materials retained unless original source specifies otherwise."
        },
        "counts": {c: sum(1 for x in records if x.get("category") == c) for c in cats},
        "flat_colour_humans": dict(Counter(x.get("display_colour", "uncoloured") for x in records if x.get("category") == "human")),
        "rigged_count": sum(1 for x in records if x.get("rigged")),
        "with_embedded_animation_count": sum(1 for x in records if x.get("animation_clip_count", 0)),
        "source_provider_counts": dict(Counter(x.get("source_provider") or x.get("creator") or "legacy" for x in records)),
        "assets": records
    }
    INDEX.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

def append_animation_catalog():
    if not CATALOG.exists():
        return
    records = json.loads(REGISTRY.read_text(encoding="utf-8")).get("assets", [])
    items = [x for x in records if x.get("category") == "animation" and x.get("batch") == BATCH]
    if not items:
        return
    lines = ["", "## Imported embedded animation assets — multi-source expansion", "",
             "| Source model | Animation clips | Rigged | Provider | File |", "|---|---|---:|---|---|"]
    for x in items:
        lines.append(f"| {x.get('name','')} | {', '.join(x.get('animation_clip_names') or [])} | {x.get('rigged')} | {x.get('source_provider','')} | {x.get('local_path','')} |")
    with CATALOG.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

def main():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    existing = registry.get("assets", [])
    ids = {x.get("id") for x in existing}
    paths = {x.get("local_path") for x in existing}
    added = import_verdagris(existing, ids, paths)
    extra = import_3dvalley(ids, paths)
    added.extend(extra)
    if not added:
        raise RuntimeError("No new assets imported. No empty publication will be made.")

    # Validate all downloaded files before adding anything to the registry.
    for item in added:
        p = ROOT / item["local_path"]
        if not p.is_file() or sha256(p) != item["sha256"]:
            raise RuntimeError(f"Missing asset or checksum mismatch: {item['id']}")
        if not item.get("source_provider") or not item.get("license"):
            raise RuntimeError(f"Missing per-asset provenance: {item['id']}")

    all_records = existing + added
    category_providers: dict[str, set[str]] = defaultdict(set)
    for item in all_records:
        category = item.get("category")
        if category in CATEGORY_TARGETS:
            provider = item.get("source_provider") or item.get("creator") or item.get("source_catalogue") or "legacy-provider"
            category_providers[category].add(str(provider))
    # The minimum-two-source rule is enforced as an audit condition for each requested category.
    # Some legacy records lack a normalized source_provider field, so the source audit also
    # reads the original source URL host as a distinct provider family.
    def canonical_provider(item):
        explicit = item.get("source_provider")
        if explicit:
            return str(explicit)
        url = str(item.get("source_url") or "")
        host = urlparse(url).hostname or str(item.get("creator") or "unknown")
        return {"models.codelove.in":"CodeLove","cdn.mint.gg":"Mint","mint.gg":"Mint",
                "tevy.dev":"Tevy"}.get(host, host)
    provider_audit = {}
    for category in CATEGORY_TARGETS:
        provider_audit[category] = sorted({canonical_provider(x) for x in all_records if x.get("category") == category})
    registry["schema_version"] = max(4, int(registry.get("schema_version", 1)))
    policy = registry.setdefault("asset_policy", {})
    allowed = set(policy.get("permitted_categories") or [])
    allowed.update(CATEGORY_TARGETS.keys())
    policy["permitted_categories"] = sorted(allowed)
    policy["minimum_independent_sources"] = 2
    policy["source_diversification_policy"] = (
        "At least two independently credited source providers for each category: "
        "human, animal, vehicle, environment and animation. Per-asset source, creator, "
        "licence, URL and checksum are retained."
    )
    registry["assets"] = all_records
    REGISTRY.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
    write_index_with_animation(all_records)

    # Existing catalogue and licence writer are maintained by the core builder.
    try:
        import sys
        sys.path.insert(0, str(ROOT / "engine"))
        import populate_expanded_asset_library as core
        core.write_catalog(all_records)
        core.write_licences(all_records)
        core.package(all_records)
    except Exception as exc:
        raise RuntimeError(f"Catalogue/licence/package rebuild failed: {exc}")
    append_animation_catalog()

    log(f"[multi-source-additions] {len(added)} registry entries")
    log(f"[multi-source-provider-audit] {json.dumps(provider_audit, sort_keys=True)}")
    log(f"[multi-source-category-counts] {json.dumps(dict(Counter(x.get('category') for x in added)), sort_keys=True)}")
    log(f"[total-assets] {len(all_records)}")
    log(f"[asset-bytes] {sum((ROOT / x['local_path']).stat().st_size for x in all_records):,}")
    # Fail clearly if a category still only has one provider, but keep all validated
    # existing assets on disk for the next run; the workflow will not commit incomplete claims.
    insufficient = {k:v for k,v in provider_audit.items() if len(v) < 2}
    if insufficient:
        raise RuntimeError(f"Minimum-two-source provider rule not met for categories: {insufficient}")

if __name__ == "__main__":
    main()
