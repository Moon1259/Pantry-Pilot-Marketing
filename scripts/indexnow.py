"""Ping IndexNow (Bing, Yandex and others; free) with the site's URLs. Needs repo variable INDEXNOW_KEY (any 16+ char hex string).

The key file is written into site/ so it is deployed with the site.
Run after build_site.py. On the very first run the key file is not live yet, so the ping may be rejected; it works from the next deploy.
"""
import json
import os
import re
import urllib.request
from urllib.parse import urlparse

from common import SITE_DIR, is_dry_run, site_base


def main():
    key, base = os.getenv("INDEXNOW_KEY"), site_base()
    if not (key and base):
        print("indexnow: skipped (set INDEXNOW_KEY and SITE_BASE_URL)")
        return
    (SITE_DIR / f"{key}.txt").write_text(key, encoding="utf-8")
    urls = re.findall(r"<loc>(.+?)</loc>", (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8"))
    if is_dry_run():
        print(f"[dry-run] would ping IndexNow with {len(urls)} urls")
        return
    body = json.dumps({"host": urlparse(base).netloc, "key": key, "keyLocation": f"{base}/{key}.txt", "urlList": urls}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, headers={"Content-Type": "application/json"})
    try:
        print("indexnow status", urllib.request.urlopen(req, timeout=30).status)
    except Exception as e:
        print(f"indexnow failed: {e}")


if __name__ == "__main__":
    main()
