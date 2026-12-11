#!/usr/bin/env python3
"""Score JSON test designs against a fixed, isolated synthetic contract."""
import argparse
import importlib.util
import json
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--suite', default='inventory_sync', help='Evaluation suite under evals/')
    a = p.parse_args()
    try:
        path = Path(__file__).resolve().parents[2] / 'evals' / a.suite / 'engine.py'
        spec = importlib.util.spec_from_file_location('eval_engine', path)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        result = engine.score(json.loads(a.candidate.read_text(encoding='utf-8')))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(not result['passed'])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
