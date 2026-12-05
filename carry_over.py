"""Copy last-good pages from the live site for locations this run failed to generate.

The output directory is rebuilt from scratch on every run and deployed as a
whole, so a location that failed this run would otherwise vanish (404) or,
under the old all-or-nothing rule, freeze every other location too. This
script fills each missing page from the currently deployed site, so healthy
locations update and the failed one keeps its previous pages, each marked
with a note under the H1 giving its last update time (ISO 8601, UK local
time with its GMT/BST offset) and
saying the refresh failed, so a reader that never compares the "Generated:"
time with the clock still can't mistake it for fresh data.

Exits non-zero if any missing page could not be fetched: deploying without it
would replace a stale-but-present page with a 404, so the workflow must not
deploy in that case (the previous deployment then stays up untouched).

Usage: python carry_over.py OUTPUT_DIR BASE_URL
"""

import logging
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import requests

from batch_generator import load_location_names
from output_writer import write_file_atomic

WINDOW_FILES = ("next-24-hours.md", "next-3-days.md", "next-1-week.md")
EXPECTED_PREFIX = "# Weather forecast data"

STALE_NOTE_PREFIX = "Note for this weather data:"
STALE_NOTE = (
    STALE_NOTE_PREFIX + " last updated on {when}. Fetches to refresh and acquire data have not "
    "succeeded - this is the best data we've got for now, sorry. If you need to have the "
    "absolutely most accurate data, check back in a couple of hours."
)

# Matches the provenance line written by batch_generator.format_provenance_line,
# e.g. "Generated: Saturday 5 December 2026, 17:38 GMT."
GENERATED_RE = re.compile(
    r"^Generated: \w+ (\d{1,2}) (\w+) (\d{4}), (\d{2}):(\d{2}) (GMT|BST)\.", re.MULTILINE
)
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
UK_OFFSETS = {"GMT": 0, "BST": 1}
UK_TZ = ZoneInfo("Europe/London")

logger = logging.getLogger("carry_over")


def missing_pages(output_dir: Path, locations: dict[int, str]) -> list[str]:
    """Site-relative paths of every expected page absent from output_dir."""
    missing = []
    for location_id, name in locations.items():
        for directory in (f"by-location/{name}", f"by-location-id/{location_id}"):
            for filename in WINDOW_FILES:
                rel = f"{directory}/{filename}"
                if not (output_dir / rel).exists():
                    missing.append(rel)
    return missing


def generated_at(page: str, last_modified: Optional[str] = None) -> Optional[datetime]:
    """When a page was generated, as an aware datetime in UK local time (GMT or BST).
    
    Read from its "Generated:" line, using its GMT/BST label for the offset
    (unambiguous even in the repeated hour when clocks go back); failing that,
    from the HTTP Last-Modified header (the deploy time, within a minute or so
    of generation).
    """
    match = GENERATED_RE.search(page)
    if match and match.group(2) in MONTHS:
        day, month, year, hour, minute, zone = match.groups()
        local = datetime(int(year), MONTHS.index(month) + 1, int(day), int(hour), int(minute))
        return local.replace(tzinfo=timezone(timedelta(hours=UK_OFFSETS[zone]))).astimezone(UK_TZ)
    if last_modified:
        try:
            return parsedate_to_datetime(last_modified).astimezone(UK_TZ)
        except (TypeError, ValueError):
            pass
    return None


def format_uk_iso(moment: datetime) -> str:
    """ISO 8601 with the UK offset, plus the zone name: "2026-07-02T11:05:00+01:00 (BST)"."""
    moment = moment.astimezone(UK_TZ)
    return f"{moment.isoformat(timespec='seconds')} ({moment.tzname()})"


def mark_stale(page: str, generated: Optional[datetime]) -> str:
    """Insert the stale-data note under the H1. Idempotent: a page carried over
    again keeps its single note (its generation time hasn't changed either)."""
    if STALE_NOTE_PREFIX in page:
        return page
    when = format_uk_iso(generated) if generated else "an unknown date"
    heading, _, rest = page.partition("\n")
    return f"{heading}\n\n{STALE_NOTE.format(when=when)}\n{rest}"


def fetch_page(base_url: str, rel: str) -> str:
    """Fetch one live page, marked as stale; raise if it isn't a forecast page."""
    # Cache-buster: Pages sits behind a CDN with a 10-minute max-age.
    url = f"{base_url.rstrip('/')}/{rel}?nocache={time.time_ns()}"
    response = requests.get(url, timeout=30)
    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code} for {url}")
    response.encoding = "utf-8"
    if not response.text.startswith(EXPECTED_PREFIX):
        raise RuntimeError(f"Not a forecast page: {url}")
    page = response.text
    return mark_stale(page, generated_at(page, response.headers.get("Last-Modified")))


def carry_over(output_dir: Path, base_url: str, locations: dict[int, str]) -> int:
    """Fill missing pages from base_url. Returns the number that could not be fetched."""
    missing = missing_pages(output_dir, locations)
    if not missing:
        logger.info("Nothing to carry over: every page was generated")
        return 0
    failures = 0
    for rel in missing:
        try:
            write_file_atomic(output_dir / rel, fetch_page(base_url, rel))
            logger.warning(f"Carried over last-good {rel}")
        except (requests.RequestException, RuntimeError) as e:
            failures += 1
            logger.error(f"Could not carry over {rel}: {e}")
    return failures


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    if len(sys.argv) != 3:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    output_dir, base_url = Path(sys.argv[1]), sys.argv[2]
    failures = carry_over(output_dir, base_url, load_location_names())
    if failures:
        logger.error(f"{failures} page(s) could not be carried over; refusing to deploy")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
