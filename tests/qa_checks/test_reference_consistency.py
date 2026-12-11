"""Synthetic assertion strategies for reference-entry selection requirements.

Independent fixture contract: both entries include active/draft, exclude disabled;
IDs and names must match this fixture. This does not score an agent or inspect UI.
"""
import copy
import unittest


SOURCE = [
    {'id': 'P-A', 'status': 'active', 'name': 'Alpha'},
    {'id': 'P-D', 'status': 'draft', 'name': 'Draft'},
    {'id': 'P-X', 'status': 'disabled', 'name': 'Disabled'},
]
EXPECTED = {'P-A': 'Alpha', 'P-D': 'Draft'}


def conforms(entries):
    """Read all pages; detect wrong identities/fields and duplicate records."""
    for pages in entries:
        rows = [row for page in pages for row in page]
        if len(rows) != len(EXPECTED):
            return False
        if {row['id']: row['name'] for row in rows} != EXPECTED:
            return False
    return True


class ReferenceConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.good = [[copy.deepcopy(SOURCE[:1]), copy.deepcopy(SOURCE[1:2])]
                     for _ in range(2)]

    def test_valid_data_across_pages_and_order(self):
        self.assertTrue(conforms(self.good))
        self.assertTrue(conforms([list(reversed(pages)) for pages in self.good]))

    def test_extra_filter_is_detected_despite_same_first_page(self):
        bad = [self.good[0][:1], self.good[1]]
        self.assertEqual(bad[0][0], bad[1][0])  # A first-screen check misses it.
        self.assertFalse(conforms(bad))

    def test_equal_totals_do_not_prove_equal_membership(self):
        bad = copy.deepcopy(self.good)
        bad[0][1] = [copy.deepcopy(SOURCE[2])]
        self.assertEqual(sum(map(len, bad[0])), sum(map(len, bad[1])))
        self.assertFalse(conforms(bad))

    def test_two_entries_can_share_the_same_wrong_filter(self):
        bad = [self.good[0][:1], self.good[1][:1]]
        self.assertEqual(bad[0], bad[1])
        self.assertFalse(conforms(bad))

    def test_same_ids_with_wrong_field_or_duplicate_are_rejected(self):
        bad = copy.deepcopy(self.good)
        bad[0][1][0]['name'] = 'Wrong source value'
        self.assertFalse(conforms(bad))
        bad = copy.deepcopy(self.good)
        bad[0][1] = copy.deepcopy(bad[0][0])
        self.assertFalse(conforms(bad))

    def test_different_raw_parameters_can_have_equivalent_effects(self):
        # Synthetic API default is exactly the confirmed allowed statuses.
        def query(params):
            allowed = params.get('statuses', ('active', 'draft'))
            return [[copy.deepcopy(row) for row in SOURCE if row['status'] in allowed]]
        self.assertTrue(conforms([query({}), query({'statuses': ('active', 'draft')})]))


if __name__ == '__main__':
    unittest.main()
