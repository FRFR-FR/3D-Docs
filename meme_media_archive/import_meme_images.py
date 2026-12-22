#!/usr/bin/env python3
"""Import actual meme image files into assets/memes/images.

Every meme index CSV with a search_query column is searched through Openverse
and Wikimedia Commons. Only CC0/public-domain, CC BY and CC BY-SA files are
downloaded. All imported images get a source-and-licence manifest row.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MEMES = ROOT / "assets" / "memes"
IMAGE_ROOT = MEMES / "images"
OPENVERSE = "https://api.openverse.org/v1/images/"
COMMONS = "https://commons.wikimedia.org/w/api.php"
UA = "3D-Docs-meme-image-import/1.0 (rights-labelled asset acquisition)"
MAX_BYTES = 18 * 1024 * 1024
HEADERS = {"User-Agent": UA}
LOCK = threading.Lock()
SEEN_HASHES: set[str] = set()
HASH_PATHS: dict[str, str] = {}
STOPWORDS = {
    "meme", "memes", "template", "reaction", "image", "images", "photo",
    "picture", "funny", "the", "and", "for", "with", "from", "this",
    "that", "classic", "internet", "viral", "video", "audio", "face",
}


def get_json(url: str, params: dict, attempts: int = 4) -> dict | None:
    for attempt in range(attempts):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=40)
            if response.status_code == 429:
                retry = response.headers.get("Retry-After", "")
                try:
                    delay = min(max(int(retry), 2), 20)
                except ValueError:
                    delay = 4
                time.sleep(delay)
                continue
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            if attempt == attempts - 1:
                print("Search error: " + str(exc)[:220], file=sys.stderr, flush=True)
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def licence_allowed(value: str) -> bool:
    code = (value or "").strip().lower().replace("creative commons", "cc")
    code = re.sub(r"[\s_]+", "-", code)
    if any(term in code for term in (
        "by-nc", "by-nd", "noncommercial", "non-commercial",
        "no-derivatives", "noderivatives", "all-rights-reserved", "unknown",
    )):
        return False
    if "cc0" in code or "public-domain" in code or code == "pdm":
        return True
    return (
        "by-sa" in code or "sharealike" in code
        or code in ("by", "cc-by")
        or code.startswith("cc-by-")
        or code.startswith("attribution")
    )


def licence_url_from_openverse(item: dict) -> str:
    return str(item.get("license_url") or "")


def openverse_search(query: str) -> list[dict]:
    data = get_json(OPENVERSE, {
        "q": query,
        "page": 1,
        "page_size": 30,
        "license": "cc0,pdm,by,by-sa",
        "extension": "jpg,jpeg,png,webp,gif",
        "filter_dead": "true",
        "mature": "false",
    })
    rows = []
    for item in (data or {}).get("results", []):
        licence = str(item.get("license") or "")
        direct = str(item.get("url") or "")
        if not licence_allowed(licence) or not direct.startswith("https://"):
            continue
        rows.append({
            "provider": "Openverse",
            "title": str(item.get("title") or ""),
            "creator": str(item.get("creator") or ""),
            "source_url": str(item.get("foreign_landing_url") or ""),
            "direct_url": direct,
            "license": licence,
            "license_version": str(item.get("license_version") or ""),
            "license_url": licence_url_from_openverse(item),
            "attribution": str(item.get("attribution") or ""),
            "tags": " ".join(str(tag.get("name") or "") for tag in (item.get("tags") or []) if isinstance(tag, dict)),
            "description": str(item.get("description") or ""),
            "source": str(item.get("source") or ""),
            "query": query,
        })
    return rows


def metadata_value(metadata: dict, key: str) -> str:
    item = metadata.get(key) or {}
    value = item.get("value", "") if isinstance(item, dict) else item
    return re.sub(r"<[^>]+>", " ", str(value or "")).strip()


def commons_image_rows(query: str, limit: int = 30) -> list[dict]:
    data = get_json(COMMONS, {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": "filetype:bitmap " + query,
        "gsrnamespace": 6,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1600,
    })
    rows = []
    pages = (data or {}).get("query", {}).get("pages", {})
    for page in pages.values():
        title = str(page.get("title") or "")
        # Do not turn PDF book scans, SVG drawings, or documents into fake meme images.
        if not re.search(r"\.(?:jpe?g|png|webp|gif|bmp)$", title, re.IGNORECASE):
            continue
        info = (page.get("imageinfo") or [{}])[0]
        metadata = info.get("extmetadata") or {}
        licence = metadata_value(metadata, "LicenseShortName")
        direct = str(info.get("thumburl") or info.get("url") or "")
        if not licence_allowed(licence) or not direct.startswith("https://"):
            continue
        rows.append({
            "provider": "Wikimedia Commons",
            "title": title,
            "creator": metadata_value(metadata, "Artist"),
            "source_url": str(info.get("descriptionurl") or ""),
            "direct_url": direct,
            "license": licence,
            "license_version": "",
            "license_url": metadata_value(metadata, "LicenseUrl"),
            "attribution": metadata_value(metadata, "Credit"),
            "tags": metadata_value(metadata, "ObjectName") + " " + metadata_value(metadata, "ImageDescription"),
            "description": metadata_value(metadata, "ImageDescription"),
            "source": "Wikimedia Commons",
            "query": query,
        })
    return rows


def words(text: str) -> set[str]:
    return {
        word for word in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(word) >= 3 and word not in STOPWORDS
    }


def relevance(query: str, row: dict) -> int:
    # Match against visible asset metadata, not the source URL. URLs often
    # repeat a search term even when the file itself is unrelated.
    query_words = words(query)
    title_words = words(str(row.get("title") or ""))
    tag_words = words(str(row.get("tags") or "") + " " + str(row.get("description") or ""))
    return len(query_words & title_words) * 4 + len(query_words & tag_words)


def is_relevant_meme(reference_name: str, candidate: dict) -> bool:
    query_words = words(reference_name)
    title_words = words(str(candidate.get("title") or ""))
    tag_words = words(str(candidate.get("tags") or "") + " " + str(candidate.get("description") or ""))
    title_matches = query_words & title_words
    tag_matches = query_words & tag_words
    if not query_words:
        return False
    if len(query_words) == 1:
        return len(title_matches) == 1
    # Require two identifying title tokens, or one title token supported by
    # matching descriptive metadata. A generic URL or common word is not enough.
    return len(title_matches) >= 2 or (len(title_matches) >= 1 and len(tag_matches) >= 1)


def image_payload(candidate: dict) -> tuple[bytes | None, str]:
    last_error = ""
    for attempt in range(4):
        try:
            response = requests.get(
                candidate["direct_url"], headers=HEADERS, stream=True, timeout=50
            )
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = min(max(int(retry_after), 3), 45)
                except ValueError:
                    delay = min(3 * (2 ** attempt), 24)
                response.close()
                time.sleep(delay)
                continue
            response.raise_for_status()
            chunks = []
            total = 0
            for chunk in response.iter_content(128 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_BYTES:
                    return None, "OVER_18MB"
                chunks.append(chunk)
            payload = b"".join(chunks)
            if not payload:
                return None, "EMPTY_DOWNLOAD"
            return payload, "OK"
        except Exception as exc:
            last_error = str(exc)[:180]
            if attempt < 3:
                time.sleep(2 * (attempt + 1))
    return None, "DOWNLOAD_FAILED: " + (last_error or "HTTP retry limit reached")


def save_image(candidate: dict, filepath_without_extension: Path) -> tuple[str | None, dict]:
    payload, status = image_payload(candidate)
    if payload is None:
        return None, {"status": status, **candidate}

    digest = hashlib.sha256(payload).hexdigest()
    with LOCK:
        if digest in SEEN_HASHES:
            existing = HASH_PATHS.get(digest, "")
            return None, {
                "status": "DUPLICATE_IMAGE",
                "sha256": digest,
                "duplicate_of": existing,
                **candidate,
            }

    try:
        with Image.open(BytesIO(payload)) as source:
            source.load()
            width, height = source.size
            if width < 180 or height < 140:
                return None, {
                    "status": "IMAGE_TOO_SMALL",
                    "width": width,
                    "height": height,
                    **candidate,
                }

            filepath_without_extension.parent.mkdir(parents=True, exist_ok=True)
            if getattr(source, "is_animated", False) and source.format == "GIF":
                output = filepath_without_extension.with_suffix(".gif")
                output.write_bytes(payload)
            else:
                output = filepath_without_extension.with_suffix(".webp")
                if "A" in source.getbands():
                    converted = source.convert("RGBA")
                else:
                    converted = source.convert("RGB")
                converted.thumbnail((1600, 1600))
                converted.save(output, "WEBP", quality=89, method=6)

    except Exception as exc:
        return None, {
            "status": "IMAGE_DECODE_OR_CONVERSION_FAILED: " + str(exc)[:180],
            **candidate,
        }

    relative = str(output.relative_to(ROOT)).replace("\\", "/")
    with LOCK:
        if digest in SEEN_HASHES:
            try:
                output.unlink(missing_ok=True)
            except Exception:
                pass
            return None, {
                "status": "DUPLICATE_IMAGE",
                "sha256": digest,
                "duplicate_of": HASH_PATHS.get(digest, ""),
                **candidate,
            }
        SEEN_HASHES.add(digest)
        HASH_PATHS[digest] = relative

    return relative, {
        "status": "IMPORTED",
        "file_path": relative,
        "sha256": digest,
        "size_bytes": output.stat().st_size,
        "width": width,
        "height": height,
        **candidate,
    }


def slug(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "-", value or "").strip("-")
    return value[:100] or "meme"


def read_all_indexes() -> list[dict]:
    refs = []
    seen_queries = set()
    seen_ids = set()
    index_files = sorted(MEMES.glob("*meme_index.csv"))
    for path in index_files:
        if path.name == "ishowspeed_meme_index.csv":
            continue
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row_number, row in enumerate(reader, start=1):
                query = (row.get("search_query") or "").strip()
                if not query:
                    continue
                query_key = re.sub(r"\s+", " ", query.casefold()).strip()
                if query_key in seen_queries:
                    continue
                seen_queries.add(query_key)
                identity = row.get("id") or row.get("meme_name") or row.get("name") or query
                identity = slug(identity)
                if identity in seen_ids:
                    identity = slug(path.stem + "-" + str(row_number) + "-" + identity)
                seen_ids.add(identity)
                refs.append({
                    "reference_id": identity,
                    "reference_name": row.get("meme_name") or row.get("name") or row.get("label") or query,
                    "category": row.get("category") or "",
                    "search_query": query,
                    "index_file": path.name,
                })
    return refs


def import_reference(ref: dict) -> tuple[dict, dict | None]:
    # Search the actual meme name first. The old workflow queried long generic
    # descriptions such as "meme template reaction", which often surfaced
    # unrelated documents and images. Fall back to the curated search phrase.
    variants = []
    for value in (ref.get("reference_name"), ref.get("search_query")):
        value = re.sub(r"\s+", " ", str(value or "")).strip()
        if value and value.casefold() not in {item.casefold() for item in variants}:
            variants.append(value)

    attempted = []
    candidates_seen = 0
    for query in variants:
        candidates = openverse_search(query)
        candidates.extend(commons_image_rows(query))
        candidates_seen += len(candidates)
        candidates.sort(
            key=lambda item: (relevance(ref["reference_name"], item),
                              item.get("provider") == "Wikimedia Commons"),
            reverse=True,
        )

        for candidate in candidates[:20]:
            if not is_relevant_meme(ref["reference_name"], candidate):
                continue
            filename, row = save_image(
                candidate,
                IMAGE_ROOT / slug(ref["reference_id"]),
            )
            if filename:
                row.update(ref)
                status = dict(ref)
                status.update({
                    "status": "IMPORTED",
                    "file_path": filename,
                    "provider": candidate["provider"],
                    "license": candidate["license"],
                    "matched_query": query,
                })
                return status, row
            attempted.append(row.get("status", "FAILED"))

    status = dict(ref)
    status.update({
        "status": "NO_EXACT_LICENSED_IMAGE",
        "candidates_found": candidates_seen,
        "attempts": "; ".join(attempted[:10]),
    })
    return status, None


SPEED_SEED_FILES = [
    "File:IShowSpeed RR25.jpg",
    "File:IShowSpeed November 2021 (52502829419).jpg",
    "File:IShowSpeed at Trifecta Somerset, Singapore.jpg",
    "File:IShowSpeed playing FIFA Heroes at the ENVER office.jpg",
    "File:IShowSpeed at Chinatown (Portrait) 01.jpg",
    "File:IShowSpeed at Chinatown (Portrait) 02.jpg",
    "File:IShowSpeed at Chinatown (Portrait) 03 (cropped).jpg",
    "File:IShowSpeed at Pahang Street, Singapore - 20240924 - RSKY 01.jpg",
    "File:IShowSpeed at Pahang Street, Singapore - 20240924 - RSKY 02.jpg",
    "File:2023 Sidemen Charity Match Speed Penalty.jpg",
]


def speed_candidate_for_title(title: str) -> dict | None:
    data = get_json(COMMONS, {
        "action": "query",
        "format": "json",
        "titles": title,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1600,
    })
    pages = (data or {}).get("query", {}).get("pages", {})
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        metadata = info.get("extmetadata") or {}
        licence = metadata_value(metadata, "LicenseShortName")
        direct = str(info.get("thumburl") or info.get("url") or "")
        if not licence_allowed(licence) or not direct.startswith("https://"):
            return None
        return {
            "provider": "Wikimedia Commons",
            "title": str(page.get("title") or title),
            "creator": metadata_value(metadata, "Artist"),
            "source_url": str(info.get("descriptionurl") or ""),
            "direct_url": direct,
            "license": licence,
            "license_version": "",
            "license_url": metadata_value(metadata, "LicenseUrl"),
            "attribution": metadata_value(metadata, "Credit"),
            "query": "IShowSpeed reaction photo",
        }
    return None


def find_speed_candidates() -> list[dict]:
    candidates = []
    seen_titles = set()

    for title in SPEED_SEED_FILES:
        candidate = speed_candidate_for_title(title)
        if candidate:
            key = candidate["title"].casefold()
            if key not in seen_titles:
                seen_titles.add(key)
                candidates.append(candidate)

    # Fill any gaps with additional licensed IShowSpeed images indexed on Commons.
    for query in ("IShowSpeed", "Darren Watkins IShowSpeed"):
        data = get_json(COMMONS, {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:bitmap " + query,
            "gsrnamespace": 6,
            "gsrlimit": 50,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 1600,
        })
        pages = (data or {}).get("query", {}).get("pages", {})
        for page in pages.values():
            title = str(page.get("title") or "")
            if not re.search(r"\.(?:jpe?g|png|webp|gif|bmp)$", title, re.IGNORECASE):
                continue
            if "ishowspeed" not in title.casefold() and "darren watkins" not in title.casefold():
                continue
            info = (page.get("imageinfo") or [{}])[0]
            metadata = info.get("extmetadata") or {}
            licence = metadata_value(metadata, "LicenseShortName")
            direct = str(info.get("thumburl") or info.get("url") or "")
            key = title.casefold()
            if key in seen_titles or not licence_allowed(licence) or not direct.startswith("https://"):
                continue
            seen_titles.add(key)
            candidates.append({
                "provider": "Wikimedia Commons",
                "title": title,
                "creator": metadata_value(metadata, "Artist"),
                "source_url": str(info.get("descriptionurl") or ""),
                "direct_url": direct,
                "license": licence,
                "license_version": "",
                "license_url": metadata_value(metadata, "LicenseUrl"),
                "attribution": metadata_value(metadata, "Credit"),
                "query": query,
            })
    return candidates


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def import_speed_images() -> tuple[list[dict], list[dict]]:
    status_rows, manifest_rows = [], []
    candidates = find_speed_candidates()
    print("IShowSpeed licensed Commons candidates found: " + str(len(candidates)), flush=True)
    for number, candidate in enumerate(candidates, start=1):
        if len(manifest_rows) >= 10:
            break
        identity = "SPEED-" + str(len(manifest_rows) + 1).zfill(4)
        name = candidate["title"].replace("File:", "")
        filename, record = save_image(
            candidate,
            IMAGE_ROOT / "ishowspeed" / identity,
        )
        if not filename:
            status_rows.append({
                "id": identity,
                "name": name,
                "status": record.get("status", "FAILED"),
                "commons_file_title": candidate["title"],
            })
            continue
        index_row = {
            "id": identity,
            "name": name,
            "description": "Licensed IShowSpeed photo/reaction asset; use as an animated reaction overlay.",
            "search_query": "IShowSpeed reaction image " + name,
            "commons_file_title": candidate["title"],
            "source_page": candidate["source_url"],
            "license": candidate["license"],
            "creator": candidate["creator"],
            "file_path": filename,
            "status": "IMPORTED",
        }
        status_rows.append(index_row)
        record.update({
            "reference_id": identity,
            "reference_name": name,
            "category": "ishowspeed",
            "index_file": "ishowspeed_meme_index.csv",
        })
        manifest_rows.append(record)
        print("Imported IShowSpeed asset " + identity + ": " + filename, flush=True)

    return status_rows, manifest_rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    IMAGE_ROOT.mkdir(parents=True, exist_ok=True)
    references = read_all_indexes()
    print(
        "Unique meme references queued for image search: " + str(len(references)),
        flush=True,
    )

    statuses = []
    manifest = []
    with ThreadPoolExecutor(max_workers=max(2, args.workers)) as executor:
        futures = [executor.submit(import_reference, ref) for ref in references]
        total = len(futures)
        for completed, future in enumerate(as_completed(futures), start=1):
            status, record = future.result()
            statuses.append(status)
            if record:
                manifest.append(record)
            if completed % 20 == 0 or completed == total:
                imported = sum(1 for item in statuses if item.get("status") == "IMPORTED")
                print(
                    "Progress " + str(completed) + "/" + str(total)
                    + " references; " + str(imported) + " images imported.",
                    flush=True,
                )

    speed_statuses, speed_manifest = import_speed_images()
    statuses.extend(speed_statuses)
    manifest.extend(speed_manifest)

    write_csv(MEMES / "image_import_status.csv", statuses)
    write_csv(MEMES / "image_import_manifest.csv", manifest)
    speed_fields = [
        "id", "name", "description", "search_query", "commons_file_title",
        "source_page", "license", "creator", "file_path", "status",
    ]
    write_csv(MEMES / "ishowspeed_meme_index.csv", [
        {key: row.get(key, "") for key in speed_fields}
        for row in speed_statuses if row.get("status") == "IMPORTED"
    ])

    counts_by_index = {}
    for status in statuses:
        key = status.get("index_file", "ishowspeed_meme_index.csv")
        counts_by_index.setdefault(key, {"imported": 0, "not_imported": 0})
        if status.get("status") == "IMPORTED":
            counts_by_index[key]["imported"] += 1
        else:
            counts_by_index[key]["not_imported"] += 1

    stats = {
        "total_unique_meme_references": len(references),
        "ishowspeed_images_imported": len(speed_manifest),
        "total_images_imported": len(manifest),
        "references_without_an_imported_image": len(statuses) - len(manifest),
        "images_by_index": counts_by_index,
        "sources_used": sorted({row.get("provider", "") for row in manifest}),
        "image_directory": "assets/memes/images/",
        "licence_policy": "Only CC0/public domain, CC BY and CC BY-SA media are imported. All source URLs, creators and licence fields are preserved in image_import_manifest.csv.",
    }
    (MEMES / "image_import_stats.json").write_text(
        json.dumps(stats, indent=2), encoding="utf-8"
    )
    (IMAGE_ROOT / "README.md").write_text(
        "# Actual meme image files\n\n"
        "This directory contains downloaded image files, not search descriptions. "
        "General meme and SpongeBob image files are stored in the directory root; "
        "IShowSpeed photo/reaction assets are stored in the ishowspeed subfolder. "
        "The source page, creator, licence, attribution, image hash and local path "
        "for each imported file are recorded in image_import_manifest.csv one level up. "
        "References that did not have a relevant image with a compatible declared "
        "licence are listed in image_import_status.csv. Only CC0/public-domain, "
        "CC BY and CC BY-SA images are imported.\n",
        encoding="utf-8",
    )
    print(json.dumps(stats, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
