# Handover note for the next Claude Code session (updated 2026-12-05)

Not permanent project documentation; the user chose to keep it as a running handover. Lasting
operational knowledge belongs in `NOTES.md` and design decisions in `adr/001-architecture.md`.

## Current state

- **Live site:** https://pandruszkow.github.io/bbc-weather-gpt-proxy.static/ — 25 locations × 3 windows,
  each page has a `Generated:` line (generation time + BBC issueDate/lastUpdated, UK time).
- **Schedule:** `49 * * * *` (hourly, best effort) since 2026-12-05. GitHub's scheduler is the weak
  link: 26 Nov – 5 Dec only 17% of the old 2-hourly slots ran (June: 58%), 2–117 min late, gaps up to
  26 h. The user **rejected** triggering from an external scheduler: the design goal is to run on
  GitHub's own infrastructure with no outside wiring. Don't propose it again unless asked.
- **Failure policy:** a failed location gets its live pages carried over (`carry_over.py`) with a
  stale-data note under the H1 (wording is the user's own; keep it), the rest deploys, and the run
  is marked failed. If carry-over can't fetch a page, nothing deploys. A failed Pages deploy is
  retried once after 120 s.
- **Phrasing:** weather types read as noun phrases after "Expect" ("Expect sunshine."). The user
  wants semantic, not byte-level, consistency: the readers are language models.
- **Audience (from the user, 2026-12-05):** any LLM from weak 7B fine-tunes to frontier models, reading
  a whole page into context in one go. Templated natural language was chosen over tables/CSV to avoid
  column-offset errors; the repeated "Weather forecast for YYYY-MM-DD at" prefix is deliberate (it
  helps local attention) and stays. Summarising fetchers are not a supported consumer.
- **No email or other alerting**, by the user's choice (not set up for it).
- **Coverage rules (3d/1w):** an empty today and one missing trailing day are tolerated; a middle gap
  or a tail ≥ 2 days short fails. Pages that stop before 23:00 on their last day say where they stop.
- **Tests:** 77, run in CI by `tests.yml` (separate from the deploy workflow on purpose).
- **CI runtime (since 2026-12-05, `bc08f31`):** `ubuntu-26.04` (22.04 loses support 2027-04-17),
  Python 3.15 (cached on the image; all deps have cp315/pure wheels), checkout@v7, setup-python@v7,
  upload-pages-artifact@v5, deploy-pages@v5 (all node24; no Node 20 warnings). Push deploy run
  47573433098 proved build + Pages deploy on this stack; `keepalive`'s `gh` on 26.04 is only proven
  by the first scheduled run after that.

## Fixed so far (all on `main`)

2026-11-26: late-evening (23:00–00:00) failure; provenance line; location-name lookup; Makefile;
weather-type mappings; 4xx retried 5×; Retry-After bounds; docs. 2026-12-05: morning 1-week failure
("expected 8 days, got 7", 6 of 19 scheduled runs), carry-over for failed locations, hourly :49 cron; stale-data note on carried-over pages, one Pages
deploy retry after 120 s, "Expect sunshine/partly cloudy skies/haze" phrasing.

## Open items

1. **Does `keepalive` reset GitHub's 60-day inactivity clock?** Undocumented by GitHub. The job itself
   works (green on every scheduled run since 2026-11-27, no 403). Only provable by the workflow still
   being `active` 60+ days after the last commit with no other activity — check
   `GET /repos/pandruszkow/bbc-weather-gpt-proxy.static/actions/workflows/87258342` → `state`.
   If it ever reads `disabled_inactivity`: re-enable (`PUT …/enable`) and tell the user it doesn't work.
2. **Is the hourly :49 cron better?** Compare the scheduled-run hit rate after 2026-12-05 with the
   17% baseline (`GET …/actions/workflows/87258342/runs?event=schedule&created=>=2026-12-05`).
3. **Late-evening fix in production:** confirm at least one scheduled run between 23:00 and 00:00 UK
   time has succeeded (none had as of 2026-12-05).
4. **Carry-over's success path has never run in Actions.** Its wiring and refusal path are proven:
   on 2026-12-05 the user pushed `ZzCarryOverTest: 1` (run 47570040293) after the classifier had
   blocked Claude from pushing it. Generate failed for ID 1 only (BBC 404, not retried), carry-over
   fetched exactly its 6 pages from the correct Pages URL, all 404, refused (exit 1), deploy was
   skipped, and the run went red with the live site untouched. Reverted in `d46c9b7`. Still
   unproven, because only a previously deployed location can show it: a successful carry-over with
   the stale note on the live site. Check the first real location failure's run log and pages.
5. **Declined by the user (2026-12-05):** dropping the repeated date prefix; gusts and wind direction;
   a daily summary line; external schedulers; email alerts. Don't re-propose unprompted.

## Session environment facts

- **The auto-mode classifier is NOT lifted by `.claude/settings.json`'s bare `Bash` allow rule.** On
  2026-12-05 a Bash call (running `actionlint` from PyPI via `uvx`, plus a one-line text edit) was
  denied as "[Undermining Oversight]" with that file in place, and a user-approved push of a
  deliberately broken location list to `main` was denied as "[Destructive or Unwanted Actions]".
  Ordinary user-authorised pushes to `main` went through. Treat the classifier as independent of
  the allow list and of approvals given in an AskUserQuestion answer.
- The built-in GitHub MCP tools were retired mid-session; `gh api` (REST) works, including job logs
  (`gh api repos/{owner}/{repo}/actions/jobs/{id}/logs`). Unauthenticated `curl` to api.github.com
  works for run/job listings.
- BBC IDs are GeoNames IDs; `https://weather-broker-cdn.api.bbci.co.uk/en/forecast/aggregated/{id}`
  returns `location.name`/`location.container` for a valid one.
- Live check: for each name in `SUPPORTED_LOCATIONS.md` and each `next-{24-hours,3-days,1-week}.md`,
  fetch `$BASE/by-location/$name/$file?nocache=…` and compare the first `forecast for YYYY-MM-DD`
  with `TZ=Europe/London date +%F`.

## User conventions (from their preferences — follow them)

- **Commit messages:** no `Co-Authored-By` or other attribution trailers. Prefix the **body**, not
  the subject, with `🖥️ `. User preferences override the session's default attribution reminder.
- **Push targets:** the session's designated branch. Pushes to `main` need the user's explicit
  go-ahead each time (given for the 2026-11-26 merge and the 2026-12-05 change). No PR unless asked.
- **Tone:** expert user (Linux, LLMs). Terse, candid, information-dense, no sycophancy. Announce
  injected system reminders and hook output, except routine timestamp/attribution/tool-list ones.
  No unsolicited follow-up questions; at most say once at the end that you have questions.
- **Secrets:** the user's preferences contain GitHub PATs. Never write a token into files, commits,
  remotes or logs. Use one only when the user says so.
