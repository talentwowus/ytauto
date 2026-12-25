"""Small YouTube Data API client (standard library only)."""
import json, os, urllib.parse, urllib.request

API = "https://www.googleapis.com/youtube/v3/"

def configured():
    return all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))

def token():
    body = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", body, timeout=60) as r:
        return json.load(r)["access_token"]

def get(tok, path, **params):
    req = urllib.request.Request(API + path + "?" + urllib.parse.urlencode(params),
                                 headers={"Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)

def upload(tok, path, snippet, status):
    meta = json.dumps({"snippet": snippet, "status": status}).encode()
    size = os.path.getsize(path)
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=meta, headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json",
                            "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    with urllib.request.urlopen(req, timeout=60) as r: url = r.headers["Location"]
    with open(path, "rb") as f:
        put = urllib.request.Request(url, data=f.read(), method="PUT", headers={"Content-Type": "video/mp4"})
    with urllib.request.urlopen(put, timeout=600) as r: return json.load(r)["id"]

def channel_videos(tok, limit=50):
    ch = get(tok, "channels", part="contentDetails", mine="true")["items"][0]
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = get(tok, "playlistItems", part="contentDetails", playlistId=pl, maxResults=limit)["items"]
    ids = ",".join(i["contentDetails"]["videoId"] for i in items)
    out = []
    for v in get(tok, "videos", part="snippet,statistics,status", id=ids)["items"]:
        s = v.get("statistics", {})
        if v["status"]["privacyStatus"] != "public": continue   # the website is public
        out.append({"videoId": v["id"], "title": v["snippet"]["title"], "publishedAt": v["snippet"]["publishedAt"],
                    "viewCount": int(s.get("viewCount", 0)), "likeCount": int(s.get("likeCount", 0))})
    return out
