import unittest

from app.validation.evidence import check_evidence


def assess(summary, columns=None, rows=None):
    table = dict(id=1, columns=columns or ["Team", "Points", "Rank"],
                 rows=rows or [["Bears", 123.54, 1], ["Blue Bears", 85, 2]])
    return check_evidence(dict(summary=summary, evidence=[table], display=1))[0]


class AttributionTests(unittest.TestCase):
    def test_swapped_scores_and_unrelated_rank(self):
        self.assertEqual(assess("Bears scored 85 points."), "failed")
        self.assertEqual(assess("Blue Bears posted 123.54 pts."), "failed")
        self.assertEqual(assess("Bears scored 1 point."), "failed")

    def test_match_longest_name_and_allow_rounding(self):
        self.assertEqual(assess("**Blue Bears** scored 85 points. Bears scored 123.5 points."), "verified")

    def test_repeated_player(self):
        columns = ["player_name", "fantasy_points"]
        rows = [["A. Brown", 15], ["A. Brown", 4], ["Jones", 23]]
        self.assertEqual(assess("A. Brown put up 4 fantasy points.", columns, rows), "verified")
        self.assertEqual(assess("A. Brown recorded 23 points.", columns, rows), "failed")

    def test_ambiguous_scores_and_joint_subjects(self):
        self.assertEqual(assess("Bears and Blue Bears scored 123.54 points."), "verified")
        self.assertEqual(assess("Bears posted 1 point.", ["Team", "PF", "Score"]), "verified")
