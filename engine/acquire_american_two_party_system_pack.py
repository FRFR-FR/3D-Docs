#!/usr/bin/env python3
"""Acquire a source-verified image-first archive for the American first party system.

No synthetic images are created. Commons images are licence-screened and checked for
minimum source dimensions. National Archives manuscript masters are preserved as derivatives.
"""
from __future__ import annotations
import hashlib, html, json, re, time
from pathlib import Path
from urllib.parse import quote
import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "documentary" / "american_two_party_system"
IMAGE_DIR, DOC_DIR = OUT / "images", OUT / "primary_documents"
API = "https://commons.wikimedia.org/w/api.php"
NARA_BASE = "https://www.archives.gov/files/founding-docs/downloads/"
UA = "FRFR-3D-Docs-Documentary-Asset-Research/1.0 (public educational archive)"
MIN_EDGE, MAX_EDGE, TARGET, MINIMUM, PER_QUERY = 1800, 4096, 330, 300, 7
TIMEOUT = (25, 180)
S = requests.Session()
S.headers.update({"User-Agent": UA})

# Women are included as writers, correspondents, organisers, printers and civic voices.
# The accompanying guide distinguishes influence from formal office-holding in the 1790s.
FIGURES = [
("George Washington","man","President; sought to hold the coalition together"),
("Alexander Hamilton","man","Treasury secretary; Federalist organiser and policy architect"),
("Thomas Jefferson","man","Secretary of State; Democratic-Republican leader"),
("James Madison","man","Constitutional architect; later Democratic-Republican leader"),
("John Adams","man","Vice President and second President; Federalist"),
("John Jay","man","Chief Justice; diplomat; Federalist"),
("Aaron Burr","man","New York politician; Democratic-Republican; election of 1800"),
("James Monroe","man","Virginia Republican; diplomat and later President"),
("John Marshall","man","Federalist leader and Chief Justice"),
("Patrick Henry","man","Anti-Federalist opponent of ratification"),
("George Mason","man","Anti-Federalist; demanded protections for individual rights"),
("Gouverneur Morris","man","Constitutional Convention delegate and Federalist"),
("Edmund Randolph","man","Virginia governor; Convention delegate; Attorney General"),
("George Clinton","man","New York governor; anti-Federalist / Republican"),
("Roger Sherman","man","Connecticut delegate; signer and constitutional negotiator"),
("Elbridge Gerry","man","Convention delegate; opposed the final Constitution"),
("James Wilson","man","Convention delegate; leading advocate for ratification"),
("Richard Henry Lee","man","Virginia Anti-Federalist; opponent of strong central power"),
("Fisher Ames","man","Federalist representative; prominent ratification speaker"),
("Thomas Paine","man","Political writer whose republican arguments shaped public debate"),
("Samuel Adams","man","Massachusetts political leader; initially skeptical of the Constitution"),
("Benjamin Franklin","man","Convention elder statesman and coalition advocate"),
("Thomas Pinckney","man","Federalist candidate in the 1796 election"),
("Charles Cotesworth Pinckney","man","Federalist leader and diplomat"),
("Albert Gallatin","man","Republican leader in Congress; fiscal critic of Hamilton"),
("John Dickinson","man","Convention delegate; constitutional and political writer"),
("Abigail Adams","woman","Political correspondent; advocate for women's legal and civic standing"),
("Mercy Otis Warren","woman","Political writer; published an early critique of the Constitution"),
("Judith Sargent Murray","woman","Essayist on women's education and civic capacity"),
("Martha Washington","woman","First First Lady; public figure in the early presidency"),
("Elizabeth Schuyler Hamilton","woman","Hamilton family and political network; later preserved his papers"),
("Angelica Schuyler Church","woman","Political and transatlantic correspondence network"),
("Dolley Madison","woman","Political hostess and networker in the early republic"),
("Mary Katherine Goddard","woman","Printer who published an early broadside of the Declaration"),
("Esther De Berdt Reed","woman","Organiser of the Ladies Association during the Revolution"),
]

