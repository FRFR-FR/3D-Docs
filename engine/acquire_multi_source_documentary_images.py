#!/usr/bin/env python3
"""Multi-source, rights-screened archival image acquisition for 3D-Docs.

Providers: Library of Congress, The Met Open Access, optional Smithsonian Open Access,
National Archives founding-doc scans, and Wikimedia Commons with Retry-After backoff.
No images are generated. Every imported file retains its original source and rights record.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import acquire_american_two_party_system_pack as legacy

OUT = legacy.OUT
IMAGE_DIR = legacy.IMAGE_DIR
DOC_DIR = legacy.DOC_DIR
MIN_EDGE = legacy.MIN_EDGE
MAX_EDGE = legacy.MAX_EDGE
TIMEOUT = (25, 150)
TARGET = 360
MINIMUM = 300
UA = "FRFR-3D-Docs-MultiSource-Archive/2.0 (public educational research)"
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept": "application/json,image/*,*/*"})
SMITHSONIAN_KEY = os.getenv("SMITHSONIAN_API_KEY", "").strip()

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")[:80] or "archive-image"

def fetch_json(url: str, params: dict | None = None, attempts: int = 5) -> dict:
    last = None
    for attempt in range(attempts):
        try:
            response = S.get(url, params=params, timeout=TIMEOUT)
            if response.status_code == 429 or response.status_code in (500, 502, 503, 504):
                wait = response.headers.get("Retry-After")
                try:
                    delay = min(60, max(2, float(wait))) if wait else min(60, 2 ** attempt * 2)
                except (TypeError, ValueError):
                    delay = min(60, 2 ** attempt * 2)
                print(f"[retry] {response.status_code} {response.url}; sleep={delay}s")
                time.sleep(delay)
                continue
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(min(30, 2 ** attempt))
    raise RuntimeError(f"GET failed after {attempts} attempts: {url}: {last}")

def image_urls(value) -> list[str]:
    found = []
    if isinstance(value, str) and value.startswith(("https://", "http://")):
        found.append(value)
    elif isinstance(value, list):
        for v in value:
            found.extend(image_urls(v))
    elif isinstance(value, dict):
        for k in ("url", "image", "src", "download", "content", "href"):
            if k in value:
                found.extend(image_urls(value[k]))
    return list(dict.fromkeys(found))

def save_image(url: str, provider: str, title: str, category: str, source_page: str,
               license_name: str, license_url: str = "", creator: str = "",
               attribution: str = "", description: str = "", figure: dict | None = None,
               source_id: str = "") -> dict | None:
    if not url or not url.startswith(("https://", "http://")):
        return None
    key = hashlib.sha1((provider + "|" + (source_id or source_page) + "|" + url).encode()).hexdigest()[:14]
    target = IMAGE_DIR / category / f"{provider.lower().replace(' ','-')}-{slug(title)[:60]}-{key}.jpg"
    if not target.exists():
        try:
            legacy.download_image(url, target)
        except Exception as exc:
            print(f"[image-skip] {provider} | {title[:80]} | {str(exc)[:140]}")
            return None
    try:
        with Image.open(target) as im:
            width, height = im.size
    except Exception:
        target.unlink(missing_ok=True)
        return None
    if max(width, height) < MIN_EDGE:
        target.unlink(missing_ok=True)
        return None
    return {
        "id": f"{slug(provider)}_{key}",
        "name": title,
        "category": category,
        "local_path": target.relative_to(ROOT).as_posix(),
        "format": "JPEG",
        "width": width,
        "height": height,
        "resolution_tier": "4K-class" if max(width, height) >= 3840 else "2K-class" if max(width, height) >= 2560 else "HD-class",
        "source_provider": provider,
        "source_page": source_page,
        "source_file_url": url,
        "license": license_name,
        "license_url": license_url,
        "artist": creator,
        "credit": attribution,
        "description": description[:1400],
        "figure_name": figure.get("name") if figure else None,
        "figure_role": figure.get("role") if figure else None,
        "file_size_bytes": target.stat().st_size,
        "sha256": sha256(target),
        "provenance": f"Imported from {provider}; derivative resized to max {MAX_EDGE}px; not generated."
    }

def loc_queries():
    figures = [f'"{name}" portrait' for name, _, _ in legacy.FIGURES]
    topics = [
        "United States historical map 1790 1800", "Philadelphia city map 1790",
        "New York city map 1790", "Boston map 1775", "Virginia map 1790",
        "Whiskey Rebellion Pennsylvania 1794", "United States election 1800 political cartoon",
        "Federalist Democratic Republican newspaper 1790s", "United States Constitution 1787 convention",
        "George Washington inauguration 1789", "John Adams inauguration 1797",
        "Alexander Hamilton portrait painting", "Thomas Jefferson portrait painting",
        "Abigail Adams portrait painting", "Mercy Otis Warren portrait",
        "18th century American printing press", "18th century American tavern interior",
        "Federal Hall New York 1789", "Independence Hall Philadelphia 1787",
        "President's House Philadelphia 1790s", "White House 1800 Washington DC",
        "Jay Treaty 1795 political cartoon", "Twelfth Amendment 1804 manuscript",
        "Northwest Territory map 1787", "electoral college map 1796",
        "electoral college map 1800", "early American newspaper 1790s"
    ]
    return figures + topics

def loc_rights_ok(item: dict, result: dict) -> tuple[bool, str]:
    values = []
    for obj in (item, result):
        for key in ("rights", "rights_advisory", "rights_statement", "usage"):
            v = obj.get(key)
            if isinstance(v, str):
                values.append(v)
            elif isinstance(v, dict):
                values.extend(str(x) for x in v.values() if isinstance(x, str))
            elif isinstance(v, list):
                values.extend(str(x) for x in v if isinstance(x, str))
    text = " | ".join(values)
    if re.search(r"no known (copyright )?restrictions|public domain|not subject to copyright|no restrictions on publication", text, re.I):
        return True, text
    return False, text

def acquire_loc(rows: list[dict], seen: set[str], cap: int = 145) -> list[dict]:
    provider_rows = []
    base_url = "https://www.loc.gov/search/"
    for query in loc_queries():
        if len(provider_rows) >= cap:
            break
        try:
            data = fetch_json(base_url, {"fo":"json", "q":query, "c":30, "at":"results"})
        except Exception as exc:
            print(f"[LOC-query-skip] {query}: {str(exc)[:160]}")
            continue
        for result in data.get("results", []):
            if len(provider_rows) >= cap:
                break
            item_url = result.get("id") or result.get("url")
            if not item_url:
                continue
            key = "LOC|" + item_url
            if key in seen:
                continue
            try:
                detail = fetch_json(item_url if "fo=json" in item_url else item_url.rstrip("/") + "?fo=json")
                item = detail.get("item") if isinstance(detail.get("item"), dict) else detail
                ok, rights = loc_rights_ok(item, result)
                if not ok:
                    continue
                candidates = []
                for source in (detail, item, result):
                    for field in ("image_url", "image", "resources", "image_metadata"):
                        candidates.extend(image_urls(source.get(field)))
                    for resource in source.get("resources", []) if isinstance(source.get("resources"), list) else []:
                        candidates.extend(image_urls(resource))
                candidates = list(dict.fromkeys(candidates))
                if not candidates:
                    continue
                title = str(item.get("title") or result.get("title") or "Library of Congress archival image")
                category = "maps" if re.search(r"map|atlas|chart|plan", query, re.I) else "portraits" if re.search(r"portrait", query, re.I) else "events"
                fig = None
                for name, _, role in legacy.FIGURES:
                    if name.casefold() in query.casefold():
                        fig = {"name":name, "role":role}
                        break
                chosen = next((u for u in candidates if re.search(r"\.(jpg|jpeg|png)(\?|$)", u, re.I)), candidates[0])
                entry = save_image(chosen, "Library of Congress", title, category, item_url,
                                   "Public domain / no-known-restrictions per item record",
                                   "https://www.loc.gov/rr/print/195_copr.html",
                                   str(item.get("contributors") or item.get("created_published") or ""),
                                   str(item.get("rights") or rights),
                                   str(item.get("description") or item.get("summary") or ""),
                                   fig, source_id=item_url)
                if entry:
                    provider_rows.append(entry); seen.add(key)
            except Exception as exc:
                print(f"[LOC-item-skip] {str(item_url)[:100]}: {str(exc)[:140]}")
        time.sleep(0.18)
    print(f"[LOC-complete] {len(provider_rows)} images")
    return provider_rows

def acquire_met(seen: set[str], cap: int = 65) -> list[dict]:
    provider_rows = []
    queries = [
        "George Washington", "Alexander Hamilton", "Thomas Jefferson", "James Madison",
        "Abigail Adams", "American Revolution", "United States map", "Philadelphia",
        "New York", "American political history", "American furniture 18th century",
        "American portrait 1790"
    ]
    for query in queries:
        if len(provider_rows) >= cap:
            break
        try:
            found = fetch_json("https://collectionapi.metmuseum.org/public/collection/v1.1/search",
                               {"q":query, "hasImages":"true", "isPublicDomain":"true", "limit":50, "offset":0})
        except Exception as exc:
            print(f"[Met-query-skip] {query}: {str(exc)[:140]}")
            continue
        ids = found.get("objectIDs") or []
        for object_id in ids:
            if len(provider_rows) >= cap:
                break
            key = f"MET|{object_id}"
            if key in seen:
                continue
            try:
                obj = fetch_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}")
                if obj.get("isPublicDomain") is not True:
                    continue
                begin, end = obj.get("objectBeginDate"), obj.get("objectEndDate")
                if isinstance(begin, int) and isinstance(end, int) and (end < 1600 or begin > 1830):
                    continue
                url = obj.get("primaryImage") or obj.get("primaryImageSmall")
                if not url:
                    continue
                title = str(obj.get("title") or f"Met Open Access object {object_id}")
                category = "maps" if re.search(r"map|chart|plan", title, re.I) else "portraits" if re.search(r"portrait", title, re.I) or obj.get("objectName") == "Portrait" else "objects"
                entry = save_image(url, "The Metropolitan Museum of Art", title, category,
                                   obj.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{object_id}",
                                   "CC0 1.0 (Met Open Access; object isPublicDomain=true)",
                                   "https://www.metmuseum.org/about-the-met/policies-and-documents/open-access",
                                   str(obj.get("artistDisplayName") or ""),
                                   str(obj.get("creditLine") or "The Metropolitan Museum of Art Open Access"),
                                   str(obj.get("objectDate") or "") + " | " + str(obj.get("medium") or ""),
                                   source_id=str(object_id))
                if entry:
                    provider_rows.append(entry); seen.add(key)
            except Exception as exc:
                print(f"[Met-item-skip] {object_id}: {str(exc)[:130]}")
        time.sleep(0.2)
    print(f"[Met-complete] {len(provider_rows)} images")
    return provider_rows

def acquire_smithsonian(seen: set[str], cap: int = 45) -> list[dict]:
    if not SMITHSONIAN_KEY:
        print("[Smithsonian-skip] no SMITHSONIAN_API_KEY secret configured; other providers continue")
        return []
    provider_rows = []
    queries = [
        "George Washington portrait", "Alexander Hamilton portrait", "Thomas Jefferson portrait",
        "Abigail Adams portrait", "early American political cartoon", "United States 18th century map",
        "American furniture 18th century", "Philadelphia 1790"
    ]
    for query in queries:
        if len(provider_rows) >= cap:
            break
        try:
            data = fetch_json("https://api.si.edu/openaccess/api/v1.0/search",
                              {"q":query, "rows":25, "api_key":SMITHSONIAN_KEY})
        except Exception as exc:
            print(f"[Smithsonian-query-skip] {query}: {str(exc)[:140]}")
            continue
        for row in (data.get("response", {}).get("rows") or []):
            if len(provider_rows) >= cap:
                break
            content = row.get("content") or {}
            desc = content.get("descriptiveNonRepeating") or {}
            media = (desc.get("online_media") or {}).get("media") or []
            item_id = row.get("id") or desc.get("record_ID") or ""
            key = "SI|" + item_id
            if not item_id or key in seen:
                continue
            for m in media:
                usage = m.get("usage") or {}
                access = str(usage.get("access") or "").upper()
                if access != "CC0":
                    continue
                url = m.get("content") or m.get("url")
                if not url:
                    continue
                title = str((content.get("freetext") or {}).get("title", [{}])[0].get("content") or item_id)
                page = desc.get("record_link") or f"https://www.si.edu/object/{item_id}"
                entry = save_image(url, "Smithsonian Open Access", title, "objects", page,
                                   "CC0 1.0 (Smithsonian Open Access; media usage access=CC0)",
                                   "https://www.si.edu/openaccess", str(m.get("credit") or ""),
                                   str(m.get("usage") or "Smithsonian Open Access"),
                                   str(m.get("description") or ""),
                                   source_id=item_id)
                if entry:
                    provider_rows.append(entry); seen.add(key); break
        time.sleep(0.25)
    print(f"[Smithsonian-complete] {len(provider_rows)} images")
    return provider_rows

def acquire_commons(seen: set[str], cap: int = 95) -> list[dict]:
    provider_rows = []
    queries = [f'"{name}" portrait' for name, _, _ in legacy.FIGURES]
    queries += [query for _, query in legacy.TOPICS]
    for query in queries:
        if len(provider_rows) >= cap:
            break
        try:
            params = {
                "action":"query", "format":"json", "formatversion":"2",
                "generator":"search", "gsrsearch":query, "gsrnamespace":"6", "gsrlimit":"35",
                "prop":"imageinfo", "iiprop":"url|size|mime|extmetadata", "iiurlwidth":str(MAX_EDGE)
            }
            data = fetch_json("https://commons.wikimedia.org/w/api.php", params)
            pages = data.get("query", {}).get("pages", [])
        except Exception as exc:
            print(f"[Commons-query-skip] {query}: {str(exc)[:140]}")
            continue
        for page in pages:
            if len(provider_rows) >= cap:
                break
            title = page.get("title", "")
            key = "Commons|" + title
            if not title or key in seen:
                continue
            category = "maps" if re.search(r"map|atlas|chart", query, re.I) else "portraits" if re.search(r"portrait", query, re.I) else "events"
            fig = next(({"name":n,"role":role} for n,_,role in legacy.FIGURES if n.casefold() in query.casefold()), None)
            try:
                entry = legacy.record_page(page, category, query, fig)
                if entry:
                    entry["source_provider"] = "Wikimedia Commons"
                    provider_rows.append(entry); seen.add(key)
            except Exception as exc:
                print(f"[Commons-item-skip] {title}: {str(exc)[:130]}")
        time.sleep(0.35)
    print(f"[Commons-complete] {len(provider_rows)} images")
    return provider_rows

def add_nara(seen: set[str]) -> list[dict]:
    try:
        rows = legacy.acquire_nara()
        for row in rows:
            row["source_provider"] = "US National Archives"
            seen.add("NARA|" + row["id"])
        return rows
    except Exception as exc:
        print(f"[NARA-source-error] {exc}")
        return []

def main():
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    seen: set[str] = set()

    # Do not allow one provider to be a single point of failure.
    for provider, fn in [
        ("LOC", lambda: acquire_loc(rows, seen)),
        ("Met", lambda: acquire_met(seen)),
        ("Smithsonian", lambda: acquire_smithsonian(seen)),
        ("NARA", lambda: add_nara(seen)),
        ("Commons", lambda: acquire_commons(seen)),
    ]:
        try:
            added = fn()
            rows.extend(added)
            print(f"[provider-summary] {provider}: {len(added)}")
        except Exception as exc:
            print(f"[provider-failed] {provider}: {str(exc)[:250]}; continuing with other providers")

    # Preserve all provider records and reject duplicates before publication.
    unique = {}
    for item in rows:
        unique[item["id"]] = item
    rows = list(unique.values())
    providers = sorted({x.get("source_provider", "unknown") for x in rows})
    if len(providers) < 2:
        raise RuntimeError(f"Refusing one-source publication. Providers passed validation: {providers}")
    if len(rows) < MINIMUM:
        raise RuntimeError(f"Only {len(rows)} images passed all source, rights, size and checksum checks; need {MINIMUM}. Providers: {providers}")

    for item in rows:
        path = ROOT / item["local_path"]
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"Missing/checksum mismatch: {item['id']}")
    legacy.write_outputs(rows)

    registry_path = OUT / "asset_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    provider_counts = {}
    for item in rows:
        p = item.get("source_provider", "unknown")
        provider_counts[p] = provider_counts.get(p, 0) + 1
    registry["source_policy"] = {
        "minimum_independent_sources": 2,
        "providers_required": providers,
        "provider_counts": provider_counts,
        "rights_screening": "Per-item record check. Unknown, NC and ND rights are excluded.",
        "synthetic_images": False,
        "min_source_long_edge_px": MIN_EDGE,
        "max_derivative_long_edge_px": MAX_EDGE
    }
    registry_path.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    readme_path = OUT / "README.md"
    current = readme_path.read_text(encoding="utf-8")
    addition = ["", "## Multi-source provenance", "",
                 f"- Independent providers passing validation: {len(providers)} ({', '.join(providers)}).",
                 "- Minimum source rule: at least two independent providers per archive; source and rights are recorded per file.",
                 "- Rights screening: public-domain/no-known-restrictions sources, Met CC0, Smithsonian CC0, NARA public-domain scans, or individually permissive Commons licences.",
                 "- If one provider rate-limits or fails, the remaining sources continue; Wikimedia uses Retry-After/exponential backoff.",
                 ""]
    readme_path.write_text(current.rstrip() + "\n" + "\n".join(addition), encoding="utf-8")
    print(f"[MULTI-SOURCE-COMPLETE] images={len(rows)} providers={provider_counts}")

if __name__ == "__main__":
    main()
