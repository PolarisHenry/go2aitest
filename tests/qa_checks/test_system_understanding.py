"""Source freshness and indexing behavior in isolated temporary repositories."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[2] / 'tools/qa-checks'
sys.path.insert(0, str(TOOLS))
import source_atlas as atlas
import system_context
import workflow_check


class AtlasTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.repo = self.root / 'backend' / 'demo'
        self.repo.mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True, capture_output=True)
        (self.repo / 'main.go').write_text('package main\nfunc Run() {}\n')
        self.state = {'revision': 'a' * 40, 'branch': 'test', 'dirty': True}

    def test_inventory_includes_untracked_source_but_excludes_sensitive_and_generated(self):
        (self.repo / 'conf.json').write_text('{"password":"DO_NOT_INDEX"}')
        (self.repo / 'x.pb.go').write_text('generated')
        (self.repo / 'x.proto').write_text('message Order {}')
        (self.repo / 'linked.go').symlink_to(self.repo / 'main.go')
        self.assertEqual(['main.go', 'x.proto'], atlas.source_files(self.repo))

    def test_lexical_metadata_not_source_dump_and_not_call_graph(self):
        raw = b'package x\nimport "example.com/service"\nfunc Push() {\n secret := "DO_NOT_COPY"\n db.Table("t_orders")\n r.POST("/orders/", Push)\n}\n'
        row = atlas.lexical_record('backend/demo', 'service.go', raw)
        self.assertEqual([{'name': 'Push', 'line': 3}], row['symbols'])
        self.assertIn('t_orders', row['table_hints'])
        self.assertEqual('/orders/', row['route_hints'][0]['path_fragment'])
        self.assertNotIn('DO_NOT_COPY', json.dumps(row))

    def test_python_symbols_and_single_level_repo_discovery(self):
        single = self.root / 'py-app'
        single.mkdir()
        subprocess.run(['git', 'init', '-q', str(single)], check=True, capture_output=True)
        (single / 'app.py').write_text('class OrderService:\n    pass\nasync def redeem_batch(items):\n    return items\n')
        discovered = [p.relative_to(self.root).as_posix() for p in atlas.discover(self.root)]
        self.assertEqual(['backend/demo', 'py-app'], sorted(discovered))
        row = atlas.lexical_record('py-app', 'app.py', (single / 'app.py').read_bytes())
        self.assertEqual(
            [{'name': 'OrderService', 'line': 1}, {'name': 'redeem_batch', 'line': 3}],
            row['symbols'],
        )

    def test_changed_file_with_same_head_invalidates_index(self):
        with patch.object(atlas, 'repo_state', return_value=self.state):
            index = atlas.build(self.root)
            self.assertEqual([], atlas.check(index))
            (self.repo / 'main.go').write_text('package main\nfunc Changed() {}\n')
            self.assertTrue(any('content changed' in e for e in atlas.check(index)))

    def test_added_and_removed_source_invalidate_index(self):
        with patch.object(atlas, 'repo_state', return_value=self.state):
            index = atlas.build(self.root)
            (self.repo / 'new.go').write_text('package main')
            self.assertTrue(atlas.check(index))
            (self.repo / 'new.go').unlink()
            (self.repo / 'main.go').unlink()
            self.assertTrue(atlas.check(index))

    def test_dependency_manifests_and_parent_workspace_are_tracked(self):
        (self.repo / 'go.mod').write_text('module example.com/demo\n')
        workspace = self.root / 'backend/go.work'
        workspace.write_text('use ./demo\n')
        with patch.object(atlas, 'repo_state', return_value=self.state):
            index = atlas.build(self.root)
            self.assertIn('go.mod', [r['path'] for r in index['files']])
            workspace.write_text('use ./other\n')
            self.assertTrue(any('workspace dependency' in x for x in atlas.check(index)))

    def test_dirty_content_change_during_build_is_rejected(self):
        (self.repo / 'z.go').write_text('package main\nfunc Z() {}\n')
        original = atlas.lexical_record

        def mutate(repo, name, raw):
            row = original(repo, name, raw)
            if name == 'z.go':
                (self.repo / 'main.go').write_text('package main\nfunc ChangedDuringBuild() {}\n')
            return row

        with patch.object(atlas, 'repo_state', return_value=self.state), \
                patch.object(atlas, 'lexical_record', side_effect=mutate):
            with self.assertRaisesRegex(ValueError, 'source changed during indexing'):
                atlas.build(self.root)

    def test_curated_map_checks_anchors_without_claiming_full_file_set(self):
        with patch.object(atlas, 'repo_state', return_value=self.state):
            index = atlas.build(self.root)
            index['kind'] = 'curated_navigation_only'
            (self.repo / 'new.go').write_text('package main')
            self.assertEqual([], atlas.check(index))
            (self.repo / 'main.go').write_text('package main\nfunc Different() {}')
            self.assertTrue(atlas.check(index))

    def test_query_reports_truncation_and_searches_symbols(self):
        row = atlas.lexical_record('backend/demo', 'a.go', b'func Approve() {}')
        result = atlas.query({'files': [row, {**row, 'path': 'b.go'}]}, 'Approve', 1)
        self.assertEqual(2, result['total_candidates'])
        self.assertTrue(result['truncated'])


class ContextTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        (self.root / 'flow.md').write_text('Synthetic flow record')
        self.source = self.repo / 'source.go'
        self.source.write_text('package x\nfunc Approve() {}\n')
        self.m = {
            'cases': [{'id': 'TC-1'}],
            'system_context': {
                'mode': 'repository',
                'reference': 'flow.md',
                'repository_paths': {'backend': 'repo'},
                'anchors': [{
                    'id': 'ANCHOR-1',
                    'repo': 'backend',
                    'path': 'source.go',
                    'line': 2,
                    'sha256': hashlib.sha256(self.source.read_bytes()).hexdigest(),
                }],
                'flows': [{
                    'id': 'FLOW-1',
                    'entry': 'Synthetic approval',
                    'anchor_ids': ['ANCHOR-1'],
                    'consumer': 'Synthetic state reader',
                    'case_ids': ['TC-1'],
                }],
                'unresolved': [],
            },
        }

    def check(self, head='a' * 40):
        v = workflow_check.Validator(self.root, 'design')
        v.revisions = {'backend': 'a' * 40}

        def run(argv, **kwargs):
            return type('Result', (), {'stdout': str(self.repo) if '--show-toplevel' in argv else head})()

        with patch.object(system_context.subprocess, 'run', side_effect=run):
            system_context.validate_context(v, self.m, True)
        return v

    def test_current_flow_and_source_are_accepted(self):
        v = self.check()
        self.assertEqual([], v.errors)
        self.assertEqual([], v.gaps)

    def test_worktree_change_and_checkout_change_remain_gaps(self):
        self.source.write_text('package x\nfunc NewApprove() {}\n')
        v = self.check('b' * 40)
        self.assertTrue(any('content changed' in x for x in v.gaps))
        self.assertTrue(any('baseline changed' in x for x in v.gaps))

    def test_wrong_line_unknown_anchor_and_unmapped_case_block(self):
        self.m['system_context']['anchors'][0]['line'] = 900
        self.m['system_context']['flows'][0]['anchor_ids'] = ['MISSING']
        self.m['system_context']['flows'][0]['case_ids'] = []
        v = self.check()
        self.assertTrue(any('line beyond' in x for x in v.errors))
        self.assertTrue(any('unknown reference' in x for x in v.errors))
        self.assertTrue(any('no impact flow' in x for x in v.gaps))

    def test_anchor_cannot_escape_repository(self):
        self.m['system_context']['anchors'][0]['path'] = '../flow.md'
        self.assertTrue(any('invalid source' in x for x in self.check().errors))

    def test_missing_context_is_required_and_unknowns_cannot_pass(self):
        self.m['system_context']['unresolved'] = ['Downstream owner not yet located']
        self.assertTrue(any('unresolved' in x for x in self.check().gaps))
        del self.m['system_context']
        self.assertTrue(self.check().errors)

    def test_real_cli_requires_current_repository_context_end_to_end(self):
        workspace = TOOLS.parents[1]
        cli_repo = self.root / 'cli_repo'
        cli_repo.mkdir()
        target_file = cli_repo / 'service.py'
        target_file.write_text('def redeem(items):\n    return len(items)\n', encoding='utf-8')
        subprocess.run(['git', 'init', '-q', str(cli_repo)], check=True)
        subprocess.run(['git', '-C', str(cli_repo), 'add', 'service.py'], check=True)
        subprocess.run(
            ['git', '-C', str(cli_repo), '-c', 'user.name=test', '-c', 'user.email=test@example.com', 'commit', '-q', '-m', 'init'],
            check=True,
        )
        baseline = subprocess.run(['git', '-C', str(cli_repo), 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()

        m = json.loads((workspace / 'skills/qa-workflow/references/design-v2-example.json').read_text(encoding='utf-8'))
        (self.root / 'design-v2-source.md').write_text('Synthetic independent source')
        m['revisions'] = {'workspace': baseline}
        m['evidence'] = [{'id': 'EV-R', 'kind': 'review', 'reference': 'flow.md', 'revision': m['revisions']}]
        m['system_context'] = {
            'mode': 'repository',
            'reference': 'flow.md',
            'repository_paths': {'workspace': str(cli_repo)},
            'anchors': [{
                'id': 'CODE-CLI',
                'repo': 'workspace',
                'path': 'service.py',
                'line': 1,
                'sha256': hashlib.sha256(target_file.read_bytes()).hexdigest(),
            }],
            'flows': [{
                'id': 'FLOW-CLI',
                'entry': 'Local batch service',
                'consumer': 'Local design verification',
                'anchor_ids': ['CODE-CLI'],
                'case_ids': [c['id'] for c in m['cases']],
            }],
            'unresolved': [],
        }

        def approve():
            m['coverage_review'] = {
                'status': 'passed',
                'reviewer': 'synthetic-independent-reviewer',
                'evidence': ['EV-R'],
                'design_sha256': workflow_check.design_fingerprint(m),
            }
            (self.root / 'workflow.json').write_text(json.dumps(m), encoding='utf-8')

        approve()
        argv = [
            sys.executable, str(TOOLS / 'workflow_check.py'),
            '--manifest', str(self.root / 'workflow.json'),
            '--stage', 'design', '--require-design-quality', '--require-system-context', '--require-complete', '--json',
        ]
        good = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(0, good.returncode, good.stdout + good.stderr)
        m['system_context']['anchors'][0]['sha256'] = '0' * 64
        approve()  # Even a fresh approval hash must not hide stale source contents.
        bad = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(1, bad.returncode, bad.stdout + bad.stderr)
        self.assertEqual('pending', json.loads(bad.stdout)['conclusion'])

    def test_isolated_mode_cannot_hide_unresolved_or_invalid_unknowns(self):
        self.m['system_context'] = {
            'mode': 'isolated',
            'reference': 'flow.md',
            'reason': 'Local synthetic check',
            'unresolved': ['Critical independent expectation unclear'],
        }
        self.assertTrue(any('unresolved' in x for x in self.check().gaps))
        self.m['system_context']['unresolved'] = 'invalid array'
        self.assertTrue(any('must be an array' in x for x in self.check().errors))

    def test_synthetic_exception_cannot_claim_repository_flow(self):
        self.m['system_context']['mode'] = 'isolated'
        self.m['system_context']['reason'] = 'Synthetic example'
        self.assertTrue(any('cannot claim' in x for x in self.check().errors))


if __name__ == '__main__':
    unittest.main()
