#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LINK_GLOBAL=false
INSTALL_BROWSER=false

usage() {
  cat <<'EOF'
go2aitest Bootstrap Script

Usage:
  ./scripts/bootstrap.sh [options]

Options:
  --install-browser   Install Node.js dependencies for skills/browser-turbo
  --link-global       Symlink universal skills (browser-turbo) into ~/.claude/skills & ~/.agents/skills
  -h, --help          Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install-browser)
      INSTALL_BROWSER=true
      shift
      ;;
    --link-global)
      LINK_GLOBAL=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

echo "== go2aitest Environment Check =="

if ! command -v python3 >/dev/null 2>&1; then
  echo "✗ python3 is required (>= 3.9)" >&2
  exit 1
fi
PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' || {
  echo "✗ Python >= 3.9 is required (found $PY_VER)" >&2
  exit 1
}
echo "✓ python3 $PY_VER"

if command -v node >/dev/null 2>&1; then
  NODE_VER="$(node -v)"
  echo "✓ node $NODE_VER"
else
  echo "! node not found (optional; required only for skills/browser-turbo)"
fi

if command -v git >/dev/null 2>&1; then
  echo "✓ $(git --version)"
else
  echo "! git not found (required for source_atlas and preflight repo alignment)"
fi

mkdir -p "$ROOT_DIR/repos" "$ROOT_DIR/tests/workflows"
echo "✓ workspace directories ready (repos/, tests/workflows/)"

if [[ "$INSTALL_BROWSER" == "true" ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "✗ npm is required for --install-browser" >&2
    exit 1
  fi
  echo "== Installing browser-turbo dependencies =="
  (cd "$ROOT_DIR/skills/browser-turbo" && npm ci)
fi

if [[ "$LINK_GLOBAL" == "true" ]]; then
  for target_base in "$HOME/.claude/skills" "$HOME/.agents/skills"; do
    mkdir -p "$target_base"
    ln -sfn "$ROOT_DIR/skills/browser-turbo" "$target_base/browser-turbo"
    echo "✓ symlinked browser-turbo -> $target_base/browser-turbo"
  done
fi

echo "== Running go2aitest Self-Check =="
(cd "$ROOT_DIR" && python3 -m unittest discover -s tests/qa_checks -p 'test_*.py' -q)
echo "✓ All qa_checks unit tests passed!"
echo ""
echo "Next steps:"
echo "  1. Run 'make eval' to verify the mutation-based QA benchmark."
echo "  2. Run 'make demo' to inspect the sample workflow, report, defect, and OPML checks."
echo "  3. Ask your AI assistant: \"Read AGENTS.md and test this feature using go2aitest.\""
