"""Daily pipeline: research -> script -> video -> upload -> track."""
import argparse, datetime as dt, json, os, re, urllib.request
import youtube

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "docs", "data.json")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)

def save(path, obj):
    with open(path, "w", encoding="utf-8") as f: json.dump(obj, f, indent=1, ensure_ascii=False)

def now(): return dt.datetime.now(IST).isoformat(timespec="seconds")

def research(cfg, tok, data):
    """Pick a niche. With YouTube access, score niches by views of this week's top Shorts."""
    used = [v.get("niche") for v in data["videos"]][-3:]
    choices = [n for n in cfg["niches"] if n not in used] or cfg["niches"]
    if not tok:
        return choices[0], "Rotated through the niche list (no YouTube access yet)"
    scores = {}
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for n in choices:
        hits = youtube.get(tok, "search", part="id", q=n + " shorts", type="video", videoDuration="short",
                           order="viewCount", publishedAfter=after, maxResults=10)["items"]
        ids = ",".join(h["id"]["videoId"] for h in hits)
        vids = youtube.get(tok, "videos", part="statistics", id=ids)["items"] if ids else []
        scores[n] = sum(int(v["statistics"].get("viewCount", 0)) for v in vids)
    best = max(scores, key=scores.get)
    return best, f"Top Shorts this week for '{best}' had {scores[best]:,} views, highest of {len(scores)} niches"

def claude(model, prompt):
    req = urllib.request.Request("https://api.anthropic.com/v1/messages",
        data=json.dumps({"model": model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r: res = json.load(r)
    text = "".join(b.get("text", "") for b in res["content"])
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))

def write_script(cfg, niche, data):
    used_titles = [v["title"] for v in data["videos"]][-60:]
    if os.environ.get("ANTHROPIC_API_KEY"):
        s = claude(cfg["claude_model"], f"""Write a 25-30 second YouTube Short about {niche} for a global audience.
Return only JSON: {{"title": str, "hook": str, "facts": [[BIG_LABEL, sentence], x3]}}
BIG_LABEL is at most 12 characters. Each sentence is at most 14 words. Title at most 70 characters.
Only well-established, checkable facts. Do not repeat these earlier videos: {used_titles}""")
        check = claude(cfg["claude_model"], "Fact-check strictly. Return only JSON {\"ok\": bool, \"why\": str}. "
                       "ok is false if any claim is false, disputed or misleading: " + json.dumps(s["facts"]))
        if not check["ok"]: raise RuntimeError("Fact check rejected the script: " + check["why"])
        return s, "Written and fact-checked by Claude"
    bank = load(os.path.join(ROOT, "pipeline", "factbank.json"))
    done = {v.get("factId") for v in data["videos"] if v["status"] != "failed"}
    left = [b for b in bank if b["id"] not in done]
    if not left:
        raise RuntimeError("Free fact bank is used up. Add facts to factbank.json or add ANTHROPIC_API_KEY.")
    s = next((b for b in left if b["niche"] == niche), left[0])
    return s, "Taken from the built-in fact bank (free mode)"

def publish_time(hhmm, taken):
    h, m = map(int, hhmm.split(":"))
    t = dt.datetime.now(IST).replace(hour=h, minute=m, second=0, microsecond=0)
    while t < dt.datetime.now(IST) + dt.timedelta(minutes=30) or t.isoformat() in taken:
        t += dt.timedelta(days=1)
    return t

def make_one(cfg, data, tok, slot, args):
    from render import render
    vid = "short-" + dt.datetime.now(IST).strftime("%Y%m%d-%H%M%S")
    rec = {"id": vid, "title": "(in progress)", "created": now(), "status": "failed", "steps": []}
    def step(name, detail, ok=True): rec["steps"].append({"name": name, "detail": detail, "ok": ok, "at": now()})
    stage = "Niche research"
    try:
        niche, why = research(cfg, tok, data); rec["niche"] = niche; step(stage, why)
        stage = "Script"
        s, how = write_script(cfg, niche, data)
        rec.update(title=s["title"], niche=s.get("niche", niche), factId=s.get("id"),
                   facts=[f[1] for f in s["facts"]]); step(stage, how)
        stage = "Video"
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, vid + ".mp4")
        rec["seconds"] = render(s, path, cfg["voice"], args.models)
        rec["file"] = "videos/" + vid + ".mp4"; rec["status"] = "ready"
        step(stage, f"{rec['seconds']} s vertical video with Kokoro voiceover and captions")
        stage = "Upload"
        if not tok:
            step(stage, "Skipped: YouTube secrets are not set up yet", ok=False); return rec
        desc = s["facts"][0][1] + "\nWhich one surprised you?\n\n#shorts #facts"
        status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                  "containsSyntheticMedia": bool(cfg["altered_content_label"])}
        if cfg["auto_publish"]:
            times = cfg["publish_times_ist"]
            at = publish_time(times[slot % len(times)], {v.get("publishAt") for v in data["videos"]})
            status["publishAt"] = at.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            rec["publishAt"] = at.isoformat()
        rec["youtubeId"] = youtube.upload(tok, path, {"title": s["title"][:100], "description": desc,
            "categoryId": "27", "tags": ["facts", "shorts", rec["niche"]]}, status)
        rec["status"] = "scheduled" if cfg["auto_publish"] else "uploaded-private"
        step(stage, "Scheduled on YouTube" if cfg["auto_publish"] else "Uploaded as private, for your review")
        os.remove(path); rec.pop("file")   # keeps the repository small
    except Exception as e:
        step(stage, str(e)[:300], ok=False)
    return rec

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--count", type=int); p.add_argument("--models", default=os.path.join(ROOT, "models"))
    p.add_argument("--out", default=os.path.join(ROOT, "docs", "videos")); p.add_argument("--data", default=DATA)
    args = p.parse_args()
    cfg, data = load(os.path.join(ROOT, "config.json")), load(args.data)
    run = {"startedAt": now(), "made": 0, "failed": 0, "note": ""}
    tok = None
    if youtube.configured():
        try: tok = youtube.token()
        except Exception as e: run["note"] = "YouTube sign-in failed: " + str(e)[:200]
    count = args.count
    if count is None:   # scheduled run: make nothing until YouTube is connected
        count = cfg["videos_per_day"] if tok else 0
        if not tok and not run["note"]: run["note"] = "Waiting for YouTube setup; no videos made"
    for slot in range(count):
        rec = make_one(cfg, data, tok, slot, args)
        data["videos"].append(rec)
        run["made" if rec["status"] != "failed" else "failed"] += 1
        save(args.data, data)
    if tok:
        try: data["channel"] = {"asOf": now(), "videos": youtube.channel_videos(tok)}
        except Exception as e: run["note"] = "Could not read view counts: " + str(e)[:200]
    data["runs"] = (data["runs"] + [run])[-60:]
    for old in [v for v in data["videos"] if v.get("file")][:-20]:   # keep the newest 20 files
        f = os.path.join(args.out, os.path.basename(old.pop("file")))
        if os.path.exists(f): os.remove(f)
    data["setup"] = {"youtube": bool(tok), "claude": bool(os.environ.get("ANTHROPIC_API_KEY")),
                     "autoPublish": cfg["auto_publish"]}
    save(args.data, data)
    if run["failed"]: raise SystemExit("Some videos failed; see docs/data.json")

if __name__ == "__main__": main()
