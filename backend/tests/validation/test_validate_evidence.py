import unittest

from app.validation.evidence import check_evidence


def example():
    return dict(summary="In 2026, Sunday 99 finished 1st with 1,200.30 points [1].",
                explanation="A supplied 200.10 and B added 1,000.20.", display=1,
                evidence=[
                    dict(id=1, columns=["Team", "Points"], rows=[["Sunday 99", 1200.3]]),
                    dict(id=2, columns=["Player", "Contribution"], rows=[["A", 200.1], ["B", 1000.2]])],
                support=[dict(id=2, title="Top 2 contributors", sum_column="Contribution",
                              total_column="Points")])


class EvidenceTests(unittest.TestCase):
    def test_reconciled_breakdown(self):
        report = example()
        self.assertEqual(check_evidence(report)[0], "verified")
        report["evidence"][1]["rows"][0][1] = 199
        self.assertEqual(check_evidence(report)[0], "failed")

    def test_truncated_breakdown(self):
        report = example()
        report["evidence"][1].update(truncated=True, rows=[["A", 200.1]])
        report["explanation"] = ""
        self.assertEqual(check_evidence(report)[0], "partial")

    def test_unsupported_numbers(self):
        for key in ("summary", "explanation", "caveats"):
            with self.subTest(key=key):
                report = example()
                report[key] = "Sunday 99 added 567.89 points."
                self.assertEqual(check_evidence(report)[0], "failed")
        self.assertEqual(check_evidence(dict(example(), summary="They scored 2025 points."))[0], "failed")

    def test_bad_references(self):
        for key, value in [("display", 8), ("support", [{"id": 1}]), ("support", [{"id": 8}]),
                           ("support", [{"id": 2, "sum_column": "X", "total_column": "Points"}])]:
            with self.subTest(key=key, value=value):
                report = example()
                report[key] = value
                self.assertEqual(check_evidence(report)[0], "failed")

    def test_numbers_and_labels(self):
        report = dict(summary="M17 and the 49ers had 51.2% in 2024–26, down −3.14 [2].",
                      evidence=[dict(id=1, columns=["Share", "Change"], rows=[[0.5123, -3.142]])])
        self.assertEqual(check_evidence(report)[0], "verified")
        report["summary"] = "Projected change of -3.14."
        self.assertEqual(check_evidence(report)[0], "estimated")
        report["summary"] = "A gain of +3.14."
        self.assertEqual(check_evidence(report)[0], "failed")

    def test_empty_and_malformed(self):
        self.assertEqual(check_evidence({})[0], "insufficient")
        for value in (None, float("inf"), "invalid"):
            report = example()
            report["evidence"][1]["rows"][1][1] = value
            self.assertEqual(check_evidence(report)[0], "failed")
