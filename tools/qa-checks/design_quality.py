"""Schema v2 design obligations. Uses the workflow validator; performs no I/O."""
DIMENSIONS = {"normal", "boundary", "negative", "lifecycle", "timing",
              "isolation", "downstream", "capacity"}
PRIORITIES = {"P0", "P1", "P2", "P3"}
OPERATORS = {"eq", "ne", "lt", "le", "gt", "ge", "contains", "absent", "matches"}


def validate_design(v, manifest, sources):
    design = v.obj(manifest.get("design"), "design", ("rules", "risks", "dimensions"))
    registries = {}
    for name, keys in (("rules", ("id", "statement", "source_ids", "status")),
                       ("risks", ("id", "impact", "priority")),
                       ("dimensions", ("id", "applicable", "reason"))):
        rows = {}
        for i, item in enumerate(v.array(design.get(name), "design." + name)):
            where = f"design.{name}[{i}]"
            row = v.obj(item, where, keys)
            identifier = v.register(row, where)
            rows[identifier] = row
            if name == "rules":
                v.string(row.get("statement"), where + ".statement")
                v.references(row.get("source_ids"), sources, where + ".source_ids")
                if row.get("status") not in ("confirmed", "unresolved"):
                    v.error(where, "status must be confirmed or unresolved")
                if row.get("status") == "unresolved":
                    v.gaps.append(where + ": independent expectation unresolved")
            elif name == "risks":
                v.string(row.get("impact"), where + ".impact")
                if not isinstance(row.get("priority"), str) or row["priority"] not in PRIORITIES:
                    v.error(where, "priority must be P0/P1/P2/P3")
            else:
                if identifier not in DIMENSIONS:
                    v.error(where, "unknown coverage dimension")
                if type(row.get("applicable")) is not bool:
                    v.error(where, "applicable must be boolean")
                v.string(row.get("reason"), where + ".reason")
        if not rows:
            v.error("design." + name, "must not be empty")
        registries[name] = rows
    for missing in sorted(DIMENSIONS - registries["dimensions"].keys()):
        v.error("design.dimensions", "missing applicability decision: " + missing)

    covered = {name: set() for name in registries}
    for i, case in enumerate(manifest.get("cases", []) if isinstance(manifest.get("cases"), list) else []):
        if not isinstance(case, dict):
            continue  # The base validator reports malformed cases.
        where = f"cases[{i}].quality"
        q = v.obj(case.get("quality"), where, ("rule_ids", "risk_ids", "dimension_ids", "priority",
                  "preconditions", "steps", "assertions", "failure_probe", "cleanup"))
        for name, field in (("rules", "rule_ids"), ("risks", "risk_ids"), ("dimensions", "dimension_ids")):
            refs = v.references(q.get(field), registries[name], where + "." + field)
            covered[name].update(refs)
            if name == "dimensions":
                for ref in refs:
                    if registries[name][ref].get("applicable") is not True:
                        v.error(where, "case references excluded dimension " + ref)
        priority = q.get("priority")
        if not isinstance(priority, str) or priority not in PRIORITIES:
            v.error(where, "priority must be P0/P1/P2/P3")
        else:
            for risk_id in q.get("risk_ids", []) if isinstance(q.get("risk_ids"), list) else []:
                risk = registries["risks"].get(risk_id) if isinstance(risk_id, str) else None
                rp = risk.get("priority") if risk else None
                if isinstance(rp, str) and rp in PRIORITIES and priority > rp:
                    v.error(where, "case priority understates risk " + risk_id)
        for field in ("preconditions", "failure_probe", "cleanup"):
            v.string(q.get(field), where + "." + field)
        steps = v.array(q.get("steps"), where + ".steps")
        if not steps:
            v.error(where, "steps must not be empty")
        for j, step in enumerate(steps):
            v.string(step, f"{where}.steps[{j}]")
        assertions = v.array(q.get("assertions"), where + ".assertions")
        if not assertions:
            v.error(where, "assertions must not be empty")
        for j, assertion in enumerate(assertions):
            aw = f"{where}.assertions[{j}]"
            a = v.obj(assertion, aw, ("target", "operator", "expected", "observation"))
            for field in ("target", "observation"):
                v.string(a.get(field), aw + "." + field)
            if not isinstance(a.get("operator"), str) or a["operator"] not in OPERATORS:
                v.error(aw, "invalid assertion operator")
            if "expected" not in a:
                v.error(aw, "expected is required (null, false and zero are valid explicit values)")
    for name, rows in registries.items():
        required = {key for key, row in rows.items()
                    if name != "dimensions" or row.get("applicable") is True}
        for missing in sorted(required - covered[name]):
            v.gaps.append(f"design.{name} {missing}: no case")
    return {"rules": len(registries["rules"]), "risks": len(registries["risks"]),
            "dimensions_applicable": sum(r.get("applicable") is True for r in registries["dimensions"].values()),
            "rules_covered": len(covered["rules"]), "risks_covered": len(covered["risks"])}
