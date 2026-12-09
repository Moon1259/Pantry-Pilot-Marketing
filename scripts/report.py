"""Write reports/STATUS.md summarizing what was posted and plan coverage."""
from collections import Counter

from common import ROOT, load_destinations, load_state, now_iso


def main():
    state = load_state()
    dests = load_destinations()
    modes = Counter(d["mode"] for d in dests)
    by_ch = Counter(p["channel"] for p in state["posted"])
    lines = [f"# Status ({now_iso()})", "",
             f"- Destinations in plan: {len(dests)} (auto {modes['auto']}, manual {modes['manual']})",
             f"- Total auto posts: {len(state['posted'])}", "", "## Posts by channel", ""]
    lines += [f"- {c}: {n}" for c, n in by_ch.most_common()] or ["- none yet"]
    assigned = state.get("manual_assigned", {})
    lines += ["", f"- Manual destinations assigned so far: {len(assigned)}",
              "", "Installs by source: see Play Console > Statistics > Acquisition (UTM)."]
    (ROOT / "reports" / "STATUS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("report written")


if __name__ == "__main__":
    main()
