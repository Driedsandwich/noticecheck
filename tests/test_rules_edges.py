"""Edges of the Python rules that the parity notices do not reach. Run: python3 -m unittest discover -s tests"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baseline import extract  # noqa: E402


class RuleEdges(unittest.TestCase):
    def values(self, text):
        return [(d["date"], d["time"], d["timezone"], d["original"]) for d in extract(text)["deadlines"]]

    def test_date_without_a_time_or_zone(self):
        self.assertEqual(self.values("The application deadline is April 4, 2027 at noon."),
                         [("2027-04-04", None, None, "April 4, 2027")])

    def test_two_deadlines_in_one_sentence(self):
        text = "Applications close on April 4, 2027 and the portfolio deadline is April 9, 2027."
        self.assertEqual([value[0] for value in self.values(text)], ["2027-04-04", "2027-04-09"])
        self.assertEqual(len(extract(text)["conflicts"]), 1)

    def test_a_repeated_deadline_is_not_a_conflict(self):
        text = "The deadline is April 4, 2027.\nReminder: Applications close on April 4, 2027."
        self.assertEqual(len(extract(text)["deadlines"]), 2)
        self.assertEqual(extract(text)["conflicts"], [])

    def test_offsets_up_to_23_hours_are_compared_as_instants(self):
        text = "The deadline is April 4, 2027 at 23:00 UTC+{}:00.\nThe deadline is April 4, 2027 at 00:00 UTC."
        self.assertEqual(extract(text.format(23))["conflicts"], [])
        self.assertEqual(len(extract(text.format(24))["conflicts"]), 1)

    def test_enrolled_in_is_a_requirement_only_with_must_be(self):
        def student(text):
            return [e["value"] for e in extract(text)["eligibility"] if e["category"] == "student_status"]
        self.assertEqual(student("Applicants must be enrolled in a degree program."), ["enrolled_degree"])
        self.assertEqual(student("Tell us if you are enrolled in a language course."), [])

    def test_counts_and_experience_are_not_age_limits(self):
        text = ("Teams must have between 2 and 5 members. "
                "Applicants must have at least 2 years of experience. "
                "Submit a personal statement between 300 and 500 words.")
        self.assertEqual(extract(text)["eligibility"], [])
        quote = "Teams must have between 2 and 5 members aged 18-25."
        self.assertEqual(extract(quote)["eligibility"], [
            {"category": "age", "age_min": 18, "age_max": 25, "quote": quote},
        ])
        self.assertEqual(extract("Applicants must be at least 18 years of age.")["eligibility"][0]["age_min"], 18)


if __name__ == "__main__":
    unittest.main()
