# Pantry Pilot Marketing - Setup (about 20 minutes)

## 1. Put the files in your repo

Copy this folder's contents into your existing GitHub repository (keep `.github/workflows/`). Commit and push to `main`.

Never share your GitHub password. Everything below uses repo secrets and tokens you control.

## 2. Repo settings

**Settings > Actions > General > Workflow permissions:** Read and write.

**Settings > Pages > Source:** GitHub Actions.

**Settings > Secrets and variables > Actions > Variables:**

| Variable | Value |
| --- | --- |
| `SITE_BASE_URL` | `https://YOURUSER.github.io/YOURREPO` |
| `DRY_RUN` | `true` (change to `false` when ready) |
| `INDEXNOW_KEY` | Any random 20+ character hex string (optional, free Bing indexing) |

Optional: enable Discussions.

## 3. Free AI

No setup. The workflow has `models: read` permission, so the built-in `GITHUB_TOKEN` can call GitHub Models' free tier. If quota runs out or the call fails, templates are used automatically.

## 4. Channel secrets (add only the ones you want, missing ones are skipped)

| Channel | Secrets | Where to get it |
| --- | --- | --- |
| Bluesky | `BLUESKY_HANDLE`, `BLUESKY_APP_PASSWORD` | Bluesky > Settings > App passwords |
| Mastodon | `MASTODON_INSTANCE` (e.g. mastodon.social), `MASTODON_TOKEN` | Preferences > Development > New application (write:statuses) |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL` (e.g. @mychannel), optional `TELEGRAM_OWNER_CHAT_ID` | @BotFather, add bot as channel admin |
| Discord | `DISCORD_WEBHOOK_URL` | Your own server > Integrations > Webhooks |
| Dev.to | `DEVTO_API_KEY` | Settings > Extensions |
| Hashnode | `HASHNODE_TOKEN`, `HASHNODE_PUBLICATION_ID` | Account settings > Developer |

**Settings > Secrets and variables > Actions > Secrets** me jaake ye daalne hain.

## 5. First run

Actions > Marketing pipeline > Run workflow with dry run = true. Check the log and the Pages site. Then run with dry run false, or set the `DRY_RUN` variable to `false` for the daily schedule.

## 6. Do the one-time manual items

Each run opens a GitHub issue titled "Manual tasks ..." (also in `reports/TODAY.md`) with 5 destinations, text and tracked links. Do them in about 10 minutes a day.

Use a public repo to keep everything free.

**High priority first:**
- Google Search Console (submit `sitemap.xml`)
- Product Hunt
- AlternativeTo
- TikTok / Shorts / Pinterest accounts
- Play listing optimization
- In-app review prompt

## Local test

```bash
pip install -r requirements.txt
cd scripts
DRY_RUN=true python generate_content.py && python publish.py && python build_site.py && python indexnow.py && python manual_queue.py && python report.py
