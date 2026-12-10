"""Publish queued posts to channels that have an official API and an account you own.

Channels without credentials are skipped. DRY_RUN (default true) only prints.
Nothing here posts to communities, groups or other people's spaces.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

from common import CONFIG, QUEUE_DIR, is_dry_run, load_state, save_state, now_iso

DRY = is_dry_run()
MAX_POSTS = CONFIG["publishing"]["max_auto_posts_per_run"]
MIN_HOURS = CONFIG["publishing"]["min_hours_between_posts_same_channel"]

def http(url, data=None, headers=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    h = {"Content-Type": "application/json", "User-Agent": "Pantry-Pilot-Marketing/1.0 (https://moon1259.github.io/Pantry-Pilot-Marketing/)", **(headers or {})}
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            if not raw:
                return {}
            try:
                return json.loads(raw)
            except Exception:
                raise Exception(f"Invalid JSON response: {raw[:200]!r}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            err = json.loads(raw) if raw else {}
            raise Exception(f"HTTP {e.code}: {err}")
        except Exception as ex:
            if "HTTP" in str(ex):
                raise ex
            raise Exception(f"HTTP {e.code}: {raw[:300]!r}")

def post_bluesky(item):
    handle, pw = os.getenv("BLUESKY_HANDLE"), os.getenv("BLUESKY_APP_PASSWORD")
    if not (handle and pw):
        return None
    s = http("https://bsky.social/xrpc/com.atproto.server.createSession", {"identifier": handle, "password": pw})
    text = item["short"]
    if len(text) > 300:
        text = text[:297] + "..."
    link = item["link"]
    record = {"$type": "app.bsky.feed.post", "text": text, "createdAt": now_iso()}
    idx = text.find(link)
    if idx >= 0:
        b = text.encode()
        start = len(text[:idx].encode())
        record["facets"] = [{
            "index": {"byteStart": start, "byteEnd": start + len(link.encode())},
            "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link}],
        }]
    return http("https://bsky.social/xrpc/com.atproto.repo.createRecord",
                {"repo": s["did"], "collection": "app.bsky.feed.post", "record": record},
                {"Authorization": f"Bearer {s['accessJwt']}"})

def post_mastodon(item):
    inst, tok = os.getenv("MASTODON_INSTANCE"), os.getenv("MASTODON_TOKEN")
    if not (inst and tok):
        return None
    inst = inst.replace("https://", "").replace("http://", "").rstrip("/")
    return http(f"https://{inst}/api/v1/statuses",
                {"status": f"{item['short']}\n\n{item['hashtags']}", "visibility": "public"},
                {"Authorization": f"Bearer {tok}"})

def post_telegram(item):
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHANNEL")
    if not (tok and chat):
        return None
    return http(f"https://api.telegram.org/bot{tok}/sendMessage", {"chat_id": chat, "text": item["short"]})

def post_discord(item):
    hook = os.getenv("DISCORD_WEBHOOK_URL")
    if not hook:
        return None
    return http(hook, {"content": item["short"]})

def post_devto(item):
    key = os.getenv("DEVTO_API_KEY")
    if not key:
        return None
    article = {"article": {"title": item["title"], "body_markdown": item["long_md"],
                           "published": True, "tags": ["android", "productivity", "foodwaste"]}}
    return http("https://dev.to/api/articles", article, {"api-key": key})

def post_hashnode(item):
    tok, pub = os.getenv("HASHNODE_TOKEN"), os.getenv("HASHNODE_PUBLICATION_ID")
    if not (tok and pub):
        return None
    tok = tok.strip()
    pub = pub.strip()
    q = "mutation($i: PublishPostInput!){publishPost(input:$i){post{url}}}"
    v = {"i": {"title": item["title"], "contentMarkdown": item["long_md"], "publicationId": pub, "tags": [{"slug": "productivity"}, {"slug": "food"}, {"slug": "android"}]}}
    headers = {"Authorization": f"Bearer {tok}", "Accept": "application/json"}
    payload = {"query": q, "variables": v}
    last_err = None
    for url in ["https://gql.hashnode.com/", "https://api.hashnode.com/"]:
        try:
            res = http(url, payload, headers, method="POST")
        except Exception as e:
            last_err = e
            continue
        if isinstance(res, dict) and res.get("errors"):
            raise Exception(f"Hashnode GraphQL error: {res['errors']}")
        if isinstance(res, dict) and not res.get("data", {}).get("publishPost"):
            raise Exception(f"Hashnode no post returned: {res}")
        return res
    raise last_err if last_err else Exception("Hashnode failed")

def post_blogger(item):
    webapp = os.getenv("BLOGGER_WEBAPP_URL")
    if not webapp:
        return None
    html = item["long_md"].replace("\n\n", "</p><p>").replace("\n", "<br>")
    html = f"<p>{html}</p><p><a href='{item['link']}'>Get Pantry Pilot on Google Play</a></p>"
    return http(webapp.strip(), {"secret": "pantry123", "title": item["title"], "content": html}, method="POST")


HANDLERS = {"bluesky": post_bluesky, "mastodon": post_mastodon, "telegram": post_telegram,
            "discord": post_discord, "devto": post_devto, "hashnode": post_hashnode,
            "blogger": post_blogger}


def hours_since(iso):
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 3600

def main():
    state = load_state()
    sent = 0
    for f in sorted(QUEUE_DIR.glob("*.json")):
        item = json.loads(f.read_text(encoding="utf-8"))
        ch = item["channel"]
        if item["status"] != "pending" or ch not in HANDLERS:
            continue
        if sent >= MAX_POSTS:
            break
        last = state["last_post"].get(ch)
        min_h = CONFIG["publishing"].get("channel_min_hours", {}).get(ch, MIN_HOURS)
        if last and hours_since(last) < min_h:
            print(f"skip {ch}: posted {hours_since(last):.1f}h ago (min {min_h}h)")
            f.unlink()  # drop stale pending item so the queue does not grow
            continue
        if DRY:
            print(f"[dry-run] would post to {ch}: {item['short'][:80]}...")
            continue
        try:
            res = HANDLERS[ch](item)
        except Exception as e:
            print(f"error {ch}: {e}", file=sys.stderr)
            continue
        if res is None:
            print(f"skip {ch}: no credentials set")
            continue
        item["status"] = "posted"
        item["posted_at"] = now_iso()
        f.write_text(json.dumps(item, indent=2), encoding="utf-8")
        state["last_post"][ch] = item["posted_at"]
        state["posted"].append({"channel": ch, "topic": item["topic_id"], "at": item["posted_at"]})
        sent += 1
        print(f"posted to {ch}")
    save_state(state)

if __name__ == "__main__":
    main()