TOPICS = [
("documents","United States Constitution 1787 manuscript parchment"),
("documents","United States Bill of Rights 1791 manuscript"),
("documents","Twelfth Amendment United States manuscript 1804"),
("documents","Federalist Papers original newspaper 1787 1788"),
("documents","Anti Federalist papers newspaper 1787"),
("documents","Jay Treaty 1794 original document"),
("documents","Alien and Sedition Acts 1798 original document"),
("documents","Kentucky Resolutions 1798 manuscript"),
("documents","Virginia Resolutions 1798 manuscript"),
("documents","Farewell Address George Washington 1796 newspaper"),
("documents","1796 election campaign broadside United States"),
("documents","1800 United States election campaign broadside"),
("newspapers","Federalist newspaper 1790s Gazette of the United States"),
("newspapers","National Gazette 1790s newspaper Jefferson Freneau"),
("newspapers","Aurora General Advertiser 1790s newspaper Philadelphia"),
("newspapers","American newspaper printing press 18th century engraving"),
("maps","United States map 1783 thirteen states historical"),
("maps","United States map 1790 states historical"),
("maps","United States map 1796 historical map"),
("maps","United States map 1800 historical map"),
("maps","Electoral map United States presidential election 1796"),
("maps","Electoral map United States presidential election 1800"),
("maps","Philadelphia city plan 1790 historical map"),
("maps","New York City map 1790 historical"),
("maps","Boston map 1775 historical"),
("maps","Virginia map 1790 historical"),
("maps","Pennsylvania map 1790 historical"),
("maps","Western Pennsylvania Whiskey Rebellion map"),
("maps","Lexington Concord battle map 1775"),
("maps","Saratoga battle map 1777"),
("maps","Yorktown siege map 1781"),
("maps","Trenton battle map 1776"),
("maps","Thirteen colonies map 1775"),
("maps","Northwest Territory map 1787 Ohio River"),
("maps","United States states 1790 census map"),
("places","Independence Hall Philadelphia 18th century engraving"),
("places","Congress Hall Philadelphia 18th century engraving"),
("places","Federal Hall New York 1789 engraving"),
("places","President House Philadelphia 1790s engraving"),
("places","White House 1800 President House Washington DC historical"),
("places","United States Capitol 1800 historical engraving"),
("places","Mount Vernon 18th century engraving"),
("places","Philadelphia State House yard 1787 historical"),
("places","New York City Broadway 1790 historical engraving"),
("places","Boston Massachusetts State House 18th century"),
("places","Lexington Green 1775 historical painting"),
("places","Concord North Bridge 1775 historical painting"),
("places","Whiskey Rebellion 1794 Pennsylvania historical illustration"),
("places","Bunker Hill 1775 historical painting"),
("events","Constitutional Convention 1787 painting Independence Hall"),
("events","United States Constitution signing 1787 painting"),
("events","Washington inauguration 1789 painting"),
("events","John Adams inauguration 1797 painting"),
("events","Election of 1800 political cartoon Jefferson Adams"),
("events","Whiskey Rebellion 1794 historical illustration"),
("events","French Revolution 1789 political cartoon American reaction"),
("events","Jay Treaty 1795 political cartoon"),
("events","Washington Farewell Address 1796 painting"),
("events","ratification debate 1788 political cartoon"),
("events","Anti Federalist Federalist political cartoon 1790s"),
("events","early American political campaign 1790s engraving"),
("objects","18th century quill inkstand parchment writing desk"),
("objects","18th century printing press type newspaper office"),
("objects","18th century American ballot box voting"),
("objects","18th century United States flag thirteen stars"),
("objects","18th century American militia uniform"),
("objects","18th century horse carriage Philadelphia street"),
("objects","18th century tavern meeting room American"),
("objects","18th century congressional chamber assembly room"),
("objects","18th century ship harbor New York Philadelphia"),
("objects","Federalist Democratic Republican political cartoon 1790s"),
("objects","United States presidential seal 1790s"),
("objects","18th century American newspaper masthead"),
("objects","George Washington cabinet 1790s painting"),
("objects","Hamilton Jefferson cabinet debate 1790s"),
]

