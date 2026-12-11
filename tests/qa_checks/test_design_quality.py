"""Synthetic behavioral checks for v2 obligations, not business acceptance evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'tools/qa-checks/workflow_check.py'
spec = importlib.util.spec_from_file_location('quality_workflow', SCRIPT)
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


class DesignQualityTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'workflow.json'
        self.m = json.loads((ROOT / 'skills/qa-workflow/references/design-v2-example.json').read_text())
        (self.root / 'design-v2-source.md').write_text('Synthetic source only')
        (self.root / 'review.md').write_text('Synthetic review only')
        self.m['evidence'] = [{'id':'EV-REVIEW', 'kind':'review', 'reference':'review.md',
                               'revision':copy.deepcopy(self.m['revisions'])}]
        self.approve()

    def approve(self):
        self.m['coverage_review'] = {'status':'passed', 'reviewer':'fixture-reviewer',
                                    'evidence':['EV-REVIEW'],
                                    'design_sha256':workflow.design_fingerprint(self.m)}

    def check(self, stage='design'):
        self.path.write_text(json.dumps(self.m))
        return workflow.check_manifest(self.path, stage)

    def test_valid_design_ready_but_execution_not_ready(self):
        self.assertEqual('ready', self.check()['conclusion'])
        self.assertEqual('pending', self.check('deliver')['conclusion'])

    def test_declared_rule_without_case_is_gap(self):
        self.m['design']['rules'].append({'id':'RULE-EMPTY', 'statement':'Empty input accepted',
            'source_ids':['SRC-LIMIT'], 'status':'confirmed'})
        self.approve()
        self.assertTrue(any('RULE-EMPTY: no case' in x for x in self.check()['gaps']))

    def test_risk_and_dimension_cannot_be_silently_uncovered(self):
        self.m['design']['risks'].append({'id':'RISK-NEW','impact':'Wrong empty count','priority':'P2'})
        self.m['design']['dimensions'][3] = {'id':'lifecycle','applicable':True,'reason':'New stateful path'}
        self.approve()
        result = self.check()
        self.assertTrue(any('RISK-NEW: no case' in x for x in result['gaps']))
        self.assertTrue(any('lifecycle: no case' in x for x in result['gaps']))

    def test_rule_uncertainty_never_ready(self):
        self.m['design']['rules'][0]['status'] = 'unresolved'
        self.approve()
        self.assertEqual('pending', self.check()['conclusion'])

    def test_missing_dimension_decision_is_error(self):
        self.m['design']['dimensions'].pop()
        self.approve()
        self.assertTrue(any('missing applicability decision' in x for x in self.check()['errors']))

    def test_case_cannot_claim_excluded_dimension(self):
        self.m['cases'][0]['quality']['dimension_ids'].append('timing')
        self.approve()
        self.assertTrue(any('excluded dimension' in x for x in self.check()['errors']))

    def test_empty_design_and_case_obligations_fail(self):
        for field in ('preconditions','steps','assertions','failure_probe','cleanup','rule_ids','risk_ids'):
            with self.subTest(field=field):
                old = copy.deepcopy(self.m)
                q = self.m['cases'][0]['quality']
                q[field] = [] if isinstance(q[field],list) else ''
                self.approve()
                self.assertEqual('failed', self.check()['conclusion'])
                self.m = old

    def test_assertion_needs_expected_and_observation(self):
        for field in ('expected', 'observation', 'target', 'operator'):
            with self.subTest(field=field):
                old = copy.deepcopy(self.m)
                del self.m['cases'][0]['quality']['assertions'][0][field]
                self.approve()
                self.assertEqual('failed', self.check()['conclusion'])
                self.m = old

    def test_zero_false_null_empty_are_explicit_expectations(self):
        for expected in (0,False,None,'',[],{}):
            with self.subTest(expected=expected):
                self.m['cases'][0]['quality']['assertions'][0]['expected'] = expected
                self.approve()
                self.assertEqual('ready', self.check()['conclusion'])

    def test_priority_cannot_understate_covered_risk(self):
        self.m['cases'][0]['quality']['priority'] = 'P3'
        self.approve()
        self.assertTrue(any('understates' in x for x in self.check()['errors']))

    def test_assertion_and_rule_changes_invalidate_approval(self):
        for change in ('assertion','rule','probe'):
            with self.subTest(change=change):
                old = copy.deepcopy(self.m)
                if change == 'assertion':
                    self.m['cases'][0]['quality']['assertions'][0]['expected'] = 'changed'
                elif change == 'probe':
                    self.m['cases'][0]['quality']['failure_probe'] = 'New fault model'
                else:
                    self.m['design']['rules'][0]['statement'] = 'New business rule'
                self.assertEqual('pending', self.check()['conclusion'])
                self.m = old

    def test_legacy_cannot_smuggle_unchecked_quality(self):
        self.m['schema_version'] = 1
        self.approve()
        self.assertTrue(any('require schema_version 2' in x for x in self.check()['errors']))

    def test_strict_quality_gate_rejects_legacy_but_reader_keeps_compatibility(self):
        self.m['schema_version'] = 1
        del self.m['design']
        self.m.pop('system_context', None)
        for case in self.m['cases']:
            del case['quality']
        self.approve()
        self.assertEqual('ready', self.check()['conclusion'])
        result = workflow.check_manifest(self.path, 'design', require_design_quality=True)
        self.assertEqual('failed', result['conclusion'])
        self.assertTrue(any('requires v2' in x for x in result['errors']))

    def test_malformed_quality_has_errors_not_tracebacks(self):
        for value in (None, [], 4, {'assertions':[None]}, {'risk_ids':[{}]}):
            with self.subTest(value=value):
                self.m['cases'][0]['quality'] = value
                self.approve()
                self.assertEqual('failed', self.check()['conclusion'])

    def test_malformed_design_and_cases_do_not_crash_approval_check(self):
        original = copy.deepcopy(self.m)
        for key, values in (('design', (None, [], {'rules':[None]})), ('cases', (None, {}, [None]))):
            for value in values:
                with self.subTest(key=key, value=value):
                    self.m = copy.deepcopy(original)
                    self.m[key] = value
                    self.assertEqual('failed', self.check()['conclusion'])

    def test_unknown_rule_reference_and_duplicate_id(self):
        self.m['cases'][0]['quality']['rule_ids'] = ['MISSING']
        self.m['design']['risks'][0]['id'] = 'RULE-LIMIT'
        self.approve()
        errors = self.check()['errors']
        self.assertTrue(any('unknown reference MISSING' in x for x in errors))
        self.assertTrue(any('duplicate id' in x for x in errors))

    def test_sample_cli_remains_pending_and_strict_blocks(self):
        path = ROOT / 'skills/qa-workflow/references/design-v2-example.json'
        cmd = [sys.executable,str(SCRIPT),'--manifest',str(path),'--stage','design','--json']
        result = subprocess.run(cmd,capture_output=True,text=True)
        self.assertEqual(0,result.returncode,result.stderr)
        self.assertEqual('pending',json.loads(result.stdout)['conclusion'])
        strict = subprocess.run(cmd+['--require-complete'],capture_output=True,text=True)
        self.assertEqual(1,strict.returncode)

    def test_concrete_assertions_detect_faults_that_success_only_misses(self):
        # Independent synthetic contract: <=100 accepted, >100 rejected with zero writes.
        def correct(n):
            return {'status':'accepted','written':n} if n <= 100 else {'status':'rejected','written':0}
        def off_by_one(n):
            return {'status':'accepted','written':n} if n < 100 else {'status':'rejected','written':0}
        def partial_write(n):
            return {'status':'rejected','written':100} if n > 100 else correct(n)
        def contract_passes(implementation):
            for case in self.m['cases']:
                n = int(case['id'].split('-')[1])
                actual = implementation(n)
                for assertion in case['quality']['assertions']:
                    field = assertion['target'].split('.')[1]
                    if actual[field] != assertion['expected']:
                        return False
            return True
        self.assertTrue(contract_passes(correct))
        self.assertFalse(contract_passes(off_by_one))
        self.assertFalse(contract_passes(partial_write))
        # Checking only rejection would accept a damaging partial write.
        self.assertEqual('rejected',partial_write(101)['status'])


if __name__ == '__main__':
    unittest.main()
