#!/usr/bin/env python3
"""Acquire source-verified archival images through multiple independent open-access sources.

Providers: Art Institute of Chicago, Cleveland Museum of Art, The Met, US National Archives,
Library of Congress, National Gallery of Art, and Wikimedia Commons as a limited fallback. No images are generated. Blocked/rate-limited providers are skipped for the remainder of the run.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import quote


import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "documentary" / "american_two_party_system"
IMAGE_DIR = OUT / "images"
DOC_DIR = OUT / "primary_documents"
MIN_EDGE, MAX_EDGE = 1800, 4096
TARGET, MINIMUM = 360, 300
UA = "FRFR-3D-Docs-MultiSource-Archive/3.0 (open-access archival import; contact via repository)"
TIMEOUT = (25, 180)
NGA_DATA_URL = "https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/"
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept": "application/json,image/*,*/*"})
BLOCKED_PROVIDERS: set[str] = set()

class ProviderRateLimited(RuntimeError):
    """The source has rate-limited this runner; stop querying it for this run."""


# Keep the figure names historically accurate. Women are represented as writers,
# correspondents, printers, organisers and civic voices, not as federal office-holders.
FIGURES = [
    ("George Washington", "President; first President of the United States"),
    ("Alexander Hamilton", "Treasury secretary; Federalist organiser"),
    ("Thomas Jefferson", "Secretary of State; Democratic-Republican leader"),
    ("James Madison", "Constitutional architect; Democratic-Republican leader"),
    ("John Adams", "Vice President and second President"),
    ("John Jay", "Chief Justice and diplomat"),
    ("Aaron Burr", "New York politician; election of 1800"),
    ("James Monroe", "Virginia Republican and diplomat"),
    ("John Marshall", "Chief Justice and Federalist leader"),
    ("Patrick Henry", "Anti-Federalist opponent of ratification"),
    ("George Mason", "Anti-Federalist and rights advocate"),
    ("Gouverneur Morris", "Constitutional Convention delegate"),
    ("Edmund Randolph", "Virginia governor and Attorney General"),
    ("George Clinton", "New York governor and Republican leader"),
    ("Roger Sherman", "Connecticut delegate and constitutional negotiator"),
    ("Elbridge Gerry", "Convention delegate and later Vice President"),
    ("James Wilson", "Convention delegate and Supreme Court justice"),
    ("Richard Henry Lee", "Virginia Anti-Federalist"),
    ("Fisher Ames", "Federalist representative"),
    ("Thomas Paine", "Political writer"),
    ("Samuel Adams", "Massachusetts political leader"),
    ("Benjamin Franklin", "Convention elder statesman"),
    ("Thomas Pinckney", "Federalist candidate in 1796"),
    ("Charles Cotesworth Pinckney", "Federalist leader and diplomat"),
    ("Albert Gallatin", "Republican congressional leader"),
    ("John Dickinson", "Constitutional and political writer"),
    ("Abigail Adams", "Political correspondent and advocate for women's legal standing"),
    ("Mercy Otis Warren", "Political writer and critic of the Constitution"),
    ("Judith Sargent Murray", "Essayist on women's education and civic capacity"),
    ("Martha Washington", "First First Lady and public figure"),
    ("Elizabeth Schuyler Hamilton", "Hamilton family and political network"),
    ("Angelica Schuyler Church", "Political and transatlantic correspondent"),
    ("Dolley Madison", "Political hostess and networker"),
    ("Mary Katherine Goddard", "Printer who published a broadside of the Declaration"),
    ("Esther De Berdt Reed", "Organiser of the Ladies Association"),
]

SEARCH_TERMS = [
    ("portraits", "George Washington portrait"),
    ("portraits", "Alexander Hamilton portrait"),
    ("portraits", "Thomas Jefferson portrait"),
    ("portraits", "James Madison portrait"),
    ("portraits", "John Adams portrait"),
    ("portraits", "John Jay portrait"),
    ("portraits", "Aaron Burr portrait"),
    ("portraits", "James Monroe portrait"),
    ("portraits", "Patrick Henry portrait"),
    ("portraits", "Benjamin Franklin portrait"),
    ("portraits", "Abigail Adams portrait"),
    ("portraits", "Mercy Otis Warren portrait"),
    ("portraits", "Judith Sargent Murray portrait"),
    ("portraits", "Martha Washington portrait"),
    ("portraits", "Dolley Madison portrait"),
    ("maps", "United States historical map 1790"),
    ("maps", "United States historical map 1800"),
    ("maps", "Philadelphia historical map 1790"),
    ("maps", "New York historical map 1790"),
    ("maps", "Boston historical map 1775"),
    ("maps", "Virginia historical map 1790"),
    ("maps", "Pennsylvania historical map 1790"),
    ("maps", "election map United States 1800"),
    ("maps", "United States electoral map 1796"),
    ("places", "Independence Hall Philadelphia"),
    ("places", "Federal Hall New York"),
    ("places", "President's House Philadelphia"),
    ("places", "White House Washington DC historical"),
    ("places", "Mount Vernon 18th century"),
    ("places", "Philadelphia 18th century street"),
    ("places", "New York 18th century street"),
    ("events", "Constitutional Convention 1787"),
    ("events", "Declaration of Independence signing"),
    ("events", "Washington inauguration 1789"),
    ("events", "Election of 1800 political cartoon"),
    ("events", "Whiskey Rebellion 1794"),
    ("events", "Jay Treaty 1795"),
    ("events", "Federalist Democratic Republican political cartoon"),
    ("objects", "18th century American printing press"),
    ("objects", "18th century American ballot box"),
    ("objects", "18th century American writing desk quill"),
    ("objects", "18th century American flag thirteen stars"),
    ("objects", "18th century American tavern interior"),
    ("objects", "18th century American congressional chamber"),
    ("documents", "United States Constitution 1787 manuscript"),
    ("documents", "Bill of Rights 1791 manuscript"),
    ("documents", "Twelfth Amendment 1804 manuscript"),
    ("newspapers", "Federalist newspaper 1790s"),
    ("newspapers", "National Gazette 1790s newspaper"),
]

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")[:76] or "archive-image"

def get_json(url: str, params: dict | None = None, attempts: int = 3) -> dict:
    last = None
    for attempt in range(attempts):
        try:
            response = S.get(url, params=params, timeout=TIMEOUT)
            if response.status_code == 429:
                raise ProviderRateLimited(f"HTTP 429 from {response.url}")
            if response.status_code in (500, 502, 503, 504):
                retry = response.headers.get("Retry-After")
                try:
                    delay = min(20, max(2, float(retry))) if retry else min(20, 2 ** (attempt + 1))
                except (TypeError, ValueError):
                    delay = min(20, 2 ** (attempt + 1))
                print(f"[retry] {response.status_code} {response.url}; waiting {delay}s", flush=True)
                time.sleep(delay)
                continue
            response.raise_for_status()
            return response.json()
        except ProviderRateLimited:
            raise
        except Exception as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"GET failed: {url}: {last}")

def save_image(url: str, provider: str, title: str, category: str, source_page: str,
               licence: str, licence_url: str, creator: str = "", credit: str = "",
               description: str = "", source_id: str = "", figure_name: str | None = None,
               source_width: int | None = None, source_height: int | None = None) -> dict | None:
    if provider in BLOCKED_PROVIDERS:
        return None
    if not url or not url.startswith("https://"):
        return None
    if source_width and source_height and max(int(source_width), int(source_height)) < MIN_EDGE:
        return None
    key = hashlib.sha1((provider + "|" + (source_id or source_page) + "|" + url).encode()).hexdigest()[:14]
    target = IMAGE_DIR / category / f"{slug(provider)}-{slug(title)[:54]}-{key}.jpg"
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(".part")
        try:
            saved = False
            for attempt in range(4):
                try:
                    part.unlink(missing_ok=True)
                    with S.get(url, stream=True, timeout=(25, 300)) as response:
                        if response.status_code in (403, 429):
                            BLOCKED_PROVIDERS.add(provider)
                            print(f"[provider-blocked] {provider}: HTTP {response.status_code}; disabling source for this run", flush=True)
                            break
                        if response.status_code in (500, 502, 503, 504):
                            delay = min(20, 2 ** (attempt + 1))
                            print(f"[image-retry] {provider} {response.status_code}; wait={delay}s", flush=True)
                            time.sleep(delay)
                            continue
                        response.raise_for_status()
                        with part.open("wb") as out:
                            for chunk in response.iter_content(512 * 1024):
                                if chunk:
                                    out.write(chunk)
                    with Image.open(part) as check:
                        check.verify()
                    saved = True
                    break
                except Exception as exc:
                    print(f"[image-download-retry] {provider}/{title[:60]}: {str(exc)[:160]}", flush=True)
                    if attempt < 3:
                        time.sleep(min(15, 2 ** attempt))
            if not saved:
                return None
            with Image.open(part) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                if max(image.size) < MIN_EDGE:
                    part.unlink(missing_ok=True)
                    return None
                image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                image.save(target, format="JPEG", quality=93, subsampling=0, optimize=True, progressive=True)
        except Exception as exc:
            print(f"[image-skip] {provider}/{title[:70]}: {str(exc)[:160]}", flush=True)
            return None
        finally:
            part.unlink(missing_ok=True)
    try:
        with Image.open(target) as image:
            width, height = image.size
    except Exception:
        target.unlink(missing_ok=True)
        return None
    if max(width, height) < MIN_EDGE:
        target.unlink(missing_ok=True)
        return None
    return {
        "id": f"{slug(provider)}_{key}", "name": title, "category": category,
        "local_path": target.relative_to(ROOT).as_posix(), "format": "JPEG",
        "width": width, "height": height,
        "resolution_tier": "4K-class" if max(width, height) >= 3840 else "2K-class" if max(width, height) >= 2560 else "HD-class",
        "source_provider": provider, "source_page": source_page, "source_file_url": url,
        "license": licence, "license_url": licence_url, "artist": creator, "credit": credit,
        "description": description[:1400], "figure_name": figure_name,
        "file_size_bytes": target.stat().st_size, "sha256": sha256(target),
        "provenance": f"Imported from {provider}; derivative resized to max {MAX_EDGE}px; not generated."
    }

def figure_for(query: str) -> str | None:
    return next((name for name, _ in FIGURES if name.casefold() in query.casefold()), None)

def acquire_met(seen: set[str], cap: int = 100) -> list[dict]:
    provider, added = "The Metropolitan Museum of Art", []
    queries = [
        "George Washington", "Alexander Hamilton", "Thomas Jefferson", "James Madison",
        "John Adams", "Benjamin Franklin", "Abigail Adams", "American Revolution",
        "American furniture", "American maps", "Philadelphia", "New York"
    ]
    for query in queries:
        if len(added) >= cap: break
        try:
            data = get_json("https://collectionapi.metmuseum.org/public/collection/v1.1/search",
                            {"q": query, "hasImages": "true", "isPublicDomain": "true", "limit": 100, "offset": 0})
        except Exception as exc:
            print(f"[Met-query-skip] {query}: {str(exc)[:130]}", flush=True); continue
        for object_id in data.get("objectIDs") or []:
            if len(added) >= cap: break
            key = f"MET|{object_id}"
            if key in seen: continue
            try:
                obj = get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}")
                if obj.get("isPublicDomain") is not True: continue
                start, end = obj.get("objectBeginDate"), obj.get("objectEndDate")
                if isinstance(start, int) and isinstance(end, int) and (end < 1600 or start > 1835):
                    continue
                url = obj.get("primaryImage") or obj.get("primaryImageSmall")
                if not url: continue
                title = str(obj.get("title") or f"Met object {object_id}")
                category = "maps" if re.search(r"map|chart|plan", title, re.I) else "portraits" if "portrait" in title.casefold() or obj.get("objectName") == "Portrait" else "objects"
                entry = save_image(url, provider, title, category,
                    obj.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{object_id}",
                    "CC0 1.0 (Met Open Access; isPublicDomain=true)",
                    "https://www.metmuseum.org/about-the-met/policies-and-documents/open-access",
                    str(obj.get("artistDisplayName") or ""), str(obj.get("creditLine") or "The Metropolitan Museum of Art Open Access"),
                    f"{obj.get('objectDate','')} | {obj.get('medium','')}", str(object_id),
                    source_width=None, source_height=None)
                if entry: added.append(entry); seen.add(key)
            except Exception as exc:
                print(f"[Met-item-skip] {object_id}: {str(exc)[:100]}", flush=True)
        time.sleep(0.15)
    print(f"[Met-complete] {len(added)} images", flush=True)
    return added

def acquire_aic(seen: set[str], cap: int = 135) -> list[dict]:
    provider, added = "Art Institute of Chicago", []
    queries = [
        "George Washington", "Alexander Hamilton", "Thomas Jefferson", "James Madison",
        "John Adams", "Benjamin Franklin", "American Revolution", "American history",
        "Philadelphia", "New York", "American portrait", "United States map",
        "American landscape", "Founding Fathers", "American furniture"
    ]
    fields = "id,title,artist_title,date_display,date_start,date_end,image_id,thumbnail,is_public_domain,description,main_reference_number"
    for query in queries:
        if len(added) >= cap or provider in BLOCKED_PROVIDERS: break
        try:
            data = get_json("https://api.artic.edu/api/v1/artworks/search", {
                "q": query, "query[term][is_public_domain]": "true",
                "fields": fields, "limit": 100
            })
        except Exception as exc:
            print(f"[AIC-query-skip] {query}: {str(exc)[:130]}", flush=True); continue
        for obj in data.get("data") or []:
            if len(added) >= cap or provider in BLOCKED_PROVIDERS: break
            if obj.get("is_public_domain") is not True or not obj.get("image_id"): continue
            item_id = str(obj.get("id"))
            key = f"AIC|{item_id}"
            if key in seen: continue
            q = query.casefold()
            title = str(obj.get("title") or f"AIC artwork {item_id}")
            if re.search(r"map|atlas|chart|plan", q + " " + title.casefold()):
                category = "maps"
            elif any(n.casefold() in q for n, _ in FIGURES) or "portrait" in q:
                category = "portraits"
            elif "philadelphia" in q or "new york" in q or "landscape" in q:
                category = "places"
            else:
                category = "events" if "revolution" in q or "history" in q else "objects"
            date_display = str(obj.get("date_display") or "")
            date_start = obj.get("date_start")
            date_end = obj.get("date_end")
            # Prefer 17th–early 19th-century material; queries are historical subjects.
            if isinstance(date_start, int) and isinstance(date_end, int) and (date_end < 1600 or date_start > 1840):
                continue
            # AIC's IIIF edge rejects some oversized requests from CI runners;
            # request a large standard derivative instead of the 4096px variant.
            image_url = f"https://www.artic.edu/iiif/2/{obj['image_id']}/full/2048,/0/default.jpg"
            thumb = obj.get("thumbnail") or {}
            entry = save_image(image_url, provider, title, category,
                f"https://www.artic.edu/artworks/{item_id}",
                "Public domain (Art Institute of Chicago API; is_public_domain=true)",
                "https://api.artic.edu/docs/#copyright",
                str(obj.get("artist_title") or ""), "Art Institute of Chicago",
                f"{date_display} | {str(obj.get('description') or '')}", item_id,
                figure_for(query),
                source_width=None, source_height=None)
            if entry: added.append(entry); seen.add(key)
            if provider in BLOCKED_PROVIDERS: break
        time.sleep(0.25)
    print(f"[AIC-complete] {len(added)} images; blocked={provider in BLOCKED_PROVIDERS}", flush=True)
    return added

def acquire_cma(seen: set[str], cap: int = 180) -> list[dict]:
    provider, added = "Cleveland Museum of Art", []
    queries = [
        "George Washington", "Thomas Jefferson", "Benjamin Franklin", "John Adams",
        "American Revolution", "American portrait", "American history", "Philadelphia",
        "New York", "Independence", "United States", "map", "political cartoon",
        "furniture", "printing", "colonial America", "18th century", "Founding Fathers"
    ]
    fields = "id,accession_number,share_license_status,title,creation_date,creation_date_earliest,creation_date_latest,creators,department,type,description,url,images,tombstone"
    for query in queries:
        if len(added) >= cap: break
        try:
            data = get_json("https://openaccess-api.clevelandart.org/api/artworks/", {
                "q": query, "cc0": "", "has_image": 1, "limit": 100, "skip": 0,
                "fields": fields
            })
        except Exception as exc:
            print(f"[CMA-query-skip] {query}: {str(exc)[:130]}", flush=True); continue
        for obj in data.get("data") or []:
            if len(added) >= cap: break
            if obj.get("share_license_status") != "CC0": continue
            key = f"CMA|{obj.get('id')}"
            if key in seen: continue
            images = obj.get("images") or {}
            print_image = images.get("print") or {}
            full_image = images.get("full") or {}
            web_image = images.get("web") or {}
            selected = print_image if print_image.get("url") and max(int(print_image.get("width") or 0), int(print_image.get("height") or 0)) >= MIN_EDGE else full_image
            if not selected.get("url"):
                selected = web_image
            if not selected.get("url"): continue
            width, height = int(selected.get("width") or 0), int(selected.get("height") or 0)
            if max(width, height) < MIN_EDGE: continue
            title = str(obj.get("title") or f"CMA artwork {obj.get('id')}")
            q = query.casefold()
            category = "maps" if "map" in q or re.search(r"map|atlas|chart", title, re.I) else "portraits" if "portrait" in q or any(n.casefold() in q for n, _ in FIGURES) else "places" if "philadelphia" in q or "new york" in q else "events" if "revolution" in q or "history" in q or "independence" in q else "objects"
            creators = obj.get("creators") or []
            artist = "; ".join(str(c.get("description") or c.get("name") or "") for c in creators if isinstance(c, dict))
            entry = save_image(selected["url"], provider, title, category,
                str(obj.get("url") or f"https://clevelandart.org/art/{obj.get('accession_number','')}"),
                "CC0 1.0 (CMA share_license_status=CC0; image record provided)",
                "https://www.clevelandart.org/open-access",
                artist, "The Cleveland Museum of Art Open Access",
                f"{obj.get('creation_date','')} | {obj.get('tombstone','')} | {str(obj.get('description') or '')}",
                str(obj.get("id")), figure_for(query), width, height)
            if entry: added.append(entry); seen.add(key)
        time.sleep(0.18)
    print(f"[CMA-complete] {len(added)} images", flush=True)
    return added

def acquire_commons(seen: set[str], cap: int = 55) -> list[dict]:
    provider, added = "Wikimedia Commons", []
    queries = [
        '"George Washington" portrait', '"Alexander Hamilton" portrait',
        '"Thomas Jefferson" portrait', '"James Madison" portrait',
        '"Abigail Adams" portrait', '"Benjamin Franklin" portrait',
        "Philadelphia historical map 1790", "United States map 1800",
        "Election of 1800 political cartoon", "Independence Hall historical engraving",
        "Federalist Democratic Republican political cartoon",
        "Whiskey Rebellion 1794 historical illustration"
    ]
    for query in queries:
        if len(added) >= cap or provider in BLOCKED_PROVIDERS:
            break
        params = {
            "action": "query", "format": "json", "formatversion": "2",
            "generator": "search", "gsrsearch": query, "gsrnamespace": "6", "gsrlimit": "20",
            "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": str(MAX_EDGE)
        }
        try:
            data = get_json("https://commons.wikimedia.org/w/api.php", params, attempts=2)
            pages = data.get("query", {}).get("pages", [])
        except ProviderRateLimited as exc:
            BLOCKED_PROVIDERS.add(provider)
            print(f"[Commons-rate-limited] {exc}; skipping remaining Commons queries", flush=True)
            break
        except Exception as exc:
            print(f"[Commons-query-skip] {query}: {str(exc)[:120]}", flush=True)
            continue
        for page in pages:
            if len(added) >= cap or provider in BLOCKED_PROVIDERS:
                break
            title = page.get("title", "")
            key = "Commons|" + title
            if not title or key in seen:
                continue
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            licence = str((meta.get("LicenseShortName") or {}).get("value") or "")
            licence_url = str((meta.get("LicenseUrl") or {}).get("value") or "")
            if not any(x in licence.casefold() for x in ("public domain", "cc0", "cc by", "cc-by")):
                continue
            if re.search(r"noncommercial|no derivatives|\bnd\b", licence, re.I):
                continue
            if info.get("mime") not in ("image/jpeg", "image/png"):
                continue
            width, height = int(info.get("width") or 0), int(info.get("height") or 0)
            if max(width, height) < MIN_EDGE:
                continue
            url = info.get("thumburl") or info.get("url")
            category = "maps" if re.search(r"map|atlas|chart", query, re.I) else "portraits" if "portrait" in query.casefold() else "events"
            figure = figure_for(query)
            entry = save_image(
                url, provider, title.removeprefix("File:"), category,
                "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":/"),
                licence, licence_url,
                str((meta.get("Artist") or {}).get("value") or ""),
                str((meta.get("Credit") or {}).get("value") or ""),
                str((meta.get("ImageDescription") or {}).get("value") or ""),
                title, figure, width, height
            )
            if entry:
                added.append(entry)
                seen.add(key)
        if provider in BLOCKED_PROVIDERS:
            break
        time.sleep(0.5)
    print(f"[Commons-complete] {len(added)} images; blocked={provider in BLOCKED_PROVIDERS}", flush=True)
    return added

def acquire_loc(seen: set[str], cap: int = 65) -> list[dict]:
    """Acquire Library of Congress images only when the per-item rights field is explicit.

    The LOC JSON API is public and requires no API key. Search result metadata is
    expanded to the item response because rights and downloadable resource files
    are not consistently present in summary results.
    """
    provider, added = "Library of Congress", []
    queries = [
        "George Washington portrait", "Alexander Hamilton portrait",
        "Thomas Jefferson portrait", "James Madison portrait",
        "John Adams portrait", "Benjamin Franklin portrait",
        "Abigail Adams", "Mercy Otis Warren",
        "United States Constitution 1787", "Declaration of Independence 1776",
        "Federalist political cartoon", "Democratic Republican political cartoon",
        "Philadelphia 1790", "New York 1790", "United States historical map 1800",
        "United States election 1800"
    ]

    def flatten(value):
        if isinstance(value, dict):
            return [str(v) for v in value.values()]
        if isinstance(value, (list, tuple)):
            out = []
            for part in value:
                out.extend(flatten(part))
            return out
        return [str(value)] if value not in (None, "") else []

    for query in queries:
        if len(added) >= cap or provider in BLOCKED_PROVIDERS:
            break
        try:
            data = get_json("https://www.loc.gov/photos/", {
                "q": query, "fo": "json", "c": 50, "sp": 1, "at": "results"
            }, attempts=2)
        except ProviderRateLimited as exc:
            BLOCKED_PROVIDERS.add(provider)
            print(f"[LOC-rate-limited] {exc}; skipping remaining LOC queries", flush=True)
            break
        except Exception as exc:
            print(f"[LOC-query-skip] {query}: {str(exc)[:140]}", flush=True)
            continue

        for result in data.get("results") or []:
            if len(added) >= cap:
                break
            item_id = str(result.get("id") or result.get("url") or "").replace("http://", "https://")
            if not item_id.startswith("https://www.loc.gov/item/"):
                continue
            key = "LOC|" + item_id.rstrip("/")
            if key in seen:
                continue
            try:
                detail_url = item_id.rstrip("/") + "/?fo=json"
                detail = get_json(detail_url, attempts=3)
                item = detail.get("item") or {}
                if result.get("access_restricted") is True or item.get("access_restricted") is True:
                    continue

                rights_values = flatten(item.get("rights")) + flatten(item.get("rights_advisory"))
                if not rights_values:
                    rights_values = flatten(result.get("rights")) + flatten(result.get("rights_advisory"))
                rights_text = " | ".join(rights_values)
                if not re.search(
                    r"public domain|no known restrictions on publication|no known copyright restrictions|no known restrictions",
                    rights_text, re.I
                ):
                    continue

                resources = detail.get("resources") or item.get("resources") or []
                candidates = []
                for resource in resources:
                    if not isinstance(resource, dict):
                        continue
                    file_groups = resource.get("files") or []
                    for group in file_groups:
                        files = group if isinstance(group, list) else [group]
                        for file_info in files:
                            if not isinstance(file_info, dict):
                                continue
                            url = file_info.get("url") or file_info.get("download")
                            mime = str(file_info.get("mimetype") or file_info.get("mime_type") or file_info.get("type") or "")
                            width = int(file_info.get("width") or 0)
                            height = int(file_info.get("height") or 0)
                            if url and ("image" in mime.casefold() or str(url).lower().endswith((".jpg", ".jpeg", ".png"))):
                                if max(width, height) >= MIN_EDGE:
                                    candidates.append((max(width, height), str(url), width or None, height or None))

                # Some LOC photo records expose their source image sizes in image_url
                # rather than the nested resources/files structure. Use those URLs
                # as fallbacks; save_image independently verifies actual dimensions.
                for raw_url in flatten(item.get("image_url")) + flatten(result.get("image_url")):
                    url = raw_url if raw_url.startswith("https://") else "https:" + raw_url if raw_url.startswith("//") else ""
                    if url:
                        px = re.search(r"_(\d+)px\.", url)
                        candidates.append((int(px.group(1)) if px else 0, url, None, None))
                candidates.sort(key=lambda x: x[0], reverse=True)

                title = str(item.get("title") or result.get("title") or "Library of Congress archival image")
                q = query.casefold()
                category = (
                    "maps" if re.search(r"map|atlas|chart", q + " " + title.casefold())
                    else "portraits" if re.search(r"portrait|washington|hamilton|jefferson|madison|adams|franklin|warren", q)
                    else "places" if re.search(r"philadelphia|new york", q)
                    else "documents" if re.search(r"constitution|declaration", q)
                    else "events"
                )
                source_page = str(item.get("url") or result.get("url") or item_id)
                creator_values = flatten(item.get("contributor_names") or item.get("contributors") or result.get("contributor"))
                creator = "; ".join(creator_values[:5])
                description = " | ".join(flatten(item.get("description") or result.get("description"))[:5])
                license_label = (
                    "Public domain (Library of Congress per-item rights field)"
                    if re.search(r"public domain", rights_text, re.I)
                    else "No known restrictions on publication (Library of Congress per-item rights field)"
                )

                entry = None
                for _, url, width, height in candidates:
                    entry = save_image(
                        url, provider, title, category, source_page, license_label,
                        "https://www.loc.gov/legal/", creator,
                        "Library of Congress", description, key, figure_for(query),
                        width, height
                    )
                    if entry:
                        break
                if entry:
                    added.append(entry)
                    seen.add(key)
                    print(f"[LOC] {title[:75]}: {entry['width']}x{entry['height']}", flush=True)
            except ProviderRateLimited as exc:
                BLOCKED_PROVIDERS.add(provider)
                print(f"[LOC-rate-limited] {exc}; stopping remaining LOC item requests", flush=True)
                break
            except Exception as exc:
                print(f"[LOC-item-skip] {item_id}: {str(exc)[:150]}", flush=True)
            time.sleep(0.15)
        if provider in BLOCKED_PROVIDERS:
            break
        time.sleep(0.5)

    print(f"[LOC-complete] {len(added)} images", flush=True)
    return added



def download_nga_csv(url: str, filename: str, attempts: int = 4) -> Path:
    """Download an official NGA open-data CSV with retry-safe files and gzip-aware size checks."""
    target = Path(tempfile.gettempdir()) / filename
    if target.is_file() and target.stat().st_size > 1000:
        return target
    for attempt in range(attempts):
        part = target.with_suffix(target.suffix + ".part")
        part.unlink(missing_ok=True)
        try:
            with S.get(url, stream=True, timeout=(25, 300)) as response:
                if response.status_code == 429:
                    raise ProviderRateLimited(f"HTTP 429 downloading NGA CSV: {url}")
                if response.status_code in (500, 502, 503, 504):
                    delay = min(20, 2 ** (attempt + 1))
                    print(f"[NGA-CSV-retry] HTTP {response.status_code}; wait={delay}s", flush=True)
                    time.sleep(delay)
                    continue
                response.raise_for_status()
                expected = int(response.headers.get("Content-Length") or 0)
                encoding = str(response.headers.get("Content-Encoding") or "identity").casefold()
                received = 0
                with part.open("wb") as out:
                    for chunk in response.iter_content(1024 * 1024):
                        if chunk:
                            out.write(chunk)
                            received += len(chunk)
            # Requests transparently decompresses gzip/br response bodies. The
            # HTTP Content-Length is the compressed wire size, not the decoded CSV.
            if received < 1000 or (expected and encoding in ("", "identity") and received != expected):
                raise RuntimeError(
                    f"CSV download incomplete: received={received}, expected={expected}, content_encoding={encoding}"
                )
            if encoding not in ("", "identity"):
                print(f"[NGA-CSV] decoded {received:,} bytes from {encoding} transfer", flush=True)
            part.replace(target)
            return target
        except ProviderRateLimited:
            part.unlink(missing_ok=True)
            raise
        except Exception as exc:
            part.unlink(missing_ok=True)
            print(f"[NGA-CSV-download-retry] {filename}: {str(exc)[:180]}", flush=True)
            if attempt < attempts - 1:
                time.sleep(min(15, 2 ** attempt))
    raise RuntimeError(f"Could not download NGA open-data CSV: {url}")

def csv_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        # The NGA data dictionary uses mixed-case names (objectID, beginYear,
        # iiifURL). Normalise keys only; preserve their original values.
        for row in reader:
            yield {str(key).casefold(): value for key, value in row.items() if key is not None}

def int_field(row: dict, key: str) -> int | None:
    value = str(row.get(key) or "").strip()
    if not value:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None

def acquire_nga(seen: set[str], cap: int = 70) -> list[dict]:
    """Acquire only NGA images explicitly marked openaccess=1 in published_images.csv."""
    provider, added = "National Gallery of Art", []
    objects_path = download_nga_csv(NGA_DATA_URL + "objects.csv", "nga_objects.csv")
    images_path = download_nga_csv(NGA_DATA_URL + "published_images.csv", "nga_published_images.csv")

    relevant = re.compile(
        r"george washington|alexander hamilton|thomas jefferson|james madison|john adams|"
        r"john jay|aaron burr|james monroe|patrick henry|george mason|gouverneur morris|"
        r"edmund randolph|george clinton|roger sherman|elbridge gerry|james wilson|"
        r"richard henry lee|fisher ames|thomas paine|samuel adams|benjamin franklin|"
        r"thomas pinckney|charles cotesworth pinckney|abigail adams|mercy otis warren|"
        r"judith sargent murray|martha washington|elizabeth schuyler hamilton|"
        r"angelica schuyler church|dolley madison|mary katherine goddard|esther de berdt reed|"
        r"american revolution|united states|declaration of independence|constitution|"
        r"continental congress|federal hall|independence hall|philadelphia|boston|new york|"
        r"mount vernon|liberty|federalist|democratic.republican|founding fathers",
        re.I
    )
    objects: dict[str, dict] = {}
    for obj in csv_rows(objects_path):
        object_id = str(obj.get("objectid") or "").strip()
        title = str(obj.get("title") or "").strip()
        if not object_id or not title or not relevant.search(title):
            continue
        start, end = int_field(obj, "beginyear"), int_field(obj, "endyear")
        if (end is not None and end < 1600) or (start is not None and start > 1950):
            continue
        objects[object_id] = {
            "title": title,
            "display_date": str(obj.get("displaydate") or ""),
            "medium": str(obj.get("medium") or ""),
            "accession_number": str(obj.get("accessionnum") or ""),
            "beginyear": start,
            "endyear": end,
        }
    print(f"[NGA] historically relevant object records={len(objects)}", flush=True)
    if not objects:
        return added

    # Join by NGA object ID. Only the individual image row's openaccess=1
    # flag is accepted; general collection metadata or CC0 dataset terms
    # are not treated as an image licence.
    selected: dict[str, tuple[int, dict]] = {}
    for image_row in csv_rows(images_path):
        if str(image_row.get("openaccess") or "").strip() != "1":
            continue
        object_id = str(image_row.get("depictstmsobjectid") or "").strip()
        if object_id not in objects:
            continue
        width, height = int_field(image_row, "width"), int_field(image_row, "height")
        if not width or not height or max(width, height) < MIN_EDGE:
            continue
        base = str(image_row.get("iiifurl") or "").strip().rstrip("/")
        image_uuid = str(image_row.get("uuid") or "").strip()
        if not base or not image_uuid:
            continue
        pixels = width * height
        if object_id not in selected or pixels > selected[object_id][0]:
            selected[object_id] = (pixels, dict(image_row))

    # Prefer objects with a named historical figure, then other period-specific
    # American-history objects. Stable sort keeps imports repeatable.
    ordered = sorted(
        selected.items(),
        key=lambda pair: (
            0 if figure_for(objects[pair[0]]["title"]) else 1,
            -(pair[1][0]),
            pair[0]
        )
    )
    for object_id, (_, image_row) in ordered:
        if len(added) >= cap:
            break
        image_uuid = str(image_row.get("uuid") or "")
        key = "NGA|" + image_uuid
        if key in seen:
            continue
        obj = objects[object_id]
        title = obj["title"]
        query = title + " " + obj["display_date"]
        category = (
            "maps" if re.search(r"map|atlas|chart|plan", title, re.I)
            else "portraits" if figure_for(title) or re.search(r"portrait", title, re.I)
            else "places" if re.search(r"philadelphia|boston|new york|mount vernon|hall", title, re.I)
            else "events" if re.search(r"revolution|independence|constitution|congress|federalist|liberty", title, re.I)
            else "objects"
        )
        base = str(image_row.get("iiifurl") or "").strip().rstrip("/")
        url = base + "/full/2048,/0/default.jpg"
        accession = obj.get("accession_number") or object_id
        source_page = f"https://www.nga.gov/collection/art-object-page.{object_id}.html"
        entry = save_image(
            url, provider, title, category, source_page,
            "CC0 1.0 (National Gallery of Art Open Access; published_images.openaccess=1)",
            "https://www.nga.gov/terms-and-notices#open-access-policy",
            "", "Courtesy National Gallery of Art",
            f"{obj['display_date']} | {obj['medium']} | accession {accession}",
            image_uuid, figure_for(query),
            int_field(image_row, "width"), int_field(image_row, "height")
        )
        if entry:
            added.append(entry)
            seen.add(key)
            print(f"[NGA] {title[:75]}: {entry['width']}x{entry['height']}", flush=True)

    objects_path.unlink(missing_ok=True)
    images_path.unlink(missing_ok=True)
    print(f"[NGA-complete] {len(added)} open-access images", flush=True)
    return added

def download_verified_image(url: str, target: Path, provider: str, title: str, attempts: int = 5) -> bool:
    part = target.with_suffix(target.suffix + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(attempts):
        part.unlink(missing_ok=True)
        try:
            with S.get(url, stream=True, timeout=(25, 300)) as response:
                if response.status_code == 429 or response.status_code in (500, 502, 503, 504):
                    retry = response.headers.get("Retry-After")
                    try:
                        delay = min(60, max(2, float(retry))) if retry else min(45, 2 ** (attempt + 1))
                    except (TypeError, ValueError):
                        delay = min(45, 2 ** (attempt + 1))
                    print(f"[{provider}-retry] {response.status_code}; wait={delay}s", flush=True)
                    time.sleep(delay)
                    continue
                response.raise_for_status()
                with part.open("wb") as out:
                    for chunk in response.iter_content(512 * 1024):
                        if chunk:
                            out.write(chunk)
            with Image.open(part) as image:
                image.verify()
            part.replace(target)
            return True
        except Exception as exc:
            print(f"[{provider}-download-retry] {title[:70]}: {str(exc)[:160]}", flush=True)
            if attempt < attempts - 1:
                time.sleep(min(45, 2 ** attempt))
    part.unlink(missing_ok=True)
    return False

def acquire_nara(seen: set[str]) -> list[dict]:
    provider = "US National Archives"
    base = "https://www.archives.gov/files/founding-docs/downloads/"
    files = [
        ("declaration_of_independence", "Declaration of Independence, original parchment", "Declaration_Pg1of1_AC.jpg"),
        ("constitution_article_i", "United States Constitution, Article I page", "Constitution_Pg1of4_AC.jpg"),
        ("constitution_article_ii", "United States Constitution, Article II page", "Constitution_Pg2of4_AC.jpg"),
        ("constitution_articles_iii_iv", "United States Constitution, Articles III–IV page", "Constitution_Pg3of4_AC.jpg"),
        ("constitution_articles_v_vii", "United States Constitution, Articles V–VII page", "Constitution_Pg4of4_AC.jpg"),
        ("bill_of_rights", "United States Bill of Rights, original manuscript", "Bill_of_Rights_Pg1of1_AC.jpg"),
        ("eleventh_amendment", "United States Constitution, Eleventh Amendment", "11th_Amendment_Pg1of1_AC.jpg"),
        ("twelfth_amendment", "United States Constitution, Twelfth Amendment", "12th_Amendment_Pg1of1_AC.jpg"),
        ("fourteenth_amendment_page_1", "United States Constitution, Fourteenth Amendment page 1", "14th_Amendment_Pg1of2_AC.jpg"),
        ("fourteenth_amendment_page_2", "United States Constitution, Fourteenth Amendment page 2", "14th_Amendment_Pg2of2_AC.jpg"),
    ]
    added = []
    for asset_id, title, filename in files:
        key = "NARA|" + asset_id
        if key in seen: continue
        url = base + filename
        target = DOC_DIR / f"{asset_id}.jpg"
        try:
            if target.is_file():
                try:
                    with Image.open(target) as existing:
                        existing.verify()
                except Exception:
                    target.unlink(missing_ok=True)
            if not target.is_file():
                if not download_verified_image(url + "?download=true", target, "NARA", title):
                    raise RuntimeError("Could not download a complete, readable archival image after retries")
            with Image.open(target) as im:
                image = ImageOps.exif_transpose(im).convert("RGB")
                image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                temp = target.with_suffix(".converted.jpg")
                image.save(temp, format="JPEG", quality=94, subsampling=0, optimize=True)
                temp.replace(target)
                width, height = image.size
            added.append({
                "id": "nara_" + asset_id, "name": title, "category": "primary_documents",
                "local_path": target.relative_to(ROOT).as_posix(), "format": "JPEG",
                "width": width, "height": height,
                "resolution_tier": "4K-class" if max(width,height) >= 3840 else "2K-class" if max(width,height) >= 2560 else "HD-class",
                "source_provider": provider, "source_page": "https://www.archives.gov/founding-docs/downloads",
                "source_file_url": url, "license": "Public domain (National Archives statement)",
                "license_url": "https://www.archives.gov/founding-docs/downloads",
                "artist": "United States National Archives and Records Administration",
                "credit": "Credit the National Archives as the original source.",
                "file_size_bytes": target.stat().st_size, "sha256": sha256(target),
                "provenance": "Actual National Archives manuscript scan; not recreated."
            })
            seen.add(key)
            print(f"[NARA] {asset_id}: {width}x{height}", flush=True)
        except Exception as exc:
            print(f"[NARA-skip] {asset_id}: {str(exc)[:130]}", flush=True)
    print(f"[NARA-complete] {len(added)} document scans", flush=True)
    return added

def main() -> None:
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict] = []
    seen: set[str] = set()
    providers = [
        ("Art Institute of Chicago", lambda: acquire_aic(seen)),
        ("Cleveland Museum of Art", lambda: acquire_cma(seen)),
        ("The Metropolitan Museum of Art", lambda: acquire_met(seen)),
        ("US National Archives", lambda: acquire_nara(seen)),
        ("Library of Congress", lambda: acquire_loc(seen)),
        ("National Gallery of Art", lambda: acquire_nga(seen)),
        ("Wikimedia Commons", lambda: acquire_commons(seen)),
    ]
    for name, fn in providers:
        try:
            new_rows = fn()
            all_rows.extend(new_rows)
            print(f"[provider-summary] {name}: {len(new_rows)}", flush=True)
        except Exception as exc:
            print(f"[provider-failed] {name}: {str(exc)[:240]}; continuing", flush=True)

    # Stable IDs are unique at provider + object level.
    unique: dict[str, dict] = {}
    for item in all_rows:
        unique[item["id"]] = item
    rows = list(unique.values())
    provider_counts: dict[str, int] = {}
    for item in rows:
        name = item.get("source_provider") or "unknown"
        provider_counts[name] = provider_counts.get(name, 0) + 1
    providers_used = sorted(provider_counts)
    if len(providers_used) < 2:
        raise RuntimeError(f"Refusing single-source publication. Providers that passed: {providers_used}")
    if len(rows) < MINIMUM:
        raise RuntimeError(f"Only {len(rows)} images passed source, licence, resolution and checksum validation; need {MINIMUM}. Provider totals: {provider_counts}")
    ids = [x["id"] for x in rows]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Duplicate archival image IDs.")
    for item in rows:
        path = ROOT / item["local_path"]
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"Missing/checksum mismatch: {item['id']}")
        if not item.get("source_page") or not item.get("license"):
            raise RuntimeError(f"Missing provenance/licence: {item['id']}")

    rows.sort(key=lambda x: (x["category"], x["name"].casefold()))
    counts = {}
    for item in rows:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    registry = {
        "schema_version": 2,
        "title": "American Two-Party System — multi-source image-first documentary archive",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "policy": {
            "synthetic_images": False, "target_image_assets": TARGET, "minimum_image_assets": MINIMUM,
            "minimum_independent_sources": 2, "min_source_long_edge_px": MIN_EDGE,
            "max_derivative_long_edge_px": MAX_EDGE,
            "license_rule": "Per-item public domain, CC0, CC BY or CC BY-SA only; ND and NC excluded."
        },
        "source_policy": {
            "minimum_independent_sources": 2,
            "providers_required": providers_used,
            "provider_counts": provider_counts,
            "rights_screening": "Per-item check: Art Institute is_public_domain=true (provider disabled on HTTP 403); CMA share_license_status=CC0; Met isPublicDomain=true; NARA public-domain founding-document scans; LOC item rights advisory (provider disabled on HTTP 429); NGA published_images.openaccess=1, defined in the NGA data dictionary as unrestricted and released under the official CC0 image policy; Commons individual image licence (rate-limited providers are disabled immediately).",
            "unknown_rights": "Rejected",
            "synthetic_images": False
        },
        "counts": counts, "assets": rows
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "asset_registry.json").write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    catalog = [
        "# American Two-Party System — Documentary Asset Catalogue", "",
        f"**Verified imported image assets: {len(rows)}**", "",
        "The original files are committed below. Every entry has source, licence, attribution, dimensions, and SHA-256 provenance.", "",
        "## Provider totals", ""
    ]
    for provider, count in sorted(provider_counts.items()):
        catalog.append(f"- **{provider}:** {count}")
    catalog += ["", "## Category totals", ""]
    for category, count in sorted(counts.items()):
        catalog.append(f"- **{category.replace('_',' ').title()}:** {count}")
    catalog += ["", "## Asset list", ""]
    for category in sorted(counts):
        catalog += [f"### {category.replace('_',' ').title()}", "",
                    "| Asset | Resolution | Licence | Repository path | Source |",
                    "|---|---:|---|---|---|"]
        for item in rows:
            if item["category"] == category:
                catalog.append(f"| {item['name'].replace('|','/')} | {item['width']}×{item['height']} | {item['license'].replace('|','/')} | {item['local_path']} | [Source]({item['source_page']}) |")
        catalog.append("")
    (OUT / "ASSET_CATALOG.md").write_text("\n".join(catalog) + "\n", encoding="utf-8")

    readme = [
        "# American Two-Party System — Multi-source Asset Pack", "",
        f"**{len(rows)} verified images and original-document scans.**", "",
        "No generated portraits, recreated maps, or synthetic document facsimiles are included.", "",
        "## Providers", ""
    ]
    for provider, count in sorted(provider_counts.items()):
        readme.append(f"- {provider}: {count}")
    readme += [
        "", "## Quality and rights", "",
        f"- Source-image long edge is at least {MIN_EDGE}px. Images are never upscaled.",
        "- Art Institute: per-record is_public_domain=true.",
        "- Cleveland Museum of Art: per-record share_license_status=CC0 and image file published.",
        "- The Met: per-record isPublicDomain=true.",
        "- National Archives: actual founding-document scans with public-domain statement.",
        "- Library of Congress: individual item rights statement and original downloadable image; provider-level circuit breaker stops on HTTP 429.",
        "- National Gallery of Art: only published_images.openaccess=1 images; official open-access policy releases them under CC0.",
        "- Wikimedia Commons: individual file licence metadata; noncommercial/no-derivatives excluded.",
        "- Every image stores the source page, direct file URL, rights, source/artist credit, pixel dimensions and SHA-256.",
        "", "## Use in documentary scenes", "",
        "Use authentic portraits, maps, period places, objects and primary documents. Move the camera over maps and documents; use measured push-ins on portraits and archival objects.",
        "", "## Historical research", "",
        "See docs/AMERICAN_TWO_PARTY_SYSTEM_ASSET_RESEARCH.md for the history outline and planned shot logic.", ""
    ]
    (OUT / "README.md").write_text("\n".join(readme), encoding="utf-8")
    print(f"[MULTI-SOURCE-COMPLETE] images={len(rows)} providers={provider_counts}; categories={counts}", flush=True)

if __name__ == "__main__":
    main()
