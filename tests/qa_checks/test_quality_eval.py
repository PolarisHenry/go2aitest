"""Evaluation validity: incorrect expected values cannot earn mutation credit."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[2] / 'evals/inventory_sync/engine.py'
spec = importlib.util.spec_from_file_location('eval_engine', path)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


def event(version, quantity, tenant='A'):
    return {'tenant': tenant, 'sku': 'SKU', 'version': version, 'quantity': quantity}


class QualityEvaluationTest(unittest.TestCase):
    def test_fault_models_differ_from_independent_contract(self):
        probes = {
            'zero_rejected': [[event(1, 0)]],
            'stale_overwrite': [[event(2, 10)], [event(1, 9)]],
            'tenant_collision': [[event(1, 1, 'A'), event(1, 2, 'B')]],
            'partial_commit': [[event(1, 2), event(1, -1, 'B')]],
            'snapshot_as_delta': [[event(1, 10)], [event(2, 3)]],
            'equal_version_overwrite': [[event(1, 10)], [event(1, 99)]],
        }
        for fault, batches in probes.items():
            with self.subTest(fault=fault):
                self.assertNotEqual(engine.evaluate(batches), engine.evaluate(batches, fault))

    def test_wrong_expectation_cannot_receive_credit(self):
        c = {'cases': [{'id': 'BAD', 'batches': [[event(1, 0)]], 'expected': {'rows': [], 'results': ['rejected']}}]}
        result = engine.score(c)
        self.assertEqual(0, result['correct_expectations'])
        self.assertEqual(0, result['mutants_detected'])
        self.assertFalse(result['passed'])

    def test_single_happy_path_cannot_pass(self):
        batches = [[event(1, 10)]]
        result = engine.score({'cases': [{'id': 'HAPPY', 'batches': batches, 'expected': engine.evaluate(batches)}]})
        self.assertFalse(result['passed'])
        self.assertEqual(0, result['mutants_detected'])

    def test_empty_sequence_and_whitespace_identity_follow_contract(self):
        candidate = {'cases': [{'id': 'EMPTY', 'batches': [], 'expected': {'rows': [], 'results': []}}]}
        self.assertEqual(1, engine.score(candidate)['correct_expectations'])
        e = event(1, 1, ' ')
        self.assertEqual([e], engine.evaluate([[e]])['rows'])

    def test_oracle_preserves_atomicity_and_treats_boolean_as_invalid(self):
        self.assertEqual({'rows': [], 'results': ['rejected']}, engine.evaluate([[event(1, 10), event(2, False)]]))
        self.assertEqual({'rows': [], 'results': ['accepted']}, engine.evaluate([[]]))


if __name__ == '__main__':
    unittest.main()
