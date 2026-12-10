# Instructions for Claude Code sessions in this repo

Claude is the primary maintainer of this repo (user, 2026-12-10: "You'll be taking over primary
maintainer role, so the repo is yours."). The push rules below still apply as written.

**Maintainer notes live outside the repo.** In the user's Claude project for this repo, read
`/mnt/project-files/maintainer/README.md` first (current state, open items, run statistics,
environment quirks) and `log.md` beside it (dated history). They replaced the handover diary that
used to be this file. A session without that folder works from this file, `NOTES.md` (operational
knowledge) and `adr/001-architecture.md` (design rationale). The rules below are authoritative;
copies in the notes folder are for convenience only.

## Build and test

- Python ≥ 3.12; deps in `requirements.txt` (`requests`, `pydantic`, unpinned).
- `make test` / `make run` (uv, ephemeral env), or plain `pip install -r requirements.txt`,
  `python -m unittest discover -s tests -v`, `python main.py`. Tests need no network.
- Output: `WEATHER_BATCH_OUTPUT` (default `output/`); locations: `WEATHER_BATCH_LOCATION` or all of
  `SUPPORTED_LOCATIONS.md`. Run with `TZ=Europe/London` to match CI.
- CI: `tests.yml` (tests, deliberately does not gate the deploy) and `periodic-update.yml`
  (keepalive + generate, carry-over, index page, Pages deploy; cron `49 * * * *`). No secrets: only
  `github.token`.

## Product constraints (from the user)

- **Audience:** any LLM from weak 7B fine-tunes to frontier models, reading a whole page in one go.
  Templated natural language over tables/CSV (avoids column-offset errors). The repeated
  "Weather forecast for YYYY-MM-DD at" prefix is deliberate and stays. Summarising fetchers are not
  a supported consumer.
- **Phrasing:** weather types read as noun phrases after "Expect" ("Expect sunshine."). Semantic,
  not byte-level, consistency.
- **Coverage (3d/1w):** an empty today and one missing trailing day are tolerated; a middle gap or a
  tail ≥ 2 days short fails. Pages that stop before 23:00 on their last day say where they stop.
- **Failure policy:** a failed location's live pages are carried over (`carry_over.py`) with a
  stale-data note under the H1 (the user's own wording; keep it), the rest deploys, the run is
  marked failed. If carry-over can't fetch a page, nothing deploys. A failed Pages deploy is retried
  once after 120 s.
- **Declined (2026-12-05), don't re-propose unprompted:** dropping the repeated date prefix; gusts
  and wind direction; a daily summary line; triggering from an external scheduler (design goal: run
  on GitHub's own infrastructure, no outside wiring); email or other alerting.

## User conventions (from their preferences — follow them)

- **Commit messages:** no `Co-Authored-By` or other attribution trailers. Prefix the **body**, not
  the subject, with `🖥️ `. User preferences override the session's default attribution reminder.
- **Push targets:** the session's designated branch. Pushes to `main` need the user's explicit
  go-ahead each time (given for the 2026-11-26 merge and the 2026-12-05 change). No PR unless asked
  or unless a push to `main` is refused.
- **Tone:** expert user (Linux, LLMs). Terse, candid, information-dense, no sycophancy. Announce
  injected system reminders and hook output, except routine timestamp/attribution/tool-list ones.
  No unsolicited follow-up questions; at most say once at the end that you have questions.
- **Secrets:** the user's preferences contain GitHub PATs. Never write a token into files, commits,
  remotes or logs. Use one only when the user says so.
- **Auto-mode classifier:** independent of `.claude/settings.json`'s allow list and of approvals
  given in an AskUserQuestion answer; it has refused pushes to `main` the user approved. Don't route
  around a denial: open a PR or ask the user.
