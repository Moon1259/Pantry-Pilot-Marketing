"""Rotating manual task list.

Each run assigns the next few manual destinations (priority first, then longest-unassigned,
respecting each destination's cadence) so that all manual destinations get covered in a cycle.
Output: reports/TODAY.md (+ optional Telegram message to YOUR chat and a GitHub issue via workflow).
Facebook, X and LinkedIn are excluded.
"""
import json
import os
import urllib.request
from datetime import datetime, timezone

from common import CONFIG, QUEUE_DIR, ROOT, load_destinations, load_state, save_state, utm_link, now_iso

APP = CONFIG["app"]
EXCLUDED = [e.lower() for e in CONFIG["publishing"].get("excluded_platforms", [])]
PER_RUN = CONFIG["publishing"].get("manual_tasks_per_run", 5)
PRIO = {"high": 0, "medium": 1, "low": 2}


def cadence_days(c):
    c = c.lower()
    if "once" in c or "optional" in c:
        return None                      # one time only
    if "daily" in c or "4x" in c or "3x" in c:
        return 3
    if "weekly" in c:
        return 7
    if "monthly" in c:
        return 30
    return 14                            # tips only / occasional


def days_since(iso):
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).days


def excluded(d):
    blob = f"{d['name']} {d['url']}".lower()
    return any(e in blob.split() or f"{e}.com" in blob for e in EXCLUDED)


def due(d, assigned):
    last = assigned.get(d["id"])
    cd = cadence_days(d["cadence"])
    if last is None:
        return True
    return cd is not None and days_since(last) >= cd


def tailored_text(d, item, link=""):
    if d["category"] == "community":
        return f"(no link, share the tip) {item['title']}: {item.get('tip', '')}".strip()
    if d["category"] == "outreach":
        return (f"Hi, I'm {APP['developer']}. I built {APP['short_name']}, a free {APP['category'].lower()} app that tracks "
                f"pantry expiry dates and grocery lists. Happy to share a free copy or a quick tip for your audience. "
                f"{utm_link('outreach', 'outreach')}")
    if d["category"] == "owned":
        return "(setup task, no post text needed. Follow the rules above.)"
    return item["short"].replace(item.get("link", ""), link) if item.get("link") else item["short"]


def main():
    state = load_state()
    assigned = state.setdefault("manual_assigned", {})
    dests = [d for d in load_destinations() if d["mode"] == "manual" and not excluded(d)]
    todo = [d for d in dests if due(d, assigned)]
    todo.sort(key=lambda d: (PRIO.get(d["priority"], 3), assigned.get(d["id"], ""), int(d["id"])))
    batch = todo[:PER_RUN]

    items = sorted(QUEUE_DIR.glob("*-manual.json"))
    item = json.loads(items[-1].read_text(encoding="utf-8")) if items else {"title": APP["name"], "short": APP["tagline"], "tip": ""}

    lines = [f"# Manual tasks for this run ({now_iso()[:16]} UTC)", "",
             f"{len(batch)} of {len(todo)} due manual destinations. Tick them off in 5-10 minutes total. "
             "Community spaces: share the tip, not a sales pitch, and follow their rules.", ""]
    for d in batch:
        src = "".join(ch if ch.isalnum() else "_" for ch in d["name"].lower())[:24]
        link = utm_link(src, d["category"], content=item.get("topic_id", ""))
        lines += [f"## {d['name']} ({d['priority']})", f"- Open: {d['url']}", f"- Rules: {d['rules_note']}",
                  f"- Tracked link: `{link}`",
                  "- Text:", "", "```", tailored_text(d, item, link), "```", ""]
        assigned[d["id"]] = now_iso()
    if not batch:
        lines.append("Nothing due right now. All manual destinations are up to date.")
    (ROOT / "reports").mkdir(exist_ok=True)
    text = "\n".join(lines) + "\n"
    (ROOT / "reports" / "TODAY.md").write_text(text, encoding="utf-8")
    save_state(state)
    print(f"manual tasks assigned: {len(batch)} (due total {len(todo)}, manual plan {len(dests)})")

    # Optional: notify YOUR own Telegram chat (free). Never posts to a public place.
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_OWNER_CHAT_ID")
    if tok and chat and batch and os.getenv("DRY_RUN", "true").lower() == "false":
        body = json.dumps({"chat_id": chat, "text": "Pantry Pilot manual tasks: " + ", ".join(d["name"] for d in batch)
                           + "\nFull list: the latest 'Manual tasks' issue in your repo."}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=30)
        except Exception as e:
            print(f"telegram notify failed: {e}")


if __name__ == "__main__":
    main()
