import argparse
import os
import subprocess
from typing import List, Optional

REPO_URL = "https://github.com/TracingInsights-Archive/2025.git"


def run(cmd: List[str], cwd: Optional[str] = None) -> None:
    subprocess.run(cmd, cwd=cwd, check=True)


def ensure_repo(dest: str) -> None:
    if os.path.isdir(os.path.join(dest, ".git")):
        return
    os.makedirs(dest, exist_ok=True)
    run(["git", "clone", "--filter=blob:none", "--no-checkout", REPO_URL, dest])


def sparse_checkout(dest: str, paths: List[str]) -> None:
    run(["git", "-C", dest, "sparse-checkout", "init", "--cone"])
    run(["git", "-C", dest, "sparse-checkout", "set", *paths])
    run(["git", "-C", dest, "checkout"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync TracingInsights 2025 data")
    parser.add_argument("--dest", default="season_sim/data/source/tracinginsights-2025", help="Destination folder")
    parser.add_argument("--event", action="append", default=[], help="Event folder name (repeatable)")
    parser.add_argument("--session", action="append", default=[], help="Session folder name (repeatable)")
    parser.add_argument("--full", action="store_true", help="Fetch full repo (no sparse checkout)")
    args = parser.parse_args()

    dest = os.path.abspath(args.dest)
    ensure_repo(dest)

    if args.full:
        run(["git", "-C", dest, "checkout"])
        return

    if not args.event:
        raise SystemExit("No events specified. Use --event or --full.")

    # Build sparse paths like: "Bahrain Grand Prix/Race"
    paths = []
    if args.session:
        for ev in args.event:
            for ses in args.session:
                paths.append(os.path.join(ev, ses))
    else:
        paths = args.event

    sparse_checkout(dest, paths)


if __name__ == "__main__":
    main()
