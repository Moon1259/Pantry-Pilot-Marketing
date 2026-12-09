"""Build the GitHub Pages site: landing page, blog posts, press kit, RSS feed, sitemap."""
import html
import json
import re
from datetime import datetime, timezone
from email.utils import format_datetime

from common import CONFIG, QUEUE_DIR, SITE_DIR, site_base, utm_link

APP = CONFIG["app"]

def page(title, body, desc=""):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="google-site-verification" content="g_7s25ayruhmJFjbXW13iRd1IQDwiZImPnu5fDTJ_NQ" />
<title>{html.escape(title)}</title><meta name="description" content="{html.escape(desc or APP['tagline'])}">
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem;line-height:1.6;color:#1a1a1a}}
a.btn{{display:inline-block;background:#2e7d32;color:#fff;padding:.7rem 1.2rem;border-radius:8px;text-decoration:none}}
nav a{{margin-right:1rem}}</style></head><body>
<nav><a href="index.html">Home</a><a href="blog.html">Tips</a><a href="press.html">Press</a><a href="feed.xml">RSS</a></nav>
{body}
<footer><hr><p><a href="{html.escape(APP['privacy_url'])}">Privacy policy</a> - Contact: {html.escape(APP['support_email'])}</p></footer>
</body></html>"""

def md_to_html(md):
    out = []
    for line in md.splitlines():
        if line.startswith("## "):
            out.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("- "):
            out.append(f"<li>{html.escape(line[2:])}</li>")
        elif line.strip():
            t = html.escape(line)
            t = re.sub(r"\[(.+?)\]\((.+?)\)", lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', t)
            out.append(f"<p>{t}</p>")
    return "\n".join(out)

def main():
    SITE_DIR.mkdir(exist_ok=True)
    base = site_base()
    play = utm_link("site", "owned", "landing")
    feats = "".join(f"<li>{html.escape(f)}</li>" for f in APP["features"])
    (SITE_DIR / "index.html").write_text(page(CONFIG["site"]["title"], f"""
<h1>{html.escape(APP['name'])}</h1><p>{html.escape(APP['tagline'])}</p>
<p><a class="btn" href="{html.escape(play)}">Get it on Google Play</a></p>
<h2>What it does</h2><ul>{feats}</ul>
<p>{html.escape(APP['waste_claim'])}</p>"""), encoding="utf-8")

    posts = []
    for f in sorted(QUEUE_DIR.glob("*-site.json")):
        item = json.loads(f.read_text(encoding="utf-8"))
        slug = f"post-{item['topic_id']}.html"
        link_md = item["long_md"]
        (SITE_DIR / slug).write_text(page(item["title"], md_to_html(link_md)), encoding="utf-8")
        posts.append((item, slug))

    items = "".join(f'<li><a href="{s}">{html.escape(i["title"])}</a></li>' for i, s in posts)
    (SITE_DIR / "blog.html").write_text(page("Tips", f"<h1>Food-saving tips</h1><ul>{items}</ul>"), encoding="utf-8")

    (SITE_DIR / "press.html").write_text(page("Press kit", f"""
<h1>Press kit</h1><p><b>App:</b> {html.escape(APP['name'])}<br><b>Developer:</b> {html.escape(APP['developer'])}<br>
<b>Category:</b> {APP['category']}<br><b>Contact:</b> {html.escape(APP['support_email'])}</p>
<p><a href="{html.escape(utm_link('press','owned'))}">Google Play listing</a></p><h2>Key features</h2><ul>{feats}</ul>"""), encoding="utf-8")

    rss_items = "".join(
        f"<item><title>{html.escape(i['title'])}</title><link>{base}/{s}</link>"
        f"<pubDate>{format_datetime(datetime.fromisoformat(i['created']))}</pubDate>"
        f"<description>{html.escape(i['short'])}</description></item>" for i, s in posts)
    (SITE_DIR / "feed.xml").write_text(
        f'<?xml version="1.0"?><rss version="2.0"><channel><title>{html.escape(APP["name"])}</title>'
        f"<link>{base}/</link><description>{html.escape(APP['tagline'])}</description>{rss_items}</channel></rss>",
        encoding="utf-8")

    urls = ["index.html", "blog.html", "press.html"] + [s for _, s in posts]
    (SITE_DIR / "sitemap.xml").write_text(
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{base}/{u}</loc></url>" for u in urls) + "</urlset>", encoding="utf-8")
    (SITE_DIR / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    print(f"site built: {len(posts)} posts")

if __name__ == "__main__":
    main()
