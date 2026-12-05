"""Unit tests for carry_over (no network)."""

import pathlib
import tempfile
import unittest
from unittest import mock

import requests

import carry_over
from carry_over import carry_over as run_carry_over, generated_at, mark_stale, missing_pages

LOCATIONS = {1: "Alpha", 2: "Beta"}
PAGE = (
    "# Weather forecast data for Beta\n\n"
    "Generated: Saturday 5 December 2026, 17:38 GMT. BBC forecast issued: x. All times are UK local time.\n\n"
    "## Today, 5th of December (Saturday)\n"
)
NOTE = (
    "Note for this weather data: last updated on 2026-12-05T17:38:00+00:00 (GMT). Fetches to refresh and "
    "acquire data have not succeeded - this is the best data we've got for now, sorry. If you "
    "need to have the absolutely most accurate data, check back in a couple of hours."
)


def response(status: int, text: str = "", headers=None) -> mock.Mock:
    r = mock.Mock(spec=requests.Response)
    r.status_code = status
    r.text = text
    r.headers = headers or {}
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
        expected = PAGE.replace("Beta\n\n", f"Beta\n\n{NOTE}\n\n", 1)
        self.assertEqual((self.out / "by-location/Beta/next-1-week.md").read_text(), expected)
        self.assertEqual((self.out / "by-location-id/2/next-3-days.md").read_text(), expected)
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


class TestStaleNote(unittest.TestCase):
    def test_note_goes_directly_under_h1(self):
        lines = mark_stale(PAGE, generated_at(PAGE)).splitlines()
        self.assertEqual(lines[0], "# Weather forecast data for Beta")
        self.assertEqual(lines[1], "")
        self.assertEqual(lines[2], NOTE)
        self.assertEqual(lines[3], "")
        self.assertTrue(lines[4].startswith("Generated: "))

    def test_idempotent_across_repeated_carry_overs(self):
        once = mark_stale(PAGE, generated_at(PAGE))
        self.assertEqual(mark_stale(once, generated_at(once)), once)
        self.assertEqual(once.count("Note for this weather data:"), 1)

    def test_bst_keeps_uk_local_time_with_offset(self):
        page = "# H\n\nGenerated: Thursday 2 July 2026, 11:05 BST. x\n"
        self.assertIn("last updated on 2026-07-02T11:05:00+01:00 (BST).", mark_stale(page, generated_at(page)))

    def test_repeated_hour_when_clocks_go_back(self):
        """01:30 happens twice on 25 Oct 2026; the GMT/BST label picks the right one."""
        bst = "# H\n\nGenerated: Sunday 25 October 2026, 01:30 BST. x\n"
        gmt = "# H\n\nGenerated: Sunday 25 October 2026, 01:30 GMT. x\n"
        self.assertIn("2026-10-25T01:30:00+01:00 (BST)", mark_stale(bst, generated_at(bst)))
        self.assertIn("2026-10-25T01:30:00+00:00 (GMT)", mark_stale(gmt, generated_at(gmt)))

    def test_falls_back_to_last_modified_then_unknown(self):
        page = "# Weather forecast data for X\n\nno provenance line\n"
        self.assertIn("2026-12-05T17:39:12+00:00 (GMT)",
                      mark_stale(page, generated_at(page, "Sat, 05 Dec 2026 17:39:12 GMT")))
        self.assertIn("2026-07-02T11:39:12+01:00 (BST)",
                      mark_stale(page, generated_at(page, "Thu, 02 Jul 2026 10:39:12 GMT")))
        self.assertIsNone(generated_at(page, "garbage"))
        self.assertIn("last updated on an unknown date.", mark_stale(page, None))


if __name__ == "__main__":
    unittest.main()
