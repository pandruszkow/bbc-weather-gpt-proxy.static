"""Unit tests for carry_over (no network)."""

import pathlib
import tempfile
import unittest
from unittest import mock

import requests

import carry_over
from carry_over import carry_over as run_carry_over, missing_pages

LOCATIONS = {1: "Alpha", 2: "Beta"}
PAGE = "# Weather forecast data for Beta\n\nGenerated: earlier.\n"


def response(status: int, text: str = "") -> mock.Mock:
    r = mock.Mock(spec=requests.Response)
    r.status_code = status
    r.text = text
    return r


class TestCarryOver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = pathlib.Path(self.tmp.name)
        # Alpha generated fine this run; Beta failed (no files at all).
        for d in ("by-location/Alpha", "by-location-id/1"):
            for f in carry_over.WINDOW_FILES:
                (self.out / d).mkdir(parents=True, exist_ok=True)
                (self.out / d / f).write_text("fresh")

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_pages_lists_only_failed_location(self):
        missing = missing_pages(self.out, LOCATIONS)
        self.assertEqual(len(missing), 6)
        self.assertTrue(all("Beta" in m or "by-location-id/2/" in m for m in missing))

    def test_fills_missing_and_leaves_fresh_alone(self):
        with mock.patch.object(carry_over.requests, "get", return_value=response(200, PAGE)) as get:
            failures = run_carry_over(self.out, "https://example.test/site/", LOCATIONS)
        self.assertEqual(failures, 0)
        self.assertEqual(get.call_count, 6)
        url = get.call_args_list[0].args[0]
        self.assertTrue(url.startswith("https://example.test/site/by-location/Beta/next-24-hours.md?nocache="))
        self.assertEqual((self.out / "by-location/Beta/next-1-week.md").read_text(), PAGE)
        self.assertEqual((self.out / "by-location-id/2/next-3-days.md").read_text(), PAGE)
        self.assertEqual((self.out / "by-location/Alpha/next-1-week.md").read_text(), "fresh")

    def test_404_or_non_forecast_page_counts_as_failure(self):
        side = [response(404)] + [response(200, "<html>Not Found</html>")] + [response(200, PAGE)] * 4
        with mock.patch.object(carry_over.requests, "get", side_effect=side):
            failures = run_carry_over(self.out, "https://example.test/site", LOCATIONS)
        self.assertEqual(failures, 2)

    def test_network_error_counts_as_failure(self):
        with mock.patch.object(carry_over.requests, "get", side_effect=requests.ConnectionError("down")):
            self.assertEqual(run_carry_over(self.out, "https://example.test", LOCATIONS), 6)

    def test_nothing_missing_makes_no_requests(self):
        with mock.patch.object(carry_over.requests, "get") as get:
            self.assertEqual(run_carry_over(self.out, "https://example.test", {1: "Alpha"}), 0)
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
