import unittest

from computecheck.core import assess


class AssessmentTests(unittest.TestCase):
    def test_fixed_team_can_be_correct_or_incorrect(self):
        self.assertEqual(assess(3, [4, 4], 2), "mismatch")
        self.assertEqual(assess(4, [4, 4], 2), "match")
        self.assertEqual(assess(8, [8], 1), "match")

    def test_never_votes_away_disagreement_or_missing_data(self):
        for counts in ([], [3], [3, 3, 3], [3, 4], [2, 4]):
            with self.subTest(counts=counts):
                self.assertEqual(assess(3, counts, 2), "inconclusive")

    def test_unusable_counts_cannot_pass(self):
        for value in (None, 1.0, True, "1", 0, -1):
            with self.subTest(value=value):
                self.assertEqual(assess(1, [value], 1), "inconclusive")
        self.assertEqual(assess(0, [4], 1), "inconclusive")
        self.assertEqual(assess(4, [], 0), "inconclusive")
