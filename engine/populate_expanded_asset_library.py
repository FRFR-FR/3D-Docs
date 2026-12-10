#!/usr/bin/env python3
"""Expand 3D-Docs with licensed flat-colour people and imported set assets."""
from __future__ import annotations
import hashlib, json, re, time, zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse
import requests

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "assets" / "library"
REG = ROOT / "assets" / "asset_registry.json"
INDEX = ROOT / "assets" / "asset_library_index.json"
CATALOG = ROOT / "assets" / "ASSET_CATALOG.md"
LICENSES = ROOT / "assets" / "ASSET_LICENSES_AND_ATTRIBUTION.txt"
OUT = ROOT / "output" / "asset_library"
ZIP = OUT / "3D-Docs-Full-Documentary-Asset-Pack.zip"
RAW = "https://raw.githubusercontent.com/mintdotgg/free-3d-models/main/categories/"
REPO = "https://github.com/mintdotgg/free-3d-models"
BATCH = "extra-additions-2026-12-10"
CC0 = "CC0 1.0 Universal"
ATTR = "CC0 1.0 Universal. The source catalogue states attribution is not required; retain this source and licence record."
S = requests.Session()
S.headers.update({"User-Agent": "FRFR-3D-Docs-Expanded-Asset-Library/1.0"})
TIMEOUT = (20, 120)
TAKEN: set[str] = set()
COLOURS = [
    ("white", [0.97, 0.97, 0.97, 1.0]),
    ("blue", [0.015, 0.22, 0.95, 1.0]),
    ("yellow", [1.0, 0.78, 0.015, 1.0]),
    ("red", [0.88, 0.025, 0.035, 1.0]),
    ("blue", [0.015, 0.22, 0.95, 1.0]),
    ("orange", [1.0, 0.29, 0.01, 1.0]),
]

def catalogue(category: str) -> list[dict]:
    r = S.get(RAW + category + ".md", timeout=TIMEOUT)
    r.raise_for_status()
    pattern = re.compile(
        r"\[([^\]]+)\]\((https://mint\.gg/free-3d-models/[^)]+)\).*?"
        r"\[GLB\]\((https://cdn\.mint\.gg/owned-artifacts/[^)]+)\)"
    )
    out, seen = [], set()
    for line in r.text.splitlines():
        m = pattern.search(line)
        if not m:
            continue
        name, page, url = m.groups()
        slug = urlparse(page).path.rstrip("/").split("/")[-1]
        if slug and slug not in seen:
            seen.add(slug)
            out.append({"name": name.strip(), "source_page": page, "source_url": url,
                        "slug": slug, "source_category": category})
    print(f"[catalogue] {category}: {len(out)}")
    return out

def read_glb(path: Path) -> tuple[dict, list[tuple[int, bytes]]]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{path.name}: invalid GLB header")
    if int.from_bytes(data[4:8], "little") != 2 or int.from_bytes(data[8:12], "little") != len(data):
        raise ValueError(f"{path.name}: invalid GLB v2 length")
    pos, doc, chunks = 12, None, []
    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError(f"{path.name}: truncated chunk")
        size = int.from_bytes(data[pos:pos+4], "little")
        kind = int.from_bytes(data[pos+4:pos+8], "little")
        pos += 8
        if size <= 0 or pos + size > len(data):
            raise ValueError(f"{path.name}: invalid chunk size")
        chunk = data[pos:pos+size]
        pos += size
        chunks.append((kind, chunk))
        if kind == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8").rstrip(" \t\r\n\0"))
    if pos != len(data) or not isinstance(doc, dict):
        raise ValueError(f"{path.name}: missing GLB JSON")
    return doc, chunks

def write_glb(path: Path, doc: dict, chunks: list[tuple[int, bytes]]) -> None:
    j = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    j += b" " * ((4 - len(j) % 4) % 4)
    out = bytearray(b"glTF" + (2).to_bytes(4, "little") + b"\0\0\0\0")
    for kind, chunk in chunks:
        if kind == 0x4E4F534A:
            chunk = j
        out += len(chunk).to_bytes(4, "little") + kind.to_bytes(4, "little") + chunk
    out[8:12] = len(out).to_bytes(4, "little")
    path.write_bytes(out)

