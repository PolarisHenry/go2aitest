#!/usr/bin/env python3
"""go2aitest unified CLI front-door for workflow gates, source atlas, linters, OPML, and mutation evals."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QA_CHECKS = ROOT / "tools" / "qa-checks"

SUBCOMMANDS = {
    "gate": QA_CHECKS / "qa_preflight.py",
    "workflow": QA_CHECKS / "workflow_check.py",
    "atlas": QA_CHECKS / "source_atlas.py",
    "report-lint": QA_CHECKS / "report_lint.py",
    "defect-lint": QA_CHECKS / "defect_lint.py",
    "eval": QA_CHECKS / "quality_eval.py",
}


def run_script(script_path: Path, extra_args: list) -> int:
    return subprocess.run([sys.executable, str(script_path), *extra_args]).returncode


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="go2aitest",
        description="go2aitest CLI — Evidence-driven AI QA Engineering Framework",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Subcommands:\n"
            "  gate          Stage gate checks (preflight / design / review / whitebox / deliver)\n"
            "  workflow      Validate workflow manifest v1/v2, SHA-256 fingerprint, and evidence provenance\n"
            "  atlas         Build, check, and query read-only lexical source index\n"
            "  report-lint   Lint test reports for header, coverage matrix, defect counts, and prose quality\n"
            "  defect-lint   Print dual-layer defect template or validate defect draft\n"
            "  opml          Convert Markdown test cases to OPML or check/stat/outline OPML files\n"
            "  eval          Run mutation-based test design benchmark\n"
        ),
    )
    parser.add_argument("command", choices=list(SUBCOMMANDS.keys()) + ["opml"])
    parser.add_argument("rest", nargs=argparse.REMAINDER, help="Arguments forwarded to the subcommand")
    args = parser.parse_args(argv)

    rest = list(args.rest)
    if args.command in SUBCOMMANDS:
        return run_script(SUBCOMMANDS[args.command], rest)

    # Handle `opml` dispatcher: `convert` -> md2opml.py, `check`/`stats`/`outline` -> opml_to_outline.py
    if not rest or rest[0] in ("-h", "--help"):
        print(
            "Usage:\n"
            "  go2aitest.py opml convert <input.md> [output.opml]\n"
            "  go2aitest.py opml check <file.opml>\n"
            "  go2aitest.py opml stats <file.opml>\n"
            "  go2aitest.py opml outline <file.opml> [--group <name>] [-o <out.txt>]\n"
        )
        return 0
    action, tail = rest[0], rest[1:]
    if action == "convert":
        return run_script(ROOT / "skills" / "qa-case-export" / "md2opml.py", tail)
    if action == "check":
        return run_script(QA_CHECKS / "opml_to_outline.py", [*tail, "--check"])
    if action == "stats":
        return run_script(QA_CHECKS / "opml_to_outline.py", [*tail, "--stats"])
    if action == "outline":
        return run_script(QA_CHECKS / "opml_to_outline.py", tail)

    print(f"Unknown opml action: {action} (expected convert|check|stats|outline)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