NARA_FILES = [
("declaration_of_independence","Declaration of Independence, actual parchment","Declaration_Pg1of1_AC.jpg"),
("constitution_article_i","United States Constitution, Article I page","Constitution_Pg1of4_AC.jpg"),
("constitution_article_ii","United States Constitution, Article II page","Constitution_Pg2of4_AC.jpg"),
("constitution_articles_iii_iv","United States Constitution, Articles III–IV page","Constitution_Pg3of4_AC.jpg"),
("constitution_articles_v_vii","United States Constitution, Articles V–VII page","Constitution_Pg4of4_AC.jpg"),
("bill_of_rights","United States Bill of Rights, original manuscript","Bill_of_Rights_Pg1of1_AC.jpg"),
("eleventh_amendment","United States Constitution, Eleventh Amendment","11th_Amendment_Pg1of1_AC.jpg"),
("twelfth_amendment","United States Constitution, Twelfth Amendment","12th_Amendment_Pg1of1_AC.jpg"),
("fourteenth_amendment_page_1","United States Constitution, Fourteenth Amendment page 1","14th_Amendment_Pg1of2_AC.jpg"),
("fourteenth_amendment_page_2","United States Constitution, Fourteenth Amendment page 2","14th_Amendment_Pg2of2_AC.jpg"),
]

def clean(v):
    v = html.unescape(re.sub(r"<[^>]+>", " ", v or ""))
    return re.sub(r"\s+", " ", v).strip()

def slug(v):
    return re.sub(r"[^a-z0-9]+", "-", v.casefold()).strip("-")[:90] or "asset"

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

def licence_ok(v):
    s = (v or "").casefold()
    if "noncommercial" in s or "no derivatives" in s or re.search(r"\bnd\b", s):
        return False
    return any(x in s for x in ("public domain", "cc0", "cc by", "cc-by"))

