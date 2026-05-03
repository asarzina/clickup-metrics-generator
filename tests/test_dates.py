from unittest import TestCase

from clickup_metrics_generator.dates import parse_month


class DateTests(TestCase):
    def test_parse_month(self):
        self.assertEqual(parse_month("2026-02"), (2026, 2))

    def test_parse_month_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            parse_month("2026/02")