def flat_material(path: Path, colour: str, rgba: list[float]) -> None:
    doc, chunks = read_glb(path)
    doc["materials"] = [{
        "name": f"FRFR flat {colour}",
        "doubleSided": True,
        "pbrMetallicRoughness": {
            "baseColorFactor": rgba, "metallicFactor": 0.0, "roughnessFactor": 0.96
        }
    }]
    for mesh in doc.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            primitive["material"] = 0
            ext = primitive.get("extensions")
            if isinstance(ext, dict):
                ext.pop("KHR_materials_variants", None)
                if not ext:
                    primitive.pop("extensions", None)
    for key in ("textures", "images", "samplers"):
        doc.pop(key, None)
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in doc:
            doc[key] = [x for x in doc[key] if x not in {
                "KHR_materials_variants", "KHR_texture_transform",
                "KHR_materials_pbrSpecularGlossiness", "KHR_materials_unlit"
            }]
            if not doc[key]:
                doc.pop(key, None)
    write_glb(path, doc, chunks)

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def download(url: str, target: Path) -> None:
    if not (
        url.startswith("https://cdn.mint.gg/owned-artifacts/")
        or url.startswith("https://mint.gg/examples/library-imports/")
    ):
        raise ValueError(f"Unapproved model URL: {url}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        try:
            read_glb(target)
            return
        except Exception:
            target.unlink(missing_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    try:
        with S.get(url, stream=True, timeout=TIMEOUT) as r:
            r.raise_for_status()
            with part.open("wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    if chunk:
                        f.write(chunk)
        read_glb(part)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)

def model_details(path: Path) -> dict:
    doc, _ = read_glb(path)
    skins = doc.get("skins") or []
    bones = max((len(x.get("joints") or []) for x in skins), default=0)
    animations = doc.get("animations") or []
    return {
        "rigged": bool(skins and bones > 0),
        "bone_count": bones,
        "animation_clip_names": [str(x.get("name") or f"Animation_{i+1}") for i, x in enumerate(animations)],
        "animation_clip_count": len(animations),
        "mesh_count": len(doc.get("meshes") or []),
        "generator": (doc.get("asset") or {}).get("generator", "")
    }

def add_model(row: dict, category: str, subcategory: str, folder: str,
              colour: tuple[str, list[float]] | None = None, note: str = "",
              batch: str = BATCH) -> dict:
    slug = row["slug"]
    asset_id = f"mint_{category}_{slug.replace('-', '_')}"
    if slug in TAKEN:
        raise ValueError(f"Duplicate model already assigned: {slug}")
    target = LIB / folder / f"{slug}.glb"
    download(row["source_url"], target)
    if colour:
        flat_material(target, colour[0], colour[1])
    item = {
        "id": asset_id, "name": row["name"], "category": category, "subcategory": subcategory,
        "local_path": target.relative_to(ROOT).as_posix(),
        "source_url": row["source_url"], "source_page": row["source_page"],
        "creator": "Mint public 3D model catalogue; original uploader is not identified in the category index",
        "license": CC0, "attribution": ATTR, "sha256": digest(target),
        "file_size_bytes": target.stat().st_size, "format": "glTF Binary (GLB)",
        "source_repository": REPO, "source_catalogue_category": row["source_category"],
        "batch": batch, **model_details(target)
    }
    if colour:
        item["display_colour"] = colour[0]
        item["material_override"] = "All model materials replaced by one matte solid colour; original textures removed."
    if note:
        item["notes"] = note
    TAKEN.add(slug)
    print(f"[asset-ok] {asset_id}; {item['file_size_bytes']:,} bytes")
    return item


def mint_curated(slug: str, label: str, category: str, subcategory: str,
                 folder: str, collection: str, note: str = "") -> dict:
    """Download one selected CC0 model from an official Mint collection page."""
    page = f"https://mint.gg/free-3d-models/{slug}"
    response = S.get(page, timeout=TIMEOUT)
    response.raise_for_status()
    if "text/html" not in response.headers.get("content-type", "").lower():
        raise ValueError(f"Expected a Mint model page for {slug}")
    # Mint's current model pages embed the published GLB from
    # /examples/library-imports/<slug>.glb rather than the older CDN route.
    # Accept only the two known static model hosts and the GLB path.
    patterns = [
        r"""<model-viewer[^>]+src=["'](https://mint\.gg/examples/library-imports/[^"']+\.glb(?:\?[^"']*)?)""",
        r"""<model-viewer[^>]+src=["'](https://cdn\.mint\.gg/owned-artifacts/[^"']+)""",
        r"""href=["'](https://cdn\.mint\.gg/owned-artifacts/[^"']+)""",
        r"https://mint\.gg/examples/library-imports/[A-Za-z0-9_./-]+\.glb",
        r"https://cdn\.mint\.gg/owned-artifacts/[a-f0-9]+",
    ]
    match = None
    for pattern in patterns:
        match = re.search(pattern, response.text, flags=re.I)
        if match:
            break
    if not match:
        raise ValueError(f"Mint page did not expose a direct GLB for {slug}")
    direct_url = match.group(1) if match.lastindex else match.group(0)
    row = {
        "slug": slug, "name": label, "source_page": page, "source_url": direct_url,
        "source_category": f"Mint CC0 collection: {collection}"
    }
    return add_model(row, category, subcategory, folder, note=note)


def distinct(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for row in rows:
        if row["slug"] not in seen:
            seen.add(row["slug"])
            out.append(row)
    return out

def people(rows: list[dict]) -> list[dict]:
    include = re.compile(
        r"\b(man|woman|male|female|boy|girl|person|people|human|child|kid|teen|grandma|"
        r"grandpa|grandmother|grandfather|mother|father|doctor|chef|farmer|worker|teacher|"
        r"student|pilot|nurse|waiter|waitress|mechanic|scientist|athlete|player|detective|"
        r"shopkeeper|architect|cashier|accountant|artist|singer|musician|lawyer|vendor|"
        r"businessman|businesswoman|character)\b", re.I)
    exclude = re.compile(
        r"\b(robot|android|alien|monster|creature|skeleton|mannequin|dummy|bust|head|eyeball|base[- ]mesh|body[- ]mesh|figurine|"
        r"statue|soldier|military|police|guard|security|assassin|ninja|warrior|samurai|knight|"
        r"barbarian|pirate|thief|sword|weapon|armed|tactical|armor|armored|demon|vampire|witch|"
        r"wizard|elf|fantasy|dragon|zombie|fox|wolf|catboy|catgirl|anthro|ghost|angel|mecha|"
        r"superhero|villain|reaper)\b", re.I)
    candidates = [x for x in distinct(rows) if include.search(x["name"]) and not exclude.search(x["name"])]
    candidates.sort(key=lambda x: (
        bool(re.search(r"\b(anime|fantasy|cyberpunk)\b", x["name"], re.I)),
        not bool(re.search(r"\b(man|woman|male|female|boy|girl|person|human|child)\b", x["name"], re.I)),
        x["name"].casefold()
    ))
    return candidates

def furniture_rows(rows: list[dict]) -> list[dict]:
    ok = [x for x in distinct(rows) if re.search(
        r"\b(bench|chair|table|desk|bed|sofa|couch|cabinet|shelf|bookcase|wardrobe|dresser|"
        r"stool|ottoman|shelving|crib|counter)\b", x["name"], re.I)
        and not re.search(r"\b(interior|room|setup)\b", x["name"], re.I)]
    out = []
    for pattern, count in [
        (r"\bbench\b", 3), (r"\btable\b", 12),
        (r"\b(chair|sofa|couch|stool|ottoman)\b", 12),
        (r"\b(desk|cabinet|shelf|bookcase|wardrobe|dresser|shelving|bed|crib|counter)\b", 13)
    ]:
        match = re.compile(pattern, re.I)
        batch = [x for x in ok if match.search(x["name"]) and x["slug"] not in {y["slug"] for y in out}]
        out.extend(batch[:count])
    if len(out) < 40:
        out.extend([x for x in ok if x["slug"] not in {y["slug"] for y in out}][:40-len(out)])
    selected = {x["slug"] for x in out}
    out.extend(x for x in ok if x["slug"] not in selected)
    return out

def room_rows(rows: list[dict]) -> list[dict]:
    bad = re.compile(r"\b(abandoned|asylum|haunted|horror|backrooms|zombie|warzone)\b", re.I)
    room = [x for x in distinct(rows)
            if re.search(r"\b(interior|room|studio|classroom|living room|bedroom|kitchen|office|"
                         r"gallery|shop|restaurant|cafe|diorama)\b", x["name"], re.I)
            and not bad.search(x["name"])]
    room.sort(key=lambda x: (
        x["slug"] != "photo-studio-interior",
        not bool(re.search(r"\b(interior|room|studio|classroom|living room|bedroom|kitchen|office)\b", x["name"], re.I)),
        bool(re.search(r"\b(anime|cartoon|fantasy)\b", x["name"], re.I)),
        x["name"].casefold()
    ))
    return room

def decor_rows(furniture: list[dict], streets: list[dict], plants: list[dict]) -> list[dict]:
    pattern = re.compile(r"\b(lamp|chandelier|mirror|clock|vase|rug|pillow|cushion|flower|"
                         r"ornament|frame|poster|planter|sign|streetlight|street lamp|lamppost|"
                         r"fountain|mailbox|hydrant|trash can|tree grate)\b", re.I)
    return distinct([x for x in furniture + streets + plants if pattern.search(x["name"])])

def road_rows(rows: list[dict]) -> list[dict]:
    pattern = re.compile(r"\b(asphalt road|road segment|road section|road intersection|street|"
                         r"sidewalk|crosswalk|highway|traffic light|bus stop|street lamp|streetlight|"
                         r"roadside|curb|pavement|intersection)\b", re.I)
    out = [x for x in distinct(rows) if pattern.search(x["name"])]
    out.sort(key=lambda x: (
        not bool(re.search(r"\b(road|intersection|highway|asphalt)\b", x["name"], re.I)),
        x["name"].casefold()
    ))
    return out

def acquire(rows: list[dict], required: int, category: str, subcategory: str,
            folder: str, colours: bool = False, note: str = "",
            batch: str = BATCH) -> list[dict]:
    result, errors = [], []
    for row in rows:
        if len(result) >= required:
            break
        if row["slug"] in TAKEN:
            continue
        tint = COLOURS[len(result) % len(COLOURS)] if colours else None
        try:
            result.append(add_model(row, category, subcategory, folder, tint, note, batch))
        except Exception as exc:
            errors.append(f"{row['slug']}: {str(exc)[:180]}")
            print(f"[asset-skip] {errors[-1]}")
    if len(result) < required:
        raise RuntimeError(f"Only acquired {len(result)}/{required} {category}/{subcategory}; errors={errors[-5:]}")
    return result

def write_catalog(records: list[dict]) -> None:
    labels = {
        "human":"Flat-colour human characters", "animal":"Animals", "vehicle":"Vehicles",
        "furniture":"Furniture", "environment":"Environments, rooms, roads and vegetation",
        "decor":"Decor, food, plants and set dressing"
    }
    counts = Counter(x.get("category", "unknown") for x in records)
    lines = [
        "# 3D-Docs Complete Asset Catalogue", "",
        f"**Total labelled assets: {len(records)}**", "",
        "Every registered model below has a stable ID, descriptive label, category, local file path, source page, direct source URL, licence, file size and SHA-256 checksum.", "",
        "## Category totals", ""
    ]
    for cat in ("human", "animal", "vehicle", "furniture", "environment", "decor"):
        lines.append(f"- **{labels[cat]}:** {counts[cat]}")
    lines.extend(["", "## Individual assets", ""])
    for cat in ("human", "animal", "vehicle", "furniture", "environment", "decor"):
        items = sorted((x for x in records if x.get("category") == cat),
                       key=lambda x: (x.get("subcategory", ""), x.get("name", "").casefold()))
        if not items:
            continue
        lines += [f"### {labels[cat]}", "",
                  "| Asset label | Subcategory | Asset ID | Colour / rig | Licence | Local file | Source page |",
                  "|---|---|---|---|---|---|---|"]
        for x in items:
            state = x.get("display_colour", "")
            if not state and x.get("category") == "human":
                state = "Rigged" if x.get("rigged") else "Static"
            elif not state and x.get("rigged"):
                state = f"Rigged; {x.get('animation_clip_count', 0)} clips"
            lines.append(
                f"| {x.get('name','')} | {x.get('subcategory','')} | {x.get('id','')} "
                f"| {state} | {x.get('license','')} | {x.get('local_path','')} "
                f"| [Source]({x.get('source_page','')}) |"
            )
        lines.append("")
    CATALOG.write_text("\n".join(lines) + "\n", encoding="utf-8")

def write_licences(records: list[dict]) -> None:
    lines = [
        "3D-Docs Full Documentary Asset Library — Per-Asset Licence and Attribution Register",
        f"Expansion batch: {BATCH}", f"Mint catalogue source: {REPO}",
        "The Mint public catalogue README identifies the listed models as CC0 1.0 Universal.",
        "Original CodeLove models keep the exact MIT or CC0 licence text and attribution inherited from the previous asset registry.",
        "Retain the provenance and licence entries below with every redistribution.", ""
    ]
    for x in sorted(records, key=lambda a: (a.get("category", ""), a.get("id", ""))):
        lines += [
            f"[{x.get('id','')}] {x.get('name','')}",
            f"  Category: {x.get('category','')}; subcategory: {x.get('subcategory','')}",
            f"  Local file: {x.get('local_path','')}",
            f"  Source page: {x.get('source_page','')}",
            f"  Direct model URL: {x.get('source_url','')}",
            f"  Creator / source: {x.get('creator','')}",
            f"  Licence: {x.get('license','')}",
            f"  Attribution: {x.get('attribution','')}",
            f"  SHA-256: {x.get('sha256','')}",
            f"  File size: {x.get('file_size_bytes',0)} bytes",
            f"  Rigged: {x.get('rigged',False)}; embedded clips: {x.get('animation_clip_count',0)}",
            f"  Material override: {x.get('material_override','not applied')}", ""
        ]
    LICENSES.write_text("\n".join(lines) + "\n", encoding="utf-8")

def write_index(records: list[dict]) -> None:
    cats = ["human", "animal", "vehicle", "furniture", "environment", "decor"]
    payload = {
        "schema_version": 3,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "asset_policy": {
            "permitted_categories": cats, "mannequins": False, "robots_as_people": False,
            "imported_models_only": True,
            "human_style": "Imported human character geometry with single-colour matte material overrides."
        },
        "counts": {c: sum(1 for x in records if x.get("category") == c) for c in cats},
        "flat_colour_humans": dict(Counter(x.get("display_colour", "uncoloured")
                                           for x in records if x.get("category") == "human")),
        "rigged_count": sum(1 for x in records if x.get("rigged")),
        "with_embedded_animation_count": sum(1 for x in records if x.get("animation_clip_count", 0)),
        "assets": records
    }
    INDEX.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

def package(records: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = [REG, INDEX, CATALOG, LICENSES] + [ROOT / x["local_path"] for x in records]
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for path in sorted(set(files)):
            if not path.is_file():
                raise FileNotFoundError(path)
            z.write(path, path.relative_to(ROOT).as_posix())
    print(f"[bundle] {ZIP.stat().st_size:,} bytes")

def main() -> None:
    registry = json.loads(REG.read_text(encoding="utf-8"))
    records = registry.get("assets", [])
    previous_count = len(records)
    # Prevent duplicate downloads when the baseline registry already has a model.
    TAKEN.update(Path(x["local_path"]).stem for x in records if x.get("local_path"))
    source = {c: catalogue(c) for c in [
        "characters", "furniture", "buildings", "street-props", "trees", "food", "plants"
    ]}
    original_batch = "expanded-2026-12-09"
    added = []

    # Rebuild the original 162-item expansion with its original batch identity.
    added += acquire(
        people(source["characters"]), 30, "human", "flat-colour-human",
        "humans/mint_flat_colour", True,
        "All model materials replaced by one monochrome matte colour. The source geometry remains intact; inspect each model for its own face detail and animation data.",
        batch=original_batch
    )
    added += acquire(
        furniture_rows(source["furniture"]), 40, "furniture",
        "seating-tables-storage", "furniture/mint",
        note="Imported CC0 furniture model.", batch=original_batch
    )
    rooms = acquire(
        room_rows(source["buildings"]), 20, "environment",
        "complete-room-or-interior", "environments/rooms",
        note="Imported complete room, interior or scene model; inspect scale and visible contents in Blender.",
        batch=original_batch
    )
    # Maintain the imported photo studio's pure-white stage/ground treatment.
    studio = next((x for x in rooms if x["id"] == "mint_environment_photo_studio_interior"), None)
    if studio:
        path = ROOT / studio["local_path"]
        flat_material(path, "white", [1.0, 1.0, 1.0, 1.0])
        studio["display_colour"] = "white"
        studio["subcategory"] = "white-studio-ground-stage"
        studio["material_override"] = "All surfaces use a single pure-white matte material."
        studio["notes"] = "Imported Photo Studio Interior, converted to an all-white studio stage with a white floor/ground."
        studio["sha256"] = digest(path)
        studio["file_size_bytes"] = path.stat().st_size
    added += rooms
    added += acquire(
        road_rows(source["street-props"]), 12, "environment",
        "roads-streets-and-streetlights", "environments/roads",
        note="Imported road, street, lamppost, intersection or transit-street model.",
        batch=original_batch
    )
    added += acquire(
        source["trees"], 15, "environment", "trees-and-vegetation",
        "environments/trees", note="Imported tree or vegetation model.",
        batch=original_batch
    )
    added += acquire(
        decor_rows(source["furniture"], source["street-props"], source["plants"]),
        15, "decor", "lamps-signs-plants-and-room-decor", "decor/objects",
        note="Imported decorative or set-dressing model.", batch=original_batch
    )
    added += acquire(
        source["food"], 20, "decor", "food-and-tabletop", "decor/food",
        note="Imported food or drink model for tabletop and scene dressing.",
        batch=original_batch
    )
    added += acquire(
        source["plants"], 10, "decor", "potted-plants-and-small-greenery",
        "decor/plants", note="Imported plant or greenery model for interior set dressing.",
        batch=original_batch
    )

    # New add-on batch: 10 more people, 10 furniture, 3 vehicles, 3 rooms,
    # 5 trees, 5 boulders and 5 additional greenery assets.
    extra = []
    extra += acquire(
        people(source["characters"]), 10, "human", "flat-colour-human",
        "humans/mint_flat_colour", True,
        "Additional imported human character with all visible materials replaced by one matte Fern-style colour.",
        batch=BATCH
    )
    extra += acquire(
        furniture_rows(source["furniture"]), 10, "furniture",
        "seating-tables-storage", "furniture/mint",
        note="Additional imported furniture model.", batch=BATCH
    )
    extra += acquire(
        room_rows(source["buildings"]), 3, "environment",
        "complete-room-or-interior", "environments/rooms",
        note="Additional premade room/interior environment; inspect scale, layout and included furniture in Blender.",
        batch=BATCH
    )

    # Three additional civilian transport models.
    extra += [
        mint_curated(
            "blue-city-bus", "Blue City Bus", "vehicle", "civilian-road-transport",
            "vehicles/mint_civilian", "vehicles",
            "Imported complete civilian city bus model."
        ),
        mint_curated(
            "cartoon-bicycle", "Cartoon Bicycle", "vehicle", "civilian-road-transport",
            "vehicles/mint_civilian", "vehicles",
            "Imported complete civilian bicycle model."
        ),
        mint_curated(
            "1940s-classic-sedan", "1940s Classic Sedan", "vehicle", "civilian-road-transport",
            "vehicles/mint_civilian", "vehicles",
            "Imported complete vintage civilian sedan model."
        ),
    ]

    extra += [
        mint_curated(slug, label, "environment", "trees-and-vegetation",
                     "environments/mint_trees", "trees-and-foliage",
                     "Imported CC0 tree model for outdoor documentary scenes.")
        for slug, label in [
            ("japanese-maple-tree", "Japanese Maple Tree"),
            ("oak-tree", "Oak Tree"),
            ("outdoor-areca-palm-tree", "Outdoor Areca Palm Tree"),
            ("palm-tree", "Palm Tree"),
            ("pine-tree", "Pine Tree"),
        ]
    ]
    extra += [
        mint_curated(slug, label, "environment", "rocks-and-boulders",
                     "environments/mint_rocks", "rocks-and-boulders",
                     "Imported CC0 natural rock or boulder for outdoor environments.")
        for slug, label in [
            ("brown-karoo-boulder", "Brown Karoo Boulder"),
            ("granite-cliff-rock", "Granite Cliff Rock"),
            ("limestone-boulder", "Limestone Boulder"),
            ("mossy-boulder", "Mossy Boulder"),
            ("low-poly-rock-pile", "Low Poly Rock Pile"),
        ]
    ]
    extra += [
        mint_curated(slug, label, "environment", "greenery-and-foliage",
                     "environments/mint_greenery", "trees-and-foliage",
                     "Imported CC0 greenery/foliage model for natural set dressing.")
        for slug, label in [
            ("blueberry-bush", "Blueberry Bush"),
            ("climbing-ivy-vine", "Climbing Ivy Vine"),
            ("green-bamboo-stalks", "Green Bamboo Stalks"),
            ("green-fern-frond", "Green Fern Frond"),
            ("green-grass-clump", "Green Grass Clump"),
        ]
    ]

    ids = {x.get("id") for x in records}
    for item in added + extra:
        if item["id"] in ids:
            raise RuntimeError(f"Duplicate asset ID: {item['id']}")
        ids.add(item["id"])
    records.extend(added)
    records.extend(extra)
    allowed = {"human", "animal", "vehicle", "furniture", "environment", "decor"}
    for x in records:
        if x.get("category") not in allowed:
            raise RuntimeError(f"Forbidden asset category: {x.get('id')}")
        if "mannequin" in x.get("id", "").casefold() or "mannequin" in x.get("name", "").casefold():
            raise RuntimeError(f"Mannequin asset is not allowed: {x.get('id')}")
        p = ROOT / x["local_path"]
        if not p.is_file() or digest(p) != x.get("sha256"):
            raise RuntimeError(f"Missing file or checksum mismatch: {x.get('id')}")
        read_glb(p)

    extra_counts = Counter(x.get("category") for x in extra)
    extra_subcategories = Counter(x.get("subcategory") for x in extra)
    new_humans = [x for x in extra if x.get("category") == "human"]
    colours = Counter(x.get("display_colour") for x in new_humans)
    assert len(new_humans) >= 10, f"Need 10 more humans; got {len(new_humans)}"
    assert extra_counts["furniture"] >= 10, f"Need 10 more furniture items; got {extra_counts['furniture']}"
    assert extra_counts["vehicle"] >= 3, f"Need 3 more vehicles; got {extra_counts['vehicle']}"
    assert extra_subcategories["complete-room-or-interior"] >= 3, "Need 3 more premade rooms"
    assert extra_subcategories["trees-and-vegetation"] >= 5, "Need 5 more trees"
    assert extra_subcategories["rocks-and-boulders"] >= 5, "Need 5 boulder/rock assets"
    assert extra_subcategories["greenery-and-foliage"] >= 5, "Need 5 greenery/foliage assets"
    assert set(colours) >= {"white", "blue", "yellow", "red", "orange"}

    registry["schema_version"] = 3
    registry["asset_policy"] = {
        "permitted_categories": sorted(allowed), "mannequins": False,
        "robots_as_people": False, "environments_and_props": True,
        "imported_models_only": True,
        "human_flat_colours": ["white", "blue", "yellow", "red", "orange"]
    }
    registry["assets"] = records
    REG.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
    write_index(records)
    write_catalog(records)
    write_licences(records)
    package(records)
    all_counts = Counter(x.get("category") for x in added + extra)
    print(f"[expansion-complete] previous={previous_count}; rebuilt-existing-expansion={len(added)}; new-add-on={len(extra)}; total={len(records)}")
    print(f"[extra-counts] categories={dict(extra_counts)}; subcategories={dict(extra_subcategories)}; flat-human-colours={dict(colours)}")
    print(f"[all-expansion-counts] {dict(all_counts)}")
    print(f"[bundle-size] {ZIP.stat().st_size} bytes")

if __name__ == "__main__":
    main()
