#!/usr/bin/env python3
"""Build a rights-labelled meme image archive plus a separate MCU discovery index.

Downloads only image results returned by Openverse and Wikimedia Commons with
explicit licence metadata. MCU film/TV footage is NOT downloaded: this creates
a searchable reference index (including YARN/GIPHY search links) for manual
rights review. Fair use is a legal determination, not a blanket download licence.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus
import requests

OPENVERSE = "https://api.openverse.org/v1/images/"
COMMONS = "https://commons.wikimedia.org/w/api.php"
UA = "3D-Docs-MemeArchive/1.0 (research and personal media catalog)"
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa", "by-nc", "by-nc-sa", "by-nd", "by-nc-nd"}
MAX_DOWNLOAD_BYTES = 30 * 1024 * 1024
PAGE_SIZE = 50
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA})

MEME_SEEDS = [
"internet meme","meme template","reaction meme","reaction image","confused meme",
"confused math lady meme","Nazaré Confusa meme","confused Nick Young meme",
"suspicious dog meme","side eye dog meme","black man laptop meme",
"man explaining computer meme","white man explaining to black man at laptop meme",
"distracted boyfriend meme","drake hotline bling meme","woman yelling at cat meme",
"this is fine dog meme","Doge meme","Grumpy Cat meme","Bad Luck Brian meme",
"Success Kid meme","Hide the Pain Harold meme","Roll Safe meme","expanding brain meme",
"change my mind meme","two buttons meme","blinking white guy meme","surprised Pikachu meme",
"mocking SpongeBob meme","Crying Michael Jordan meme","Disaster Girl meme",
"overly attached girlfriend meme","Ancient Aliens meme","Philosoraptor meme",
"one does not simply meme","Kermit tea meme","Arthur fist meme","is this a pigeon meme",
"galaxy brain meme","SpongeBob Imma Head Out meme","Leonardo DiCaprio cheers meme",
"hard to swallow pills meme","epic handshake meme","always has been meme",
"Among Us emergency meeting meme","Gru plan meme","trade offer meme",
"swole doge cheems meme","bonk doge meme","coffin dance meme","stonks meme",
"not stonks meme","woman pointing meme","laughing Leo meme","confused Travolta meme",
"awkward penguin meme","crying laughing reaction meme","facepalm meme",
"facepalm Picard meme","Michael Scott reaction meme","Dwight Schrute meme",
"Jim Halpert camera meme","office reaction meme","Parks and Recreation meme",
"Community reaction meme","Brooklyn Nine-Nine meme","The Simpsons meme template",
"Futurama meme","Shrek meme","SpongeBob meme template","minion meme",
"cat reaction meme","dog reaction meme","animal reaction meme","skeleton waiting meme",
"skeleton dancing meme","NPC meme","woman calculating meme","math equations confusion meme",
"thinking meme","confused person reaction meme","suspicious look reaction meme",
"side eye reaction image","guy pointing at laptop meme","two men looking at computer meme",
"explaining something at computer meme","man at computer confused meme",
"black guy at computer reaction meme","guy in office explaining meme",
"technology confusion meme","surprised reaction image","angry reaction image",
"sad reaction image","happy reaction image","disbelief reaction meme",
"awkward reaction meme","awkward smile meme","skeptical dog photo",
"suspicious looking dog","side eye animal photo","funny reaction face",
"classic internet meme image","viral meme template","caption meme template",
"four panel meme","comic reaction meme","before and after meme",
"expectation vs reality meme","starter pack meme","me and the boys meme",
"nobody meme","nobody absolutely nobody meme","POV meme","when you meme",
"how it started how it is going meme",
"modern problems require modern solutions meme","woman yelling at cat template",
"Drake meme template","Distracted Boyfriend template","Nazaré math meme template",
"Nick Young question marks template","Doge reaction template","suspicious dog reaction template",
"funny dog side eye","skeptical dog looking sideways","math lady reaction image",
"confused woman mathematics meme","man explaining to another man at computer meme",
"black man sitting at computer with white man explaining meme"
]

KNOWN_MEMES = [
("Nazaré Confusa / confused math lady","woman overlaid with equations; math confusion"),
("Confused Nick Young","basketball player reaction with question marks"),
("Suspicious dog / side-eye dog","dog looking sideways with a doubtful expression"),
("Laptop explanation meme (user-described)","black man at laptop with white man explaining/pointing"),
("Distracted Boyfriend","three-person street photograph meme"),
("Drake Hotline Bling","two-panel approval/disapproval reaction"),
("Woman Yelling at a Cat","two-panel shouting woman and seated cat"),
("This Is Fine","cartoon dog in a burning room"),("Doge","Shiba Inu dog reaction meme"),
("Grumpy Cat","frowning cat reaction"),("Bad Luck Brian","school portrait with unlucky captions"),
("Success Kid","small child fist-pump photograph"),
("Hide the Pain Harold","man smiling through discomfort"),
("Roll Safe","man tapping his temple"),
("Expanding Brain","four-stage brain comparison"),
("Change My Mind","man seated behind a sign"),
("Two Buttons","sweating character choosing between buttons"),
("Blinking White Guy","man blinking in surprise"),
("Surprised Pikachu","surprised animated character reaction"),
("Mocking SpongeBob","alternating-case mocking caption"),
("Crying Michael Jordan","basketball player crying face"),
("Disaster Girl","girl smiling with fire in the background"),
("Overly Attached Girlfriend","wide-eyed selfie reaction"),
("Ancient Aliens","pundit gesturing with a question"),
("Philosoraptor","dinosaur asking philosophical questions"),
("One Does Not Simply","fantasy character reaction"),("Kermit Sipping Tea","frog sipping tea"),
("Arthur Fist","cartoon clenched fist"),("Is This a Pigeon?","character misidentifying a butterfly"),
("Galaxy Brain","ascending brain comparison"),("Leonardo DiCaprio Cheers","actor raising a glass"),
("Hard to Swallow Pills","pill-shaped advice meme"),("Epic Handshake","two muscular arms clasping"),
("Always Has Been","two astronauts in space"),("Among Us Emergency Meeting","game meeting reaction"),
("Gru's Plan","four-panel presentation board"),("Trade Offer","one person offers and receives"),
("Swole Doge vs Cheems","two dog comparison"),("Stonks","stock-market meme character")
]

MCU_TITLES = [
"Iron Man","The Incredible Hulk","Iron Man 2","Thor","Captain America The First Avenger",
"The Avengers","Iron Man 3","Thor The Dark World","Captain America The Winter Soldier",
"Guardians of the Galaxy","Avengers Age of Ultron","Ant-Man","Captain America Civil War",
"Doctor Strange","Guardians of the Galaxy Vol 2","Spider-Man Homecoming","Thor Ragnarok",
"Black Panther","Avengers Infinity War","Ant-Man and the Wasp","Captain Marvel",
"Avengers Endgame","Spider-Man Far From Home","WandaVision","The Falcon and the Winter Soldier",
"Loki","Black Widow","What If","Shang-Chi","Eternals","Hawkeye","Spider-Man No Way Home",
"Moon Knight","Doctor Strange in the Multiverse of Madness","Ms Marvel","Thor Love and Thunder",
"She-Hulk","Black Panther Wakanda Forever","The Guardians of the Galaxy Holiday Special",
"Ant-Man and the Wasp Quantumania","Secret Invasion","The Marvels","Echo",
"Deadpool and Wolverine","Agatha All Along","Captain America Brave New World","Thunderbolts",
"The Fantastic Four First Steps"
]
MCU_CHARACTERS = [
"Tony Stark","Steve Rogers","Thor","Bruce Banner","Natasha Romanoff","Clint Barton",
"Peter Parker","Doctor Strange","Wanda Maximoff","Loki","Thanos","Rocket Raccoon",
"Groot","Drax","Gamora","Nick Fury","Sam Wilson","Bucky Barnes","Scott Lang",
"Hope van Dyne","T'Challa","Shuri","Peter Quill","Mantis","Nebula","Carol Danvers",
"Yelena Belova","Daredevil","Deadpool","Wolverine","Agatha Harkness","America Chavez"
]
MCU_TERMS = [
"funny scene","iconic quote","reaction moment","meme moment","best one liner",
"angry reaction","confused reaction","shocked reaction","sarcastic line",
"explaining something","dramatic speech","argument scene","awkward moment",
"laughing scene","crying scene","surprised face","side eye reaction","pointing scene",
"epic entrance","battle quote","comedy clip","emotional scene","villain quote",
"hero speech","team moment","I am Iron Man","I love you 3000","Avengers assemble",
"I can do this all day","on your left","we have a Hulk","that's my secret","get help",
"perfectly balanced","I am inevitable","I understood that reference",
"dormammu I've come to bargain","language","he's a friend from work","what is grief",
"I am Groot","Wakanda forever","the hardest choices","earth's mightiest heroes",
"billionaire playboy philanthropist","I don't feel so good","we are groot",
"you should have gone for the head","somebody get this man a shield","whatever it takes",
"part of the journey is the end","I don't want to go","I am Mary Poppins y'all",
"flame on","I make this look good","I have been falling for 30 minutes"
]

def request_json(url: str, params: dict[str, Any], retries: int = 5) -> dict[str, Any] | None:
    for attempt in range(retries):
        try:
            r = SESSION.get(url, params=params, timeout=35)
            if r.status_code == 429:
                time.sleep(min(max(int(r.headers.get("Retry-After", "5")), 2), 60)); continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:
            if attempt == retries - 1:
                print(f"request failed: {url}: {exc}", file=sys.stderr); return None
            time.sleep(min(2 ** attempt, 20))
    return None

def rights_class(code: str) -> str:
    c = (code or "").lower().replace("creative commons ", "").replace("cc ", "")
    if "cc0" in c or "public domain" in c or c == "pdm":
        return "PUBLIC_DOMAIN_OR_CC0_VERIFY_SOURCE"
    if "by-nc" in c or "noncommercial" in c:
        return "NONCOMMERCIAL_RESTRICTION_VERIFY_SOURCE"
    if "by-nd" in c or "no derivatives" in c:
        return "NO_DERIVATIVES_RESTRICTION_VERIFY_SOURCE"
    if "by-sa" in c or "share alike" in c:
        return "CC_BY_SA_ATTRIBUTION_AND_SHAREALIKE_VERIFY_SOURCE"
    if c == "by" or c.startswith("cc by"):
        return "CC_BY_ATTRIBUTION_REQUIRED_VERIFY_SOURCE"
    return "LICENCE_UNCLEAR_MANUAL_REVIEW"

def csv_write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8"); return
    fields = list(dict.fromkeys(k for row in rows for k in row.keys()))
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def collect_openverse(seed: str, max_pages: int) -> list[dict[str, Any]]:
    rows = []
    for page in range(1, max_pages + 1):
        data = request_json(OPENVERSE, {
            "q": seed, "page": page, "page_size": PAGE_SIZE,
            "license": ",".join(sorted(ALLOWED_LICENSES)),
            "filter_dead": "true", "mature": "false"
        })
        if not data: break
        for x in data.get("results", []):
            code = (x.get("license") or "").lower()
            rows.append({
                "provider":"Openverse","provider_id":x.get("id",""),"label":seed,
                "title":x.get("title",""),"creator":x.get("creator",""),
                "creator_url":x.get("creator_url",""),"source_url":x.get("foreign_landing_url",""),
                "direct_url":x.get("url",""),"license":code,
                "license_version":x.get("license_version",""),"license_url":x.get("license_url",""),
                "attribution":x.get("attribution",""),"filetype":x.get("filetype",""),
                "filesize_reported":x.get("filesize",""),"rights_class":rights_class(code),
                "status":"CANDIDATE"
            })
        if page >= int(data.get("page_count",1)) or not data.get("results"): break
        time.sleep(0.25)
    return rows

def meta_value(meta: dict[str, Any], key: str) -> str:
    v = meta.get(key,{})
    raw = v.get("value","") if isinstance(v,dict) else v
    return re.sub(r"<[^>]+>"," ",str(raw or "")).strip()

def collect_commons(seed: str, max_pages: int) -> list[dict[str, Any]]:
    rows=[]; cont={}
    for _ in range(max_pages):
        params={"action":"query","format":"json","generator":"search","gsrsearch":seed,
            "gsrnamespace":6,"gsrlimit":50,"prop":"imageinfo",
            "iiprop":"url|extmetadata","iiurlwidth":1600}
        params.update(cont)
        data=request_json(COMMONS,params)
        if not data: break
        pages=data.get("query",{}).get("pages",{})
        for page in pages.values():
            info=(page.get("imageinfo") or [{}])[0]; meta=info.get("extmetadata") or {}
            code=meta_value(meta,"LicenseShortName") or "unknown"
            rows.append({
                "provider":"Wikimedia Commons","provider_id":str(page.get("pageid","")),
                "label":seed,"title":page.get("title",""),"creator":meta_value(meta,"Artist"),
                "creator_url":"","source_url":info.get("descriptionurl",""),
                "direct_url":info.get("thumburl") or info.get("url",""),"license":code,
                "license_version":"","license_url":meta_value(meta,"LicenseUrl"),
                "attribution":meta_value(meta,"Credit"),
                "filetype":Path(info.get("url","")).suffix.lstrip(".").lower(),
                "filesize_reported":info.get("size",""),"rights_class":rights_class(code),
                "status":"CANDIDATE"
            })
        cont=data.get("continue",{})
        if not cont: break
        time.sleep(0.2)
    return rows

def valid_image(data: bytes, content_type: str) -> str | None:
    ct=(content_type or "").lower()
    if data.startswith(b"\xff\xd8\xff"): return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"): return ".png"
    if data.startswith((b"GIF87a",b"GIF89a")): return ".gif"
    if data.startswith(b"RIFF") and data[8:12]==b"WEBP": return ".webp"
    if "image/jpeg" in ct: return ".jpg"
    if "image/png" in ct: return ".png"
    if "image/gif" in ct: return ".gif"
    if "image/webp" in ct: return ".webp"
    return None

def fetch_image(row: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    url=row.get("direct_url","")
    if not url.startswith("https://"):
        row["status"]="NO_HTTPS_DIRECT_URL"; return row
    try:
        with SESSION.get(url,stream=True,timeout=45) as r:
            r.raise_for_status(); ctype=r.headers.get("Content-Type","")
            chunks=[]; size=0
            for part in r.iter_content(1024*128):
                if not part: continue
                size+=len(part)
                if size>MAX_DOWNLOAD_BYTES:
                    row["status"]="SKIPPED_OVER_30MB"; return row
                chunks.append(part)
            payload=b"".join(chunks); ext=valid_image(payload,ctype)
            if not ext:
                row["status"]="NOT_A_SUPPORTED_IMAGE"; return row
            digest=hashlib.sha256(payload).hexdigest()
            target=out_dir/f"{digest[:20]}{ext}"
            if not target.exists(): target.write_bytes(payload)
            row.update({"file_path":str(target),"sha256":digest,
                        "size_bytes":len(payload),"status":"DOWNLOADED"})
    except Exception as exc:
        row["status"]="DOWNLOAD_FAILED"; row["error"]=str(exc)[:300]
    return row

def build_mcu_queries() -> list[dict[str,str]]:
    queries=[f"{title} Marvel MCU {term}" for title in MCU_TITLES for term in MCU_TERMS]
    queries += [f"{character} MCU Marvel {term}" for character in MCU_CHARACTERS for term in MCU_TERMS]
    seen=set(); output=[]
    for q in queries:
        if q.casefold() in seen: continue
        seen.add(q.casefold())
        output.append({
            "id":f"MCU-{len(output)+1:04d}","query":q,
            "yarn_search_url":"https://www.google.com/search?q="+quote_plus("site:yarn.co "+q),
            "giphy_search_url":"https://giphy.com/search/"+quote_plus(q).replace("+","-"),
            "record_type":"DISCOVERY_QUERY_NOT_VERIFIED_CLIP","media_file_included":"NO",
            "rights_status":"MANUAL_REVIEW_REQUIRED"
        })
        if len(output)>=1000: break
    return output

def build_review_memes() -> list[dict[str,str]]:
    rows=[]
    for name,desc in KNOWN_MEMES:
        q=name+" meme template"
        rows.append({"label":name,"visual_description":desc,
            "catalogue_status":"REFERENCE_ONLY_NOT_DOWNLOADED_UNLESS_OPENLY_LICENSED_MATCH_FOUND",
            "manual_rights_check":"YES",
            "web_search_url":"https://www.google.com/search?q="+quote_plus(q),
            "openverse_search_url":"https://openverse.org/search/image?q="+quote_plus(q)})
    return rows

def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--target",type=int,default=10000)
    ap.add_argument("--output",default="dist/meme-mcu-media-archive")
    ap.add_argument("--openverse-pages-per-seed",type=int,default=3)
    ap.add_argument("--commons-pages-per-seed",type=int,default=2)
    args=ap.parse_args()
    root=Path(args.output); image_dir=root/"meme_assets"/"images"
    image_dir.mkdir(parents=True,exist_ok=True)
    candidates_by_url={}; seeds=list(dict.fromkeys(MEME_SEEDS))
    print(f"Searching {len(seeds)} meme/reaction queries across Openverse and Wikimedia Commons.")
    for idx,seed in enumerate(seeds,1):
        print(f"[{idx}/{len(seeds)}] {seed}")
        for row in collect_openverse(seed,args.openverse_pages_per_seed):
            candidates_by_url.setdefault(row.get("direct_url") or f"ov:{row.get('provider_id')}",row)
        for row in collect_commons(seed,args.commons_pages_per_seed):
            candidates_by_url.setdefault(row.get("direct_url") or f"commons:{row.get('provider_id')}",row)
        if len(candidates_by_url)>=args.target*2: break
    candidates=list(candidates_by_url.values())
    licensed=[r for r in candidates if r.get("license") not in ("","unknown")
              and r.get("direct_url","").startswith("https://")]
    print(f"Found {len(candidates)} unique candidates; attempting up to {args.target} downloads.")
    selected=licensed[:args.target]; completed=[]
    # Keep source records with absent/unknown licence visible for manual rights review,
    # but do not download those files into the archive.
    for row in candidates:
        if row.get("license") in ("", "unknown"):
            pending=dict(row)
            pending["status"]="NOT_DOWNLOADED_NO_DECLARED_LICENSE_MANUAL_REVIEW"
            completed.append(pending)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(fetch_image,dict(row),image_dir) for row in selected]
        for future in as_completed(futures): completed.append(future.result())
    downloaded=[r for r in completed if r.get("status")=="DOWNLOADED"]
    mcu=build_mcu_queries(); review=build_review_memes()
    stats={
        "target_meme_images":args.target,"downloaded_meme_images":len(downloaded),
        "unique_meme_candidates":len(candidates),"known_meme_references":len(review),
        "mcu_discovery_queries":len(mcu),
        "downloaded_bytes":sum(int(x.get("size_bytes",0) or 0) for x in downloaded),
        "unique_providers":sorted({x.get("provider","") for x in candidates}),
        "rights_note":"Source licence metadata is preserved but not legally verified.",
        "mcu_note":"MCU discovery rows are search queries, not verified clips or downloaded footage."
    }
    csv_write(root/"meme_assets"/"meme_manifest.csv",downloaded)
    csv_write(root/"meme_assets"/"candidate_and_failed_downloads.csv",completed)
    csv_write(root/"meme_assets"/"known_meme_reference_index.csv",review)
    csv_write(root/"MCU_CLIPS_AND_MEMES"/"mcu_discovery_index_1000.csv",mcu)
    (root/"MCU_CLIPS_AND_MEMES"/"README.md").write_text(
        "# MCU clips and memes — separate reference catalogue\n\n"
        "This index contains 1,000 search/discovery queries, **not 1,000 verified clips**. "
        "Each row links to YARN-indexed search results and GIPHY search results. No MCU movie "
        "or show footage is copied into this archive. YARN availability does not grant reuse "
        "rights. Review the underlying source, platform terms, and copyright status before use. "
        "A fair-use defence depends on the particular use and jurisdiction.\n",encoding="utf-8")
    (root/"ARCHIVE_STATS.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
    (root/"README.md").write_text(
        "# Meme and MCU media archive\n\n"
        f"- Meme image files successfully downloaded: **{stats['downloaded_meme_images']}**\n"
        f"- Unique candidate records discovered: **{stats['unique_meme_candidates']}**\n"
        f"- Known meme template references for manual checking: **{stats['known_meme_references']}**\n"
        f"- MCU discovery queries: **{stats['mcu_discovery_queries']}** (queries, not verified clips)\n"
        f"- Total downloaded image bytes: **{stats['downloaded_bytes']}**\n\n"
        "Each downloaded image has a row in meme_assets/meme_manifest.csv with source, creator, "
        "licence, attribution, SHA-256 and local path. Source metadata must be checked against "
        "the original page. The MCU section is link-and-query-only; MCU footage is not bundled.\n",
        encoding="utf-8")
    archive=Path(args.output).with_suffix(".zip"); archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as zf:
        for item in root.rglob("*"):
            if item.is_file(): zf.write(item,item.relative_to(root.parent))
    print(json.dumps({**stats,"zip_path":str(archive),"zip_bytes":archive.stat().st_size},indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
