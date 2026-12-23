"""Command line entry point for ComputeCheck."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

from .experiment import run
from .report import render


def positive(text: str) -> int:
    number = int(text)
    if number <= 0:
        raise argparse.ArgumentTypeError("use a positive integer")
    return number


def parse_args():
    parser = argparse.ArgumentParser(prog="computecheck", description="Check real CPU worker counts.")
    commands = parser.add_subparsers(required=True)
    for name, help_text in (
        ("reproduce", "Verify the CrispASR #706 regression and repair."),
        ("check", "Require matching worker counts on one pinned revision."),
    ):
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(revision=None)
        if name == "check":
            sub.add_argument("--revision", choices=("before", "after"), required=True)
        sub.add_argument("--jobs", type=positive, default=2, help="Parallel build jobs (default 2)")
        sub.add_argument("--repeats", type=positive, default=3, help="Trials per case (default 3)")
        sub.add_argument("--format", choices=("text", "json"), default="text", help="Standard output")
        sub.add_argument("--output", type=Path, help="Also write the full JSON report to this file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    work = Path(os.environ.get("COMPUTECHECK_WORK", ".computecheck"))
    print("Preparing the pinned CPU probes. The first build may take several minutes.",
          file=sys.stderr)
    try:
        report = run(work, args.jobs, args.repeats, args.revision)
        encoded = json.dumps(report, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded + "\n", encoding="utf-8")
    except (OSError, RuntimeError, ValueError, tarfile.TarError, subprocess.SubprocessError,
            EOFError, KeyboardInterrupt) as exc:
        reason = str(exc) or type(exc).__name__
        print(f"Inconclusive. {reason}", file=sys.stderr)
        if args.format == "json":
            print(json.dumps(dict(schema_version=1, result="inconclusive", error=reason)))
        return 2
    print(encoded if args.format == "json" else render(report))
    return {"match": 0, "reproduced": 0, "mismatch": 1, "not_reproduced": 1,
            "inconclusive": 2}[report["result"]]


if __name__ == "__main__":
    sys.exit(main())
