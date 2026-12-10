import os, json, sys, urllib.request, urllib.parse, re
from datetime import datetime

KEY = os.environ["YT_KEY"]
BASE = "https://www.googleapis.com/youtube/v3/"

def api(path, **params):
    params["key"] = KEY
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode()[:500])
        sys.exit(1)

ch = api("channels", part="snippet,statistics,contentDetails,brandingSettings", forHandle="@Vox")
if not ch.get("items"):
    print("No channel for @Vox")
    sys.exit(1)
c = ch["items"][0]
cid = c["id"]
uploads = c["contentDetails"]["relatedPlaylists"]["uploads"]
s, st = c["snippet"], c["statistics"]
out = {
    "channel": {"id": cid, "title": s["title"], "created": s["publishedAt"], "country": s.get("country"),
                "subs": st.get("subscriberCount"), "views": st.get("viewCount"), "videos": st.get("videoCount"),
                "description": s.get("description", "")[:400]}
}

ids = []
tok = None
while len(ids) < 200:
    kw = dict(part="contentDetails", playlistId=uploads, maxResults=50)
    if tok:
        kw["pageToken"] = tok
    pl = api("playlistItems", **kw)
    ids += [i["contentDetails"]["videoId"] for i in pl["items"]]
    tok = pl.get("nextPageToken")
    if not tok:
        break

def dur(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    h, mi, se = [int(x or 0) for x in m.groups()]
    return h*3600 + mi*60 + se

vids = []
for i in range(0, len(ids), 50):
    r = api("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i+50]))
    for v in r["items"]:
        vs = v["statistics"]
        vids.append({
            "id": v["id"], "title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"][:10],
            "secs": dur(v["contentDetails"]["duration"]),
            "views": int(vs.get("viewCount", 0)), "likes": int(vs.get("likeCount", 0)),
            "comments": int(vs.get("commentCount", 0)),
            "tags": v["snippet"].get("tags", [])[:8],
        })
out["videos"] = vids
os.makedirs(os.path.dirname(sys.argv[1]) or ".", exist_ok=True)
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
print("channel:", out["channel"]["title"], out["channel"]["subs"], "subs;", len(vids), "videos pulled")

if vids:
    avg = sum(v["views"] for v in vids) // len(vids)
    longs = [v for v in vids if v["secs"] > 180]
    shorts = [v for v in vids if v["secs"] <= 180]
    print(f"avg views: {avg:,} | long-form: {len(longs)} | short (<=3 min): {len(shorts)}")
    if longs:
        print(f"avg long-form length: {sum(v['secs'] for v in longs)/len(longs)/60:.1f} min")
    dates = sorted(v["published"] for v in vids)
    print("date range:", dates[0], "to", dates[-1])
    print("\nTop 10 by views:")
    for v in sorted(vids, key=lambda x: -x["views"])[:10]:
        print(f"{v['views']:>12,}  {v['secs']//60:>3}m  {v['published']}  {v['title']}")
    print("\n10 most recent:")
    for v in sorted(vids, key=lambda x: x["published"], reverse=True)[:10]:
        print(f"{v['views']:>12,}  {v['secs']//60:>3}m  {v['published']}  {v['title']}")
