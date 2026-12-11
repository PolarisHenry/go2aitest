"""Synthetic evidence provenance counterexamples; no business services are accessed."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

import test_workflow_check as legacy_fixture
import test_design_quality as quality_fixture

workflow = legacy_fixture.workflow
SCRIPT = legacy_fixture.SCRIPT


class EvidenceMethodsTest(unittest.TestCase):
    def setUp(self):
        # Reuse setup, not inheritance: existing suites are not executed twice.
        quality_fixture.DesignQualityTest.setUp(self)
        (self.root / 'run.txt').write_text('Synthetic local execution only.\n')
        self.m['evidence'].append({
            'id': 'EV-X', 'kind': 'execution', 'method': 'unit',
            'reference': 'run.txt', 'revision': copy.deepcopy(self.m['revisions'])})
        for case in self.m['cases']:
            case['review'] = {'status': 'passed', 'evidence_ids': ['EV-REVIEW']}
            case['whitebox'] = {'status': 'passed', 'evidence_ids': ['EV-X']}
            for stage in ('api', 'ui'):
                case[stage] = {'status': 'skipped', 'required': False,
                               'reason': 'Synthetic pure function has no service or UI boundary'}
        self.approve()

    def approve(self):
        quality_fixture.DesignQualityTest.approve(self)

    def check(self, stage='deliver'):
        self.path.write_text(json.dumps(self.m))
        return workflow.check_manifest(self.path, stage)

    def execution(self):
        return self.m['evidence'][1]

    def use_for(self, stage, method, kind='execution'):
        self.m['evidence'].append({
            'id': 'EV-TARGET', 'kind': kind, 'method': method,
            'reference': 'run.txt', 'revision': copy.deepcopy(self.m['revisions'])})
        self.m['cases'][0][stage] = {
            'status': 'passed', 'required': True, 'evidence_ids': ['EV-TARGET']}
        self.approve()

    def assertMethodError(self, stage='deliver'):
        result = self.check(stage)
        self.assertEqual('failed', result['conclusion'], result)
        self.assertTrue(any('method' in e for e in result['errors']), result)

    def test_sql_whitebox_and_valid_ui_api_are_accepted(self):
        self.execution()['method'] = 'sql'
        self.assertEqual('ready', self.check()['conclusion'])
        self.use_for('ui', 'ui')
        self.assertEqual('ready', self.check()['conclusion'])
        self.m['evidence'][-1]['id'] = 'EV-UI'
        self.m['cases'][0]['ui']['evidence_ids'] = ['EV-UI']
        self.use_for('api', 'api')
        self.assertEqual('ready', self.check()['conclusion'])

    def test_sql_unit_mock_cannot_prove_ui_or_api(self):
        original = copy.deepcopy(self.m)
        for stage in ('ui', 'api'):
            for method in ('sql', 'unit', 'mock'):
                with self.subTest(stage=stage, method=method):
                    self.m = copy.deepcopy(original)
                    self.use_for(stage, method)
                    self.assertMethodError()

    def test_explicit_wrong_method_is_rejected_before_execution_stage(self):
        self.use_for('ui', 'sql')
        self.assertMethodError('design')

    def test_mixed_execution_anchor_and_sql_support_are_accepted(self):
        original = copy.deepcopy(self.m)
        for stage, method in (('ui', 'ui'), ('api', 'api'), ('api', 'integration')):
            with self.subTest(stage=stage, method=method):
                self.m = copy.deepcopy(original)
                self.execution()['method'] = 'sql'
                self.use_for(stage, method)
                self.m['cases'][0][stage]['evidence_ids'].append('EV-X')
                self.assertEqual('ready', self.check()['conclusion'])

    def test_valid_anchor_does_not_hide_unknown_auxiliary_method(self):
        self.use_for('ui', 'ui')
        self.execution()['method'] = 'made_up'
        self.m['cases'][0]['ui']['evidence_ids'].append('EV-X')
        self.assertMethodError()

    def test_v2_missing_method_keeps_active_stage_pending(self):
        del self.execution()['method']
        self.assertEqual('ready', self.check('design')['conclusion'])
        result = self.check('whitebox')
        self.assertEqual('pending', result['conclusion'], result)
        self.assertTrue(any('method' in gap for gap in result['gaps']), result)

    def test_failed_execution_also_needs_method(self):
        del self.execution()['method']
        self.m['cases'][0]['whitebox']['status'] = 'failed'
        result = self.check()
        self.assertEqual('failed', result['conclusion'], result)
        self.assertTrue(any('method' in gap for gap in result['gaps']), result)
        self.assertTrue(result['failures'], result)

    def test_blocked_ui_is_honest_pending_without_ui_evidence(self):
        self.m['cases'][0]['ui'] = {
            'status': 'blocked', 'required': True, 'reason': 'Synthetic login unavailable'}
        self.approve()
        result = self.check()
        self.assertEqual('pending', result['conclusion'], result)
        self.assertFalse(result['errors'], result)

    def test_unexecuted_pending_stage_does_not_require_method(self):
        self.m['cases'][0]['ui'] = {'status': 'pending', 'required': True}
        self.approve()
        self.assertEqual('pending', self.check()['conclusion'])
        self.assertEqual('ready', self.check('design')['conclusion'])

    def test_legacy_without_method_stays_compatible(self):
        del self.execution()['method']
        self.m['schema_version'] = 1
        del self.m['design']
        del self.m['system_context']
        for case in self.m['cases']:
            del case['quality']
        self.approve()
        self.assertEqual('ready', self.check()['conclusion'])
        self.use_for('ui', 'sql')
        self.assertMethodError()

    def test_unknown_or_nonstring_method_is_rejected_without_traceback(self):
        for method in ('browserish', '', None, [], {}, True, 2):
            with self.subTest(method=method):
                self.execution()['method'] = method
                self.assertMethodError()

    def test_review_evidence_cannot_claim_execution_method(self):
        self.m['evidence'][0]['method'] = 'ui'
        self.assertMethodError()

    def test_real_evidence_only_allows_observable_service_methods(self):
        original = copy.deepcopy(self.m)
        for method in ('api', 'ui', 'third_party', 'integration'):
            with self.subTest(valid=method):
                self.m = copy.deepcopy(original)
                stage = 'ui' if method == 'ui' else 'api'
                self.use_for(stage, method, 'real')
                self.assertEqual('ready', self.check()['conclusion'])
        for method in ('sql', 'unit', 'mock'):
            with self.subTest(invalid=method):
                self.m = copy.deepcopy(original)
                self.use_for('api', method, 'real')
                self.assertMethodError()

    def test_external_requires_third_party_anchor_not_integration_alone(self):
        self.m['scenarios'][0]['tags'] = ['external']
        self.use_for('api', 'integration', 'real')
        for case in self.m['cases']:
            case['api'] = copy.deepcopy(self.m['cases'][0]['api'])
        self.approve()
        self.assertMethodError()
        self.m['evidence'][-1]['method'] = 'third_party'
        self.assertEqual('ready', self.check()['conclusion'])

    def test_legacy_ui_passed_without_method_is_not_new_acceptance(self):
        # The old checker accepts generic execution as UI proof. No new field is
        # present, so rejection cannot be explained by an unknown-field error.
        self.m['cases'][0]['ui'] = {
            'status': 'passed', 'required': True, 'evidence_ids': ['EV-X']}
        for evidence in self.m['evidence']:
            evidence.pop('method', None)
        self.approve()
        result = self.check()
        self.assertEqual('pending', result['conclusion'], result)
        self.assertFalse(result['errors'], result)
        self.assertTrue(any('ui' in gap and 'method' in gap for gap in result['gaps']), result)

    def test_ui_anchor_with_unclassified_support_still_pending(self):
        self.use_for('ui', 'ui')
        del self.execution()['method']
        self.m['cases'][0]['ui']['evidence_ids'].append('EV-X')
        result = self.check()
        self.assertEqual('pending', result['conclusion'], result)
        self.assertFalse(result['errors'], result)
        self.assertTrue(any('ui' in gap and 'method' in gap for gap in result['gaps']), result)

    def test_external_receipt_does_not_relax_kind_for_auxiliary_sql(self):
        self.m['scenarios'][0]['tags'] = ['external']
        self.use_for('api', 'third_party', 'real')
        for case in self.m['cases']:
            case['api'] = copy.deepcopy(self.m['cases'][0]['api'])
        self.execution()['method'] = 'sql'
        self.m['cases'][0]['api']['evidence_ids'].append('EV-X')
        self.approve()
        result = self.check()
        self.assertEqual('failed', result['conclusion'], result)
        self.assertTrue(any('evidence kind' in error for error in result['errors']), result)

    def test_cli_strict_mode_blocks_missing_method_but_reports_pending(self):
        del self.execution()['method']
        self.check()
        command = [sys.executable, str(SCRIPT), '--manifest', str(self.path), '--json']
        normal = subprocess.run(command, capture_output=True, text=True)
        strict = subprocess.run(command + ['--require-complete'], capture_output=True, text=True)
        self.assertEqual(0, normal.returncode, normal.stderr)
        self.assertEqual('pending', json.loads(normal.stdout)['conclusion'])
        self.assertEqual(1, strict.returncode, strict.stderr)


if __name__ == '__main__':
    unittest.main()
