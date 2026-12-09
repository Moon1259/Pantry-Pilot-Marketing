"""Shared helpers for the Pantry Pilot marketing automation."""
import csv
import json
import os
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = yaml.safe_load((ROOT / "config" / "app.yml").read_text(encoding="utf-8"))
STATE_FILE = ROOT / "data" / "state" / "state.json"
QUEUE_DIR = ROOT / "content" / "queue"
SITE_DIR = ROOT / "site"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_dry_run():
    env = os.getenv("DRY_RUN")
    if env is not None:
        return env.strip().lower() not in ("false", "0", "no")
    return bool(CONFIG["publishing"].get("dry_run_default", True))


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"posted": [], "last_post": {}, "topic_cursor": 0}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_destinations():
    with open(ROOT / "data" / "destinations.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_topics():
    return json.loads((ROOT / "content" / "topics.json").read_text(encoding="utf-8"))


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def utm_link(source, medium, content="", campaign=None):
    """Play Store link with UTM parameters (shows in Play Console acquisition reports)."""
    params = {
        "id": CONFIG["app"]["package"],
        "utm_source": source,
        "utm_medium": medium,
        "utm_campaign": campaign or CONFIG["tracking"]["default_campaign"],
    }
    if content:
        params["utm_content"] = content
    return "https://play.google.com/store/apps/details?" + urllib.parse.urlencode(params)


def site_base():
    return (os.getenv("SITE_BASE_URL") or CONFIG["site"].get("base_url") or "").rstrip("/")
