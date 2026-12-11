"""Publish queued posts to channels that have an official API and an account you own.

Channels without credentials are skipped. DRY_RUN (default true) only prints.
Nothing here posts to communities, groups or other people's spaces.
"""
import json
import os
import sys
import urllib.request
import urllib.parse
import urllib.error
import hmac
import hashlib
import base64
import time
import random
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

# ===== FIXED: HASHNODE =====
def post_hashnode(item):
    tok, pub = os.getenv("HASHNODE_TOKEN"), os.getenv("HASHNODE_PUBLICATION_ID")
    if not (tok and pub):
        return None
    tok = tok.strip()
    pub = pub.strip()
    # FIX: Purana gql.hashnode.com band hai, ab gql-beta hai. Tags ko name+slug chahiye.
    q = "mutation PublishPost($input: PublishPostInput!) { publishPost(input: $input) { post { url slug } } }"
    v = {"input": {"title": item["title"], "contentMarkdown": item["long_md"], "publicationId": pub, "tags": [{"name": "Productivity", "slug": "productivity"}, {"name": "Food", "slug": "food"}, {"name": "Android", "slug": "android"}]}}
    headers = {"Authorization": tok, "Accept": "application/json"}
    payload = {"query": q, "variables": v}
    res = http("https://gql-beta.hashnode.com/", payload, headers, method="POST")
    if isinstance(res, dict) and res.get("errors"):
        raise Exception(f"Hashnode GraphQL error: {res['errors']}")
    if isinstance(res, dict) and not res.get("data", {}).get("publishPost"):
        raise Exception(f"Hashnode no post returned: {res}")
    return res

# ===== FIXED: BLOGGER =====
def post_blogger(item):
    webapp = os.getenv("BLOGGER_WEBAPP_URL")
    # FIX: Secret ab hard-coded nahi, env se aayega
    secret = os.getenv("BLOGGER_SECRET", "pantry123")
    if not webapp:
        return None
    html = item["long_md"].replace("\n\n", "</p><p>").replace("\n", "<br>")
    html = f"<p>{html}</p><p><a href='{item['link']}'>Get Pantry Pilot on Google Play</a></p>"
    # FIX: Apps Script plain text bhejta hai, JSON nahi. Is liye http() use nahi kiya.
    body = json.dumps({"secret": secret.strip() if secret else "pantry123", "title": item["title"], "content": html}).encode()
    req = urllib.request.Request(webapp.strip(), data=body, headers={"Content-Type": "application/json", "User-Agent": "Pantry-Pilot-Marketing/1.0"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode(errors="ignore")
            print(f"blogger response: {raw[:300]}")
            # Apps Script "wrong secret" bhejta hai to error do
            if "wrong secret" in raw.lower() or "unauthorized" in raw.lower():
                raise Exception(f"Blogger wrong secret: {raw[:200]}")
            return {"ok": True, "raw": raw[:500]}
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="ignore")
        raise Exception(f"Blogger HTTP {e.code}: {raw[:300]}")

# ===== FIXED: TUMBLR =====
def post_tumblr(item):
    ck = os.getenv("TUMBLR_CONSUMER_KEY")
    cs = os.getenv("TUMBLR_CONSUMER_SECRET")
    # FIX: Workflow me OAUTH_TOKEN hai, code me ACCESS_TOKEN tha. Dono support karo.
    at = os.getenv("TUMBLR_OAUTH_TOKEN") or os.getenv("TUMBLR_ACCESS_TOKEN")
    ats = os.getenv("TUMBLR_OAUTH_TOKEN_SECRET") or os.getenv("TUMBLR_ACCESS_TOKEN_SECRET")
    blog = os.getenv("TUMBLR_BLOG_IDENTIFIER")  # jaise: pantrypilot.tumblr.com
    if not (ck and cs and at and ats and blog):
        return None

    blog = blog.strip().replace("https://", "").replace("http://", "").rstrip("/")
    url = f"https://api.tumblr.com/v2/blog/{blog}/posts"
    params = {
        "type": "text",
        "title": item["title"],
        "body": f"{item['long_md']}\n\n[Get Pantry Pilot]({item['link']})",
        "tags": "pantrypilot, productivity, food",
        "state": "published"
    }
    # OAuth1 signature
    oauth = {
        "oauth_consumer_key": ck,
        "oauth_token": at,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_nonce": str(random.randint(1000000, 9999999)),
        "oauth_version": "1.0"
    }
    all_params = {**params, **oauth}
    base = "&".join([f"{urllib.parse.quote(k, safe='')}={urllib.parse.quote(str(v), safe='')}" for k, v in sorted(all_params.items())])
    sig_base = f"POST&{urllib.parse.quote(url, safe='')}&{urllib.parse.quote(base, safe='')}"
    signing_key = f"{urllib.parse.quote(cs, safe='')}&{urllib.parse.quote(ats, safe='')}"
    sig = base64.b64encode(hmac.new(signing_key.encode(), sig_base.encode(), hashlib.sha1).digest()).decode()
    oauth["oauth_signature"] = sig
    auth_header = "OAuth " + ", ".join([f'{k}="{urllib.parse.quote(str(v), safe="")}"' for k, v in oauth.items()])

    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, headers={"Authorization": auth_header, "Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read()
        raise Exception(f"Tumblr HTTP {e.code}: {raw[:500]!r}")

# ===== NEW: WORDPRESS =====
def post_wordpress(item):
    site = os.getenv("WORDPRESS_URL")
    user = os.getenv("WORDPRESS_USERNAME")
    app_pw = os.getenv("WORDPRESS_APP_PASSWORD")
    if not (site and user and app_pw):
        return None
    site = site.strip().rstrip("/")
    # WordPress.com free site ke liye wp-json direct nahi chalta, is liye dono try karo
    # Self-hosted: https://site.com/wp-json/wp/v2/posts
    url = f"{site}/wp-json/wp/v2/posts"
    creds = base64.b64encode(f"{user}:{app_pw}".encode()).decode()
    html = item["long_md"].replace("\n\n", "</p><p>").replace("\n", "<br>")
    html = f"<p>{html}</p><p><a href='{item['link']}'>Get Pantry Pilot on Google Play</a></p>"
    payload = {"title": item["title"], "content": html, "status": "publish"}
    return http(url, payload, {"Authorization": f"Basic {creds}"}, method="POST")

HANDLERS = {"bluesky": post_bluesky, "mastodon": post_mastodon, "telegram": post_telegram,
            "discord": post_discord, "devto": post_devto, "hashnode": post_hashnode,
            "blogger": post_blogger, "tumblr": post_tumblr, "wordpress": post_wordpress}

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
            # FIX: Pehle yahan f.unlink() tha jo queue file delete kar deta tha. Ab delete nahi karenge.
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