def commons_search(query):
    params = {
        "action":"query","format":"json","formatversion":"2",
        "generator":"search","gsrsearch":query,"gsrnamespace":"6","gsrlimit":"50",
        "prop":"imageinfo","iiprop":"url|size|mime|extmetadata","iiurlwidth":str(MAX_EDGE)
    }
    r = S.get(API, params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json().get("query", {}).get("pages", [])

def download_image(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    try:
        with S.get(url, stream=True, timeout=TIMEOUT) as r:
            r.raise_for_status()
            with tmp.open("wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    if chunk: f.write(chunk)
        with Image.open(tmp) as src:
            im = ImageOps.exif_transpose(src).convert("RGB")
            im.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            im.save(tmp, format="JPEG", quality=92, subsampling=0, optimize=True, progressive=True)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    with Image.open(target) as im:
        return im.width, im.height

def record_page(page, category, query, figure=None):
    info = (page.get("imageinfo") or [{}])[0]
    meta = info.get("extmetadata") or {}
    licence = clean((meta.get("LicenseShortName") or {}).get("value", ""))
    if not licence_ok(licence) or info.get("mime") not in ("image/jpeg", "image/png"):
        return None
    sw, sh = int(info.get("width") or 0), int(info.get("height") or 0)
    if max(sw, sh) < MIN_EDGE: return None
    title = page.get("title", "File:unknown")
    description = clean((meta.get("ImageDescription") or {}).get("value", ""))
    artist = clean((meta.get("Artist") or {}).get("value", ""))
    credit = clean((meta.get("Credit") or {}).get("value", ""))
    url = info.get("thumburl") or info.get("url")
    if not url: return None
    token = hashlib.sha1((title + "|" + url).encode()).hexdigest()[:10]
    target = IMAGE_DIR / category / f"{slug(title.replace('File:',''))[:70]}-{token}.jpg"
    if not target.is_file():
        try: w, h = download_image(url, target)
        except Exception as exc:
            print(f"[skip] {title}: {str(exc)[:120]}")
            return None
    else:
        with Image.open(target) as im: w, h = im.size
    if max(w, h) < MIN_EDGE:
        target.unlink(missing_ok=True); return None
    full_body = bool(re.search(r"full[- ]length|full body|standing figure|standing portrait|whole[- ]length",
                               (title + " " + description).casefold()))
    return {
        "id":"commons_" + token, "name":title.removeprefix("File:"), "category":category,
        "local_path":target.relative_to(ROOT).as_posix(), "format":"JPEG",
        "width":w, "height":h,
        "resolution_tier":"4K-class" if max(w,h)>=3840 else "2K-class" if max(w,h)>=2560 else "HD-class",
        "source_page":"https://commons.wikimedia.org/wiki/" + quote(title.replace(" ","_"), safe=":/"),
        "source_file_url":info.get("url",""), "downloaded_derivative_url":url,
        "license":licence, "license_url":clean((meta.get("LicenseUrl") or {}).get("value","")),
        "artist":artist, "credit":credit, "description":description[:1400],
        "search_query":query,
        "figure_name":figure["name"] if figure else None,
        "figure_role":figure["role"] if figure else None,
        "portrait_scope":("full-body/standing indicated by source metadata" if full_body
                          else "portrait source; full-body not confirmed") if figure else None,
        "file_size_bytes":target.stat().st_size, "sha256":digest(target),
        "provenance":"Wikimedia Commons source file; resized to max 4096px long edge; content not generated."
    }

def acquire_commons():
    rows, seen = [], set()
    for name, gender, role in FIGURES:
        figure = {"name":name,"gender":gender,"role":role}
        found = False
        for query in (f'"{name}" full-length portrait', f'"{name}" portrait painting'):
            for page in commons_search(query):
                title = page.get("title","")
                if title in seen: continue
                item = record_page(page,"portraits",query,figure)
                if item:
                    rows.append(item); seen.add(title); found = True; break
            if found: break
        print(f"[figure] {name}: {'found' if found else 'no >=1800px permissive image'}")
        time.sleep(0.08)
    for category, query in TOPICS:
        if len(rows) >= TARGET: break
        added = 0
        try: pages = commons_search(query)
        except Exception as exc:
            print(f"[query-error] {query}: {str(exc)[:120]}"); continue
        for page in pages:
            if len(rows) >= TARGET or added >= PER_QUERY: break
            title = page.get("title","")
            if title in seen: continue
            item = record_page(page,category,query)
            if item:
                rows.append(item); seen.add(title); added += 1
        print(f"[topic] {query}: +{added}; total={len(rows)}")
        time.sleep(0.12)
    if len(rows) < MINIMUM:
        raise RuntimeError(f"Only {len(rows)} Commons images passed provenance/licence/resolution checks; need {MINIMUM}.")
    return rows

def acquire_nara():
    rows = []
    for asset_id, label, filename in NARA_FILES:
        url = NARA_BASE + filename
        target = DOC_DIR / f"{asset_id}.jpg"
        if not target.is_file():
            tmp = target.with_suffix(".part")
            try:
                with S.get(url + "?download=true", stream=True, timeout=TIMEOUT) as r:
                    r.raise_for_status()
                    with tmp.open("wb") as f:
                        for chunk in r.iter_content(1024 * 1024):
                            if chunk: f.write(chunk)
                with Image.open(tmp) as src:
                    im = ImageOps.exif_transpose(src).convert("RGB")
                    im.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                    im.save(tmp, format="JPEG", quality=94, subsampling=0, optimize=True)
                tmp.replace(target)
            finally: tmp.unlink(missing_ok=True)
        with Image.open(target) as im: w,h = im.size
        rows.append({
            "id":"nara_" + asset_id,"name":label,"category":"primary_documents",
            "local_path":target.relative_to(ROOT).as_posix(),"format":"JPEG","width":w,"height":h,
            "resolution_tier":"4K-class" if max(w,h)>=3840 else "2K-class",
            "source_page":"https://www.archives.gov/founding-docs/downloads",
            "source_file_url":url,"license":"Public domain (National Archives statement)",
            "license_url":"https://www.archives.gov/founding-docs/downloads",
            "artist":"United States National Archives and Records Administration",
            "credit":"Credit the National Archives as the original source.",
            "file_size_bytes":target.stat().st_size,"sha256":digest(target),
            "provenance":"Actual National Archives scan, resized to max 4096px long edge; not recreated."
        })
        print(f"[NARA] {asset_id}: {w}x{h}")
    return rows

def write_outputs(rows):
    OUT.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda x:(x["category"],x["name"].casefold()))
    counts = {}
    for x in rows: counts[x["category"]] = counts.get(x["category"],0)+1
    registry = {
        "schema_version":1,"title":"American Two-Party System — image-first documentary archive",
        "generated_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
        "policy":{"synthetic_images":False,"public_domain_or_permissive_licences_only":True,
                  "minimum_source_long_edge_px":MIN_EDGE,"maximum_derivative_long_edge_px":MAX_EDGE,
                  "target_image_assets":TARGET,"minimum_image_assets":MINIMUM,
                  "licence_rule":"Public domain, CC0, CC BY or CC BY-SA only; NC and ND excluded."},
        "counts":counts,"assets":rows
    }
    (OUT/"asset_registry.json").write_text(json.dumps(registry,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    lines=["# American Two-Party System — Documentary Asset Catalogue","",
           f"**Verified imported image assets: {len(rows)}**","",
           "Every image is stored in this folder with source, licence, attribution, dimensions and checksum.","",
           "## Category totals",""]
    for cat,count in sorted(counts.items()): lines.append(f"- **{cat.replace('_',' ').title()}:** {count}")
    lines += ["","## Asset list",""]
    for cat in sorted(counts):
        lines += [f"### {cat.replace('_',' ').title()}","","| Asset | Resolution | Licence | Repository path | Source |",
                  "|---|---:|---|---|---|"]
        for x in rows:
            if x["category"]==cat:
                lines.append(f"| {x['name'].replace('|','/')} | {x['width']}×{x['height']} | "
                             f"{x['license'].replace('|','/')} | {x['local_path']} | [Source]({x['source_page']}) |")
        lines.append("")
    (OUT/"ASSET_CATALOG.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    found = {x["figure_name"] for x in rows if x.get("figure_name")}
    fullbody = {x["figure_name"] for x in rows if x.get("figure_name") and
                str(x.get("portrait_scope","")).startswith("full-body")}
    missing = [x[0] for x in FIGURES if x[0] not in found]
    c = counts
    lines = [
        "# American Two-Party System — Asset Pack","",
        f"**{len(rows)} imported, source-verified images and primary-document scans.**","",
        "This is an image-first archival collection. No AI-generated portraits, maps, scenes or document facsimiles are included.","",
        "## Included material","",
        f"- {c.get('portraits',0)} portrait/person-reference images.",
        f"- {c.get('maps',0)} historical maps and geographic/electoral references.",
        f"- {c.get('primary_documents',0)} high-resolution National Archives manuscript scans.",
        f"- {c.get('documents',0)} other primary-source documents and political writing.",
        f"- {c.get('places',0)} period places and architecture.",
        f"- {c.get('events',0)} event and political-scene references.",
        f"- {c.get('newspapers',0)} newspaper/printing references.",
        f"- {c.get('objects',0)} material-culture and contextual detail images.","",
        "## People coverage","",
        f"- Named figures found: {len(found)} of {len(FIGURES)}.",
        f"- Source metadata/title explicitly indicated full-body or standing imagery for {len(fullbody)} named figures.",
        "- A portrait hit is not called full-body unless its source title or description supports that classification.",
        "- Women are included as correspondents, writers, organisers, printers and civic voices. They were not formal voting participants in the 1790s federal party system; this pack does not overstate their office-holding or voting rights.",""
    ]
    if missing: lines += ["### Figures without a permissively licensed image at the required resolution",""]+[f"- {x}" for x in missing]+[""]
    lines += [
        "## Image standards","",
        f"- Source-image long edge must be at least {MIN_EDGE}px; derivatives are capped at {MAX_EDGE}px and never upscaled.",
        "- Public domain, CC0, CC BY and CC BY-SA licences accepted; NC and ND excluded.",
        "- Every asset has source URL, licence, attribution, dimensions and SHA-256 in asset_registry.json.",
        "- Manuscripts/maps are kept separate from portraits and event scenes.","",
        "## Import","",
        "The actual JPGs are committed under images/ and primary_documents/. Import them into the editor as ordinary image files, then use purposeful camera movement: slow push-ins on portraits, lateral pans over maps, and detail-to-wide moves on manuscript pages.","",
        "## National Archives master scans","",
        "The National Archives states that these founding-document images are public domain and requests credit as the source. Wikimedia Commons files retain each item's separate licence/credit record.","",
        "## Research/production notes","",
        "See docs/AMERICAN_TWO_PARTY_SYSTEM_ASSET_RESEARCH.md for the historical sequence, visual shot logic and documentary-channel study.",""
    ]
    (OUT/"README.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"[complete] {len(rows)} images; categories={counts}; people={len(found)}/{len(FIGURES)}; full-body metadata hits={len(fullbody)}; missing={missing}")

def main():
    IMAGE_DIR.mkdir(parents=True,exist_ok=True)
    DOC_DIR.mkdir(parents=True,exist_ok=True)
    rows = acquire_commons() + acquire_nara()
    ids=[x["id"] for x in rows]
    if len(ids)!=len(set(ids)): raise RuntimeError("Duplicate image IDs detected.")
    for x in rows:
        p=ROOT/x["local_path"]
        if not p.is_file() or digest(p)!=x["sha256"]: raise RuntimeError(f"Missing/checksum error: {x['id']}")
    write_outputs(rows)

if __name__=="__main__": main()
