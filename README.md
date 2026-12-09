name: Marketing pipeline

on:
  schedule:
    - cron: "0 4 * * *"     # 09:00 Pakistan time
    - cron: "0 14 * * *"    # 19:00 Pakistan time
  workflow_dispatch:
    inputs:
      dry_run:
        description: "Dry run (no real posts)"
        type: boolean
        default: true

permissions:
  contents: write
  models: read
  issues: write
  pages: write
  id-token: write

concurrency:
  group: marketing
  cancel-in-progress: false

jobs:
  run:
    runs-on: ubuntu-latest
    env:
      DRY_RUN: ${{ github.event_name == 'workflow_dispatch' && inputs.dry_run || vars.DRY_RUN || 'true' }}
      SITE_BASE_URL: ${{ vars.SITE_BASE_URL }}
      INDEXNOW_KEY: ${{ vars.INDEXNOW_KEY }}
      GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      BLUESKY_HANDLE: ${{ secrets.BLUESKY_HANDLE }}
      BLUESKY_APP_PASSWORD: ${{ secrets.BLUESKY_APP_PASSWORD }}
      MASTODON_INSTANCE: ${{ secrets.MASTODON_INSTANCE }}
      MASTODON_TOKEN: ${{ secrets.MASTODON_TOKEN }}
      TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
      TELEGRAM_CHANNEL: ${{ secrets.TELEGRAM_CHANNEL }}
      TELEGRAM_OWNER_CHAT_ID: ${{ secrets.TELEGRAM_OWNER_CHAT_ID }}
      DISCORD_WEBHOOK_URL: ${{ secrets.DISCORD_WEBHOOK_URL }}
      DEVTO_API_KEY: ${{ secrets.DEVTO_API_KEY }}
      HASHNODE_TOKEN: ${{ secrets.HASHNODE_TOKEN }}
      HASHNODE_PUBLICATION_ID: ${{ secrets.HASHNODE_PUBLICATION_ID }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - name: Generate content
        run: python scripts/generate_content.py
      - name: Publish to API channels
        run: python scripts/publish.py
      - name: Build site
        run: python scripts/build_site.py
      - name: IndexNow ping
        run: python scripts/indexnow.py
      - name: Assign manual tasks and write report
        run: |
          python scripts/manual_queue.py
          python scripts/report.py
      - name: Open manual-tasks issue
        if: env.DRY_RUN == 'false'
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          gh issue create --title "Manual tasks $(date -u +%F\ %H:%M)" --body-file reports/TODAY.md || true
      - name: Commit state and content
        run: |
          git config user.name "pantry-pilot-bot"
          git config user.email "bot@users.noreply.github.com"
          git add -A
          git diff --cached --quiet || git commit -m "chore: marketing run $(date -u +%F-%H)"
          git pull --rebase -q || true
          git push
      - uses: actions/upload-pages-artifact@v3
        with:
          path: site

  deploy-pages:
    needs: run
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v4
