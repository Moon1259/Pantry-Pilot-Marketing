
"""Generate the next post for every channel and write it to content/queue/.

AI budget is free: tries GitHub Models free tier (GITHUB_TOKEN), then falls back
to deterministic templates so the pipeline never breaks.
"""
import json
import os
import sys
import urllib.request

from common import CONFIG, QUEUE_DIR, load_state, load_topics, save_state, slugify, utm_link, now_iso

APP = CONFIG["app"]

def template_post(topic, link):
    short = f"{topic['title']}. {topic['tip']} Free on Google Play: {link}"
    tags = " ".join("#" + t for t in topic["tags"][:3])
    long_md = (
        f"# {topic['title']}\n\n"
        f"{topic['tip']}\n\n"
        f"## How {APP['short_name']} helps\n\n"
        + "\n".join(f"- {f}" for f in APP["features"][:4])
        + f"\n\n{APP['waste_claim']}\n\n"
        f"[Get {APP['short_name']} on Google Play]({link})\n"
    )
    return {"short": short, "hashtags": tags, "long_md": long_md}

def ai_post(topic, link):
    token = os.getenv("GITHUB_TOKEN")
    if not token or "github_models" not in CONFIG["ai"]["providers"]:
        return None
    cfg = CONFIG["ai"]["github_models"]
    prompt = (
        f"Write marketing copy for the Android app '{APP['name']}' ({APP['tagline']}).\n"
        f"Topic: {topic['title']}\nKey tip: {topic['tip']}\n"
        "Rules: honest, helpful, no fake reviews, no invented statistics, no emojis spam. "
        "Return JSON with keys: short (max 230 chars, no link), long_md (150-250 word blog post in markdown, "
        "no link, no title line)."
    )
    body = json.dumps({
        "model": cfg["model"],
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(
        cfg["endpoint"], data=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(json.loads(r.read())["choices"][0]["message"]["content"])
        short = data["short"].strip()
        tags = " ".join("#" + t for t in topic["tags"][:3])
        long_md = f"# {topic['title']}\n\n{data['long_md'].strip()}\n\n[Get {APP['short_name']} on Google Play]({link})\n"
        return {"short": f"{short} {link}", "hashtags": tags, "long_md": long_md}
    except Exception as e:  # network/quota/parse: fall back silently
        print(f"[ai] fallback to templates: {e}", file=sys.stderr)
        return None

def main():
    state = load_state()
    topics = load_topics()
    topic = topics[state["topic_cursor"] % len(topics)]
    state["topic_cursor"] += 1

    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    channels = {
        "bluesky": ("bluesky", "social"),
        "mastodon": ("mastodon", "social"),
        "telegram": ("telegram", "social"),
        "discord": ("discord", "social"),
        "devto": ("devto", "blog"),
        "hashnode": ("hashnode", "blog"),
        "blogger": ("blogger", "blog"),
        "tumblr": ("tumblr", "social"),
        "wordpress": ("wordpress", "blog"),
        "site": ("site", "owned"),
        "manual": ("manual", "social"),
    }
    stamp = now_iso()[:10]
    for name, (source, medium) in channels.items():
        link = utm_link(source, medium, content=topic["id"])
        post = ai_post(topic, link) or template_post(topic, link)
        item = {
            "channel": name, "topic_id": topic["id"], "title": topic["title"],
            "created": now_iso(), "link": link, "status": "pending", **post,
        }
        out = QUEUE_DIR / f"{stamp}-{slugify(topic['id'])}-{name}.json"
        out.write_text(json.dumps(item, indent=2), encoding="utf-8")
        print("queued", out.name)
    save_state(state)

if __name__ == "__main__":
    main()
