import json
import sys
from collections import Counter
from datetime import datetime
from typing import Dict, List

import requests

API_BASE = "https://api.github.com"
REPO = "TracingInsights-Archive/2025"


def api_get(url: str) -> List[dict]:
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    return resp.json()


def list_repo_root() -> List[dict]:
    return api_get(f"{API_BASE}/repos/{REPO}/contents")


def list_dir(path: str) -> List[dict]:
    return api_get(f"{API_BASE}/repos/{REPO}/contents/{path}")


def is_event_dir(name: str) -> bool:
    # Heuristic: race/sprint folders typically end with "Grand Prix" or include "Sprint"
    lowered = name.lower()
    if "grand prix" in lowered or "sprint" in lowered:
        return True
    return False


def main():
    root_items = list_repo_root()
    event_dirs = [i for i in root_items if i.get("type") == "dir" and is_event_dir(i.get("name", ""))]

    coverage = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "repo": REPO,
        "event_dir_count": len(event_dirs),
        "events": [],
        "extensions_summary": {},
    }

    ext_counter = Counter()

    for d in sorted(event_dirs, key=lambda x: x.get("name", "")):
        name = d["name"]
        items = list_dir(name)
        exts = Counter()
        files = 0
        dirs = 0
        for item in items:
            if item.get("type") == "file":
                files += 1
                fname = item.get("name", "")
                ext = fname.split(".")[-1].lower() if "." in fname else ""
                exts[ext] += 1
                ext_counter[ext] += 1
            elif item.get("type") == "dir":
                dirs += 1
        coverage["events"].append({
            "name": name,
            "files": files,
            "dirs": dirs,
            "extensions": dict(exts),
        })

    coverage["extensions_summary"] = dict(ext_counter)

    out_json = "season_sim/data/cache/tracinginsights_2025_coverage.json"
    with open(out_json, "w") as f:
        json.dump(coverage, f, indent=2)

    out_md = "season_sim/data/cache/tracinginsights_2025_coverage_summary.md"
    with open(out_md, "w") as f:
        f.write("# TracingInsights 2025 Coverage Summary (Phase 0)\n\n")
        f.write(f"Repo: {REPO}\n\n")
        f.write(f"Event directories: {coverage['event_dir_count']}\n\n")
        f.write("## Extension Summary\n")
        for ext, count in sorted(ext_counter.items(), key=lambda x: (-x[1], x[0])):
            label = ext if ext else "(no extension)"
            f.write(f"- {label}: {count}\n")
        f.write("\n## Events (top-level counts)\n")
        for ev in coverage["events"]:
            f.write(f"- {ev['name']}: files={ev['files']}, dirs={ev['dirs']}\n")

    print(f"Wrote {out_json}")
    print(f"Wrote {out_md}")


if __name__ == "__main__":
    try:
        main()
    except requests.HTTPError as e:
        print(f"HTTP error: {e}", file=sys.stderr)
        raise
