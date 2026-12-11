# Extending go2aitest with Team Adapters

go2aitest's core framework (`tools/go2aitest.py`, `quality-spec.md`, `qa-workflow`, `browser-turbo`, `evals/`) has zero vendor lock-in. You can plug in your organization's existing CLIs, MCP servers, or internal tools by wrapping them as thin adapter skills or scripts.

---

## 1. Issue Trackers (GitHub Issues, Jira, Linear, Feishu Project)

go2aitest's [`defect_lint.py`](../../tools/qa-checks/defect_lint.py) enforces a dual-layer defect format (`### 业务描述` + `### 技术分析`) and plain-language hygiene before submission. After `validate-draft` passes, pipe the validated Markdown into your tracker CLI:

### GitHub Issues (`gh`)
```bash
python3 tools/go2aitest.py defect-lint validate-draft \
  --desc-file .tmp/bug.md \
  --title "[Checkout][FE] Batch coupon redemption fails silently above 100 items" \
  --classification fe && \
gh issue create \
  --title "[Checkout][FE] Batch coupon redemption fails silently above 100 items" \
  --body-file .tmp/bug.md \
  --label "bug,P1,frontend"
```

### Jira / Linear / Custom CLI
1. Run `python3 tools/go2aitest.py defect-lint validate-draft --desc-file .tmp/bug.md --json`.
2. Wrap your tracker API/CLI in a thin script under `tools/adapters/` or a custom skill under `skills/` (keeping credentials in env vars or gitignored `config/*.local.json`).
3. Put the resulting issue URL back into your test report's defect table; [`report_lint.py`](../../tools/qa-checks/report_lint.py) automatically extracts GitHub, GitLab, Jira (`/browse/PROJ-123`), Linear, and generic HTTPS issue links.

---

## 2. Database & Log Query Adapters

Skills like `qa-api-test` and `online-issue-triage` refer generically to database inspection and service log tracing. To connect your stack:
- **Read-only DB CLI**: Configure a project skill (e.g. `skills/db-readonly/SKILL.md`) documenting your read-only query command (`psql`, `mysql`, `sqlite3`, or internal query proxy) and explicitly enforcing `AGENTS.md` redline #7 (never query production during feature/regression testing).
- **Log / Trace CLI**: Wrap `kubectl logs`, `aws logs`, Datadog, Loki, or OpenTelemetry queries in a skill documenting safe time-bounded lookups (`--since`, `--limit`) to satisfy the anti-flooding guardrail.

---

## 3. Requirement & PRD Intake Sources

go2aitest accepts specifications from any source before entering [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) and `qa-test-design`:

| Source Type | Typical Format | Recommended Intake Practice |
|---|---|---|
| **Local files / Chat input** | `.md`, `.txt`, exported specs, pasted notes | Place files in the active workflow or paste text directly for the Agent to parse |
| **In-repo specs & Issue/PRs** | `repos/*/docs/`, ADRs, `gh issue/pr view` | Extract acceptance criteria alongside actual commit/PR diffs in the target repo |
| **Online doc platforms** | Notion, Confluence, Google Docs, Feishu/Lark Docs | Bind the corresponding MCP server or CLI in a local skill; inspect **embedded screenshots, tables, strikethrough rules, and unresolved comments** before deriving `design.rules` in `workflow.json` |
| **Short one-line requests** | Brief feature descriptions or bug notes | Run [`prd-review.md`](../../skills/qa-test-design/references/prd-review.md) to surface implicit constraints and confirm assumptions before authoring test cases |

---

## 4. Target Repository Sync & Credential Maintenance

Target codebases live under `repos/` (strictly read-only). Choose the lightest mechanism your environment supports:

1. **Symlink existing local clones (zero tokens needed)**: `ln -s /path/to/your/service repos/service-name`.
2. **SSH keys / `gh auth` / OS Credential Helper**: Recommended when your machine already authenticates via SSH or macOS Keychain / Windows Credential Manager.
3. **Read-only PAT + manifest sync**: Copy [`config/repos.example.json`](../../config/repos.example.json) to `config/repos.local.json` (gitignored), set `name`, `url`, `branch`, and `auth_env` (e.g., `"GIT_READ_TOKEN"`), then run:

```bash
./scripts/sync-repos.sh           # Clone missing repositories into repos/
./scripts/sync-repos.sh --update  # Read-only git fetch --prune on existing clones
```

- **Credential hygiene**: Keep tokens strictly in environment variables, gitignored `.env`, or your OS credential helper. Store only clean repository URLs and the variable name (`auth_env`) in `config/repos.local.json`.
- **Least privilege**: Scope any sync token to **read-only** repository access and rotate it periodically.

### AI-Native Onboarding Protocol (When Users Provide Repo URLs or Tokens)

When a user provides repository URLs, branches, or an access token during workspace setup or chat:

1. **Inspect local state first**: Check `repos/` for existing clones/symlinks and test existing SSH/`gh auth`/OS credential helper authentication before asking for new secrets.
2. **Store secrets securely**: If a read-only token is supplied, save it via the OS credential helper or gitignored `.env` under the referenced `auth_env` name—keep plaintext credentials out of `config/repos.local.json`, `.git/config`, and shell logs.
3. **Write manifest and sync**: Generate/update `config/repos.local.json` matching `config/repos.example.json`, source `.env` if used, run `./scripts/sync-repos.sh`, and report the ready repositories under `repos/`.

---

## 5. Adding a Domain-Specific QA Skill

1. Copy [`examples/custom-skill-template/SKILL.md`](../../examples/custom-skill-template/SKILL.md) to `skills/<your-domain-skill>/SKILL.md`.
2. Follow the standard go2aitest Skill anatomy:
   - One-line positioning (`定位一句话`)
   - Pre-flight contract (`前置契约`)
   - Standard workflow (`标准流程`)
   - Real-world pitfalls (`踩过的坑`)
   - Machine-verifiable delivery checklist (`交付自检`)
3. Register one row in [`skills/README.md`](../../skills/README.md) and route it in [`AGENTS.md`](../../AGENTS.md) §1.
4. Keep sensitive company credentials, internal URLs, and production hostnames out of version control (`.gitignore` already excludes `config/*.local.json` and `.env*`).
