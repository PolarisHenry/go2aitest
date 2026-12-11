# CLI & Tooling Guide

Consult the relevant section when operating each tool. See [`quality-spec.md`](quality-spec.md) for quality standards and [`AGENTS.md`](../../AGENTS.md) for permissions and redlines.

## 1. Prerequisites & Bootstrap

- **Core**: Python 3.9+ (all scripts under `tools/` maintain Python 3.9 compatibility), Git.
- **Browser UI Testing (Optional)**: Node.js 18+ (for `skills/browser-turbo`), Chrome / Chromium.

```bash
./scripts/bootstrap.sh                    # Check runtime, init directories, run unit tests
./scripts/bootstrap.sh --install-browser  # Install browser-turbo Node dependencies
./scripts/bootstrap.sh --link-global      # Optional: symlink browser-turbo into global skills
./scripts/sync-repos.sh                   # Clone target repos from config/repos.local.json into repos/
./scripts/sync-repos.sh --update          # Read-only git fetch --prune for existing clones
```

## 2. Unified CLI (`tools/go2aitest.py`)

```bash
python3 tools/go2aitest.py --help
```

| Subcommand | Capability | Backing Script |
|---|---|---|
| `gate` | Stage gate engine (`preflight` / `design` / `review` / `whitebox` / `deliver`) | `tools/qa-checks/qa_preflight.py` |
| `workflow` | Manifest v1/v2 validation & SHA-256 design fingerprinting | `tools/qa-checks/workflow_check.py` |
| `atlas` | Read-only lexical source index build, check, and query | `tools/qa-checks/source_atlas.py` |
| `report-lint` | Test report header, coverage matrix, defect count, and prose checks | `tools/qa-checks/report_lint.py` |
| `defect-lint` | Dual-layer defect template printer & draft validator | `tools/qa-checks/defect_lint.py` |
| `opml` | Markdown-to-OPML export, duplicate-root check, stats, and outline | `md2opml.py` / `opml_to_outline.py` |
| `eval` | Mutation-based test design benchmark runner | `tools/qa-checks/quality_eval.py` |

## 3. Read-Only Source Atlas (`atlas`)

`source_atlas.py` scans 1-level and 2-level Git repositories under `repos/` (Go, TypeScript/JS, Vue, Python, Java, Kotlin, Rust, Ruby, PHP, C#, Proto, SQL), indexing symbols, imports, table hints, and route fragments while excluding secrets and generated files.

```bash
python3 tools/go2aitest.py atlas build --repos repos --output .tmp/system-atlas.json
python3 tools/go2aitest.py atlas query --index .tmp/system-atlas.json --query 'order approval' --limit 12
python3 tools/go2aitest.py atlas check --index .tmp/system-atlas.json
python3 tools/go2aitest.py atlas summary --index .tmp/system-atlas.json
```

## 4. Test Case Export & OPML Mind Maps (`opml`)

Author test cases as strict 5-level Markdown (`deliverables/test_case/<feature>-cases.md`, AI execution still tracks structured assertions in `workflow.json`), and optionally convert to universal OPML mind maps (XMind, MindNode, FreeMind, Feishu Mindnote) with duplicate-root validation:

```bash
python3 tools/go2aitest.py opml convert deliverables/test_case/demo-cases.md deliverables/test_case/demo-cases.opml
python3 tools/go2aitest.py opml check deliverables/test_case/demo-cases.opml
python3 tools/go2aitest.py opml stats deliverables/test_case/demo-cases.opml
python3 tools/go2aitest.py opml outline deliverables/test_case/demo-cases.opml -o .tmp/outline.txt
```

## 5. Browser Automation Pipeline (`browser-turbo`)

Anchor selectors from frontend source code first, and wrap pipelines in `turbo-run.js` for automatic tab cleanup and idle reaping:

```bash
node skills/browser-turbo/bin/turbo-run.js -- bash .tmp/ui-pipeline.sh
node skills/browser-turbo/bin/turbo-tree.js --tab "Orders"
node skills/browser-turbo/bin/turbo-act.js --tab "Orders" --actions '[{"fill":"input[name=code]","val":"ORD01"},{"click":"button:has-text(\"Search\")"}]' --sniff
node skills/browser-turbo/bin/turbo-data.js --tab "Orders" --limit 20
node skills/browser-turbo/bin/turbo-shot.js --tab "Orders" --highlight ".error-cell" --label "Missing currency symbol"
node skills/browser-turbo/bin/turbo-mock.js --tab "Orders" --url-kw "/orders/list" --pad list 205 --duration 120
node skills/browser-turbo/bin/turbo-stop.js
node skills/browser-turbo/bin/turbo-status.js --check
```

## 6. Defect & Report Linters (`defect-lint` & `report-lint`)

```bash
python3 tools/go2aitest.py defect-lint template
python3 tools/go2aitest.py defect-lint validate-draft --desc-file .tmp/bug.md --title "【Coupon】【FE】Batch limit not enforced" --classification fe
python3 tools/go2aitest.py report-lint deliverables/reports/demo-report.md
python3 tools/go2aitest.py report-lint deliverables/reports/demo-report.md --json
```

## 7. Stage Gates (`gate` & `workflow`)

```bash
python3 tools/go2aitest.py gate --stage preflight [--fetch]
python3 tools/go2aitest.py gate --stage design --workflow-manifest tests/workflows/<feature>/workflow.json
python3 tools/go2aitest.py gate --stage review --workflow-manifest tests/workflows/<feature>/workflow.json
python3 tools/go2aitest.py gate --stage whitebox --workflow-manifest tests/workflows/<feature>/workflow.json
python3 tools/go2aitest.py workflow --manifest tests/workflows/<feature>/workflow.json --print-design-hash
python3 tools/go2aitest.py gate --stage deliver \
  --workflow-manifest tests/workflows/<feature>/workflow.json \
  --report-file deliverables/reports/<feature>-report.md \
  [--opml deliverables/test_case/<feature>-cases.opml]
```

## 8. Mutation Benchmark & Full Audit

```bash
python3 tools/go2aitest.py eval --candidate evals/inventory_sync/baseline-design.json
python3 -m unittest discover -s tests/qa_checks -p 'test_*.py' -v
make audit
```
