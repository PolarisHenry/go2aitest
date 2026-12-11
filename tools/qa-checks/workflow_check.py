#!/usr/bin/env python3
"""Validate the locally recorded QA workflow; this does not prove semantic coverage."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

# The CLI and importlib-based regression runners resolve the same sibling module.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from design_quality import validate_design
from system_context import validate_context

STAGES = {"design": (), "review": ("review",),
          "whitebox": ("review", "whitebox"),
          "deliver": ("review", "whitebox", "api", "ui")}
STATUSES = {"pending", "passed", "failed", "blocked", "skipped"}
KINDS = {"review", "execution", "real"}
METHODS = {"sql", "unit", "mock", "api", "ui", "third_party", "integration"}
REAL_METHODS = {"api", "ui", "third_party", "integration"}
_FRONTEND_UI_EXTS = {".vue", ".jsx", ".tsx", ".html", ".htm", ".css", ".scss", ".less"}


def _is_frontend_repo(repo_name):
    if not isinstance(repo_name, str):
        return False
    low = repo_name.strip().lower()
    return low == "fe" or "frontend" in low or low.endswith(("_fe", "-fe", "/fe"))


def _has_frontend_surface(manifest, revisions):
    if any(_is_frontend_repo(repo) for repo in revisions):
        return True
    ctx = manifest.get("system_context")
    if isinstance(ctx, dict) and ctx.get("mode") == "repository":
        for anchor in ctx.get("anchors") or []:
            if not isinstance(anchor, dict):
                continue
            if _is_frontend_repo(anchor.get("repo", "")):
                return True
            path = anchor.get("path", "")
            if isinstance(path, str) and Path(path).suffix.lower() in _FRONTEND_UI_EXTS:
                return True
    return False


def design_fingerprint(manifest):
    """Hash only declared design, not execution results or coverage approval itself."""
    fields = ("requirement", "designer", "revisions", "sources", "scenarios")
    snapshot = {key: manifest.get(key) for key in fields}
    cases = manifest.get("cases", [])
    snapshot["cases"] = [
        dict({key: row.get(key) for key in ("id", "title", "scenario_ids", "expectation", "source_ids")},
             method_requirements={name: {"required": row.get(name, {}).get("required"),
                                        "exclusion_reason": row.get(name, {}).get("reason")
                                        if row.get(name, {}).get("required") is False else None}
                                  if isinstance(row.get(name, {}), dict) else None
                                  for name in ("review", "whitebox", "api", "ui")})
        for row in cases if isinstance(row, dict)
    ] if isinstance(cases, list) else cases
    if manifest.get("schema_version") == 2:
        snapshot["design"] = manifest.get("design")
        snapshot["system_context"] = manifest.get("system_context")
        if isinstance(cases, list):
            for entry, case in zip(snapshot["cases"], [c for c in cases if isinstance(c, dict)]):
                entry["quality"] = case.get("quality")
    payload = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Validator:
    def __init__(self, root, stage, require_system_context=False):
        self.require_system_context = require_system_context
        self.root = root
        self.stage = stage
        self.errors = []
        self.gaps = []
        self.failures = []
        self.ids = set()
        self.revisions = {}

    def error(self, where, message):
        self.errors.append(f"{where}: {message}")

    def obj(self, value, where, keys):
        if not isinstance(value, dict):
            self.error(where, "must be an object")
            return {}
        for key in value.keys() - set(keys):
            self.error(where, f"unknown field {key}")
        return value

    def string(self, value, where):
        if not isinstance(value, str) or not value.strip():
            self.error(where, "must be a non-empty string")
            return ""
        return value

    def array(self, value, where):
        if not isinstance(value, list):
            self.error(where, "must be an array")
            return []
        return value

    def register(self, row, where):
        identifier = self.string(row.get("id"), where + ".id")
        if identifier in self.ids:
            self.error(where, f"duplicate id {identifier}")
        self.ids.add(identifier)
        return identifier

    def references(self, value, allowed, where, nonempty=True):
        refs = self.array(value, where)
        if nonempty and not refs:
            self.error(where, "must contain at least one id")
        seen = set()
        valid = []
        for index, ref in enumerate(refs):
            ref = self.string(ref, f"{where}[{index}]")
            if ref in seen:
                self.error(where, f"duplicate reference {ref}")
            seen.add(ref)
            if ref not in allowed:
                self.error(where, f"unknown reference {ref}")
            else:
                valid.append(ref)
        return valid

    def reference(self, value, where):
        ref = self.string(value, where)
        if not ref:
            return
        try:
            parsed = urlparse(ref)
            hostname = parsed.hostname
            parsed.port
        except ValueError:
            self.error(where, "invalid reference URL")
            return
        if parsed.scheme in {"http", "https"}:
            if not hostname or parsed.username or parsed.password or any(c.isspace() for c in ref):
                self.error(where, "invalid HTTP(S) reference or embedded credentials")
            return
        if parsed.scheme:
            self.error(where, "only local files and HTTP(S) references are supported")
            return
        filename = ref.split("#", 1)[0]
        try:
            path = self.root / filename
            if not filename or not path.is_file():
                self.error(where, f"local reference is not a file: {filename}")
            elif path.stat().st_size == 0:
                self.error(where, f"local reference is empty: {filename}")
        except (OSError, ValueError):
            self.error(where, "invalid or inaccessible local file")

    def revision_map(self, value, where, baseline=False):
        if not isinstance(value, dict) or not value:
            self.error(where, "must be a non-empty repository-to-commit map")
            return {}
        result = {}
        for repo, commit in value.items():
            repo = self.string(repo, where + ".repository")
            commit = self.string(commit, where + "." + repo)
            if not re.fullmatch(r"[0-9a-fA-F]{7,64}", commit):
                self.error(where, f"{repo} must use a commit hash, not a branch name")
            result[repo] = commit.lower()
        if not baseline and result != self.revisions:
            self.error(where, "stale or incomplete revisions; must match manifest revisions exactly")
        return result

    def evidence_refs(self, refs, evidence, kinds, where):
        valid = self.references(refs, evidence, where)
        for ref in valid:
            if evidence[ref].get("kind") not in kinds:
                self.error(where, f"{ref} needs evidence kind {sorted(kinds)}")

    def check_stage(self, case, name, evidence, required, active):
        where = f"case {case.get('id', '?')}.{name}"
        supplied = case.get(name, {})
        row = self.obj(supplied, where, ("status", "required", "reason", "evidence_ids"))
        status = row.get("status", "pending")
        if not isinstance(status, str) or status not in STATUSES:
            self.error(where, "invalid status")
            return
        declared_required = row.get("required", required)
        if not isinstance(declared_required, bool):
            self.error(where, "required must be boolean")
        if name == "whitebox" and declared_required is False:
            # Applicability decision is approved as part of the design, not an execution substitute.
            if status != "skipped":
                self.error(where, "non-required whitebox must be skipped with an applicability reason")
            required = False
        elif required and declared_required is False:
            self.error(where, "required stage cannot be disabled")
        required = required or declared_required is True
        reason = row.get("reason", "")
        if not isinstance(reason, str):
            self.error(where, "reason must be a string")
        if status in {"skipped", "blocked"}:
            self.string(reason, where + ".reason")
        kinds = {"review"} if name == "review" else {"execution", "real"}
        if name == "whitebox":
            kinds = {"execution"}
        if name == "api" and "external" in self.case_tags:
            kinds = {"real"}
        if status in {"passed", "failed"}:
            self.evidence_refs(row.get("evidence_ids", []), evidence, kinds, where + ".evidence_ids")
            if name != "review":
                self.execution_methods(row.get("evidence_ids", []), evidence, name, active, where)
        elif "evidence_ids" in row:
            self.references(row["evidence_ids"], evidence, where + ".evidence_ids", False)
        if not active:
            return
        if status == "failed":
            self.failures.append(where + ": failed")
        elif status == "passed":
            pass
        elif status == "skipped" and not required:
            pass
        else:
            self.gaps.append(f"{where}: {status}" + (f" ({reason})" if reason else ""))

    def execution_methods(self, refs, evidence, stage, active, where):
        # A matching execution anchor may be accompanied by SQL or other support.
        # These declarations constrain reuse; they do not authenticate execution.
        rows = [evidence[ref] for ref in refs if isinstance(ref, str) and ref in evidence] if isinstance(refs, list) else []
        rows = [row for row in rows if row.get("kind") in ("execution", "real")]
        missing = any("method" not in row for row in rows)
        if self.schema_version == 2 and active and missing:
            self.gaps.append(where + ": execution evidence method missing; verify original output before recording")
        anchors = ({"ui"} if stage == "ui" else
                   {"api", "third_party"} if stage == "api" and "external" in self.case_tags else
                   {"api", "third_party", "integration"} if stage == "api" else None)
        methods = {row["method"] for row in rows if isinstance(row.get("method"), str)}
        if anchors and rows and not missing and not methods & anchors:
            self.error(where, f"evidence method needs an execution anchor {sorted(anchors)}; supporting data alone is insufficient")

    def validate(self, manifest):
        m = self.obj(manifest, "manifest", ("schema_version", "requirement", "designer", "revisions", "sources",
                     "coverage_review", "scenarios", "cases", "evidence", "design", "system_context"))
        self.schema_version = m.get("schema_version")
        if type(m.get("schema_version")) is not int or m.get("schema_version") not in (1, 2):
            self.error("schema_version", "must equal integer 1 or 2")
        self.string(m.get("requirement"), "requirement")
        designer = self.string(m.get("designer"), "designer")
        self.revisions = self.revision_map(m.get("revisions"), "revisions", True)
        sources = {}
        for i, item in enumerate(self.array(m.get("sources"), "sources")):
            where = f"sources[{i}]"
            row = self.obj(item, where, ("id", "reference"))
            sources[self.register(row, where)] = row
            self.reference(row.get("reference"), where + ".reference")
        if not sources:
            self.error("sources", "must contain at least one independent expectation source")
        evidence = {}
        for i, item in enumerate(self.array(m.get("evidence", []), "evidence")):
            where = f"evidence[{i}]"
            row = self.obj(item, where, ("id", "kind", "reference", "revision", "method"))
            evidence[self.register(row, where)] = row
            if not isinstance(row.get("kind"), str) or row.get("kind") not in KINDS:
                self.error(where, "invalid evidence kind")
            if "method" in row:
                method = row["method"]
                if not isinstance(method, str) or method not in METHODS:
                    self.error(where, "invalid evidence method")
                elif row.get("kind") == "review":
                    self.error(where, "review evidence cannot declare execution method")
                elif row.get("kind") == "real" and method not in REAL_METHODS:
                    self.error(where, "real evidence method must describe an actual service or UI execution")
            self.reference(row.get("reference"), where + ".reference")
            self.revision_map(row.get("revision"), where + ".revision")
        coverage = self.obj(m.get("coverage_review", {}), "coverage_review", ("status", "reviewer", "evidence", "design_sha256"))
        cs = coverage.get("status", "pending")
        if not isinstance(cs, str) or cs not in {"passed", "pending"}:
            self.error("coverage_review", "status must be passed or pending")
        if cs == "passed":
            reviewer = self.string(coverage.get("reviewer"), "coverage_review.reviewer")
            if reviewer.strip().casefold() == designer.strip().casefold():
                self.error("coverage_review.reviewer", "must be independent from designer")
            fingerprint = coverage.get("design_sha256", "")
            if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                self.error("coverage_review.design_sha256", "must be a lowercase SHA256 design snapshot")
            elif fingerprint != design_fingerprint(m):
                self.gaps.append("coverage_review: design changed after approval; independent re-review required")
            self.evidence_refs(coverage.get("evidence", []), evidence, {"review"}, "coverage_review.evidence")
        else:
            if "evidence" in coverage:
                self.references(coverage["evidence"], evidence, "coverage_review.evidence", False)
            if "reviewer" in coverage:
                self.string(coverage["reviewer"], "coverage_review.reviewer")
            self.gaps.append("coverage_review: independent scenario coverage review pending")
        scenarios = {}
        applicable = set()
        for i, item in enumerate(self.array(m.get("scenarios"), "scenarios")):
            where = f"scenarios[{i}]"
            row = self.obj(item, where, ("id", "title", "source_ids", "applicable", "exclusion_reason", "tags"))
            sid = self.register(row, where)
            scenarios[sid] = row
            self.string(row.get("title"), where + ".title")
            self.references(row.get("source_ids"), sources, where + ".source_ids")
            if type(row.get("applicable")) is not bool:
                self.error(where, "applicable must be boolean")
            if row.get("applicable") is True:
                applicable.add(sid)
                if row.get("exclusion_reason"):
                    self.error(where, "applicable scenario cannot have exclusion_reason")
            elif row.get("applicable") is False:
                self.string(row.get("exclusion_reason"), where + ".exclusion_reason")
            tags = self.array(row.get("tags", []), where + ".tags")
            for tag in tags:
                if not isinstance(tag, str) or tag not in {"external", "integration", "ui"}:
                    self.error(where, "tags only allow external, integration, ui")
        if not scenarios:
            self.error("scenarios", "must contain at least one scenario")
        cases = self.array(m.get("cases"), "cases")
        covered = set()
        has_ui_case = False
        for i, item in enumerate(cases):
            where = f"cases[{i}]"
            row = self.obj(item, where, ("id", "title", "scenario_ids", "expectation", "source_ids", "review", "whitebox", "api", "ui", "quality"))
            self.register(row, where)
            self.string(row.get("title"), where + ".title")
            self.string(row.get("expectation"), where + ".expectation")
            refs = self.references(row.get("scenario_ids"), scenarios, where + ".scenario_ids")
            self.references(row.get("source_ids"), sources, where + ".source_ids")
            for ref in refs:
                if ref not in applicable:
                    self.error(where, f"case cannot reference excluded scenario {ref}")
            covered.update(refs)
            self.case_tags = set()
            for ref in refs:
                tags = scenarios[ref].get("tags", [])
                if isinstance(tags, list):
                    self.case_tags.update(tag for tag in tags if isinstance(tag, str))
            ui_stage = row.get("ui") if isinstance(row.get("ui"), dict) else {}
            if ("ui" in self.case_tags or ui_stage.get("required") is True
                    or ui_stage.get("status") in {"passed", "failed", "blocked"}):
                has_ui_case = True
            for name in ("review", "whitebox", "api", "ui"):
                required = name in {"review", "whitebox"}
                if name == "api":
                    required = bool(self.case_tags & {"external", "integration"})
                if name == "ui":
                    required = "ui" in self.case_tags
                self.check_stage(row, name, evidence, required, name in STAGES[self.stage])
        if self.stage == "deliver" and _has_frontend_surface(m, self.revisions) and not has_ui_case:
            self.gaps.append("ui: frontend repository or UI source anchors present without any UI-verified case; verify key button clicks and visible results in browser")
        for sid in sorted(applicable - covered):
            self.gaps.append(f"scenario {sid}: applicable scenario has no case")
        quality_summary = validate_design(self, m, sources) if m.get("schema_version") == 2 else {}
        if m.get("schema_version") == 1 and ("design" in m or "system_context" in m or any(isinstance(c, dict) and "quality" in c for c in cases)):
            self.error("schema_version", "design/quality/system_context fields require schema_version 2")
        validate_context(self, m, self.require_system_context)
        conclusion = "failed" if self.errors or self.failures else "pending" if self.gaps else "ready"
        return {"conclusion": conclusion, "stage": self.stage, "errors": self.errors,
                "gaps": self.gaps, "failures": self.failures,
                "summary": {"scenarios": len(scenarios), "applicable": len(applicable),
                            "cases": len(cases), "evidence": len(evidence), **quality_summary},
                "warnings": ["Legacy v1: design quality obligations are not checked; use v2 for new work."]
                            if m.get("schema_version") == 1 else []}


def check_manifest(path, stage="deliver", require_design_quality=False, require_system_context=False):
    path = Path(path).resolve()
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"conclusion": "failed", "stage": stage, "errors": [f"manifest: {exc}"],
                "gaps": [], "failures": [], "summary": {}}
    result = Validator(path.parent, stage, require_system_context).validate(manifest)
    if require_design_quality and (not isinstance(manifest, dict) or manifest.get("schema_version") != 2):
        result["errors"].append("schema_version: quality gate requires v2; migrate design without inventing historical evidence")
        result["conclusion"] = "failed"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--stage", choices=STAGES, default="deliver")
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--require-design-quality", action="store_true", help="Require schema v2 design obligations")
    parser.add_argument("--require-system-context", action="store_true", help="Require source understanding and freshness")
    parser.add_argument("--print-design-hash", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    if args.print_design_hash:
        try:
            document = json.loads(args.manifest.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                raise ValueError("manifest must be an object")
            print(design_fingerprint(document))
            return 0
        except (OSError, ValueError) as exc:
            print(f"manifest: {exc}", file=sys.stderr)
            return 1
    result = check_manifest(args.manifest, args.stage, args.require_design_quality, args.require_system_context)
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"QA workflow {result['stage']}: {result['conclusion']}")
        print(json.dumps(result["summary"], ensure_ascii=False))
        for kind in ("errors", "failures", "gaps", "warnings"):
            for message in result.get(kind, []):
                print(f"{kind.upper()}: {message}")
        print("Only declared records are checked; semantic coverage and evidence authenticity require review.")
    return int(bool(result["errors"] or result["failures"]) or
               (args.require_complete and result["conclusion"] != "ready"))


if __name__ == "__main__":
    sys.exit(main())
