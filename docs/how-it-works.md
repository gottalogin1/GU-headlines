# How it works

Behind the scenes, for the curious and for developers. You don't need this
page to run GU Headlines.

**Contents**

- [The five parts](#the-five-parts)
- [What happens every hour](#what-happens-every-hour)
- [How search works](#how-search-works)
- [All commands](#all-commands)
- [The database](#the-database)
- [GitHub checks](#github-checks)
- [Running without Docker](#running-without-docker)
- [Development](#development)

---

## The five parts

`docker compose up` starts five containers:

| Container | What it is | Details |
|---|---|---|
| `db` | PostgreSQL 16, the database | Data is kept in the Docker volume `pgdata`. |
| `web` | The website (Python, FastAPI) | Pages are built on the server; the only JavaScript is a few lines in the page that pick light or dark mode and run the switch. Serves saved photos from the `media` volume. Listens on port 8000 inside Docker's network only; visitors reach it through `caddy`. |
| `worker` | The news collector | Runs on a clock-aligned schedule (`SCRAPE_INTERVAL_MINUTES`) and saves photos to the `media` volume. Also reads the job boards every `JOBS_INTERVAL_HOURS` (see [Jobs](jobs.md)), the event calendars every `EVENTS_INTERVAL_HOURS` (see [Events](events.md)), the bid lists every `BIDS_INTERVAL_HOURS` (see [Bids and RFPs](bids.md)) and then sends the bid alert emails (see [Bid alerts](bid-alerts.md)), the weather every `WEATHER_INTERVAL_MINUTES` in a thread of its own (see [Weather](settings.md#weather)), the power and water outage notices every `OUTAGES_INTERVAL_MINUTES` in another (see [Outages and gas prices](settings.md#outages-and-gas-prices)), makes each newsletter edition on `NEWSLETTER_DAYS` at `NEWSLETTER_TIME` in another thread (see [Newsletter feed](newsletter.md)), and after each news check tidies the saved photos: small copies of older photos, files no story uses, and the `IMAGE_STORAGE_GB` limit (see [Photos](settings.md#photos)). |
| `caddy` | [Caddy](https://caddyserver.com), the front door | Answers on ports 80 and 443 (`HTTP_PORT`, `HTTPS_PORT`) and passes requests to `web:8000` with `X-Forwarded-For`/`-Proto`. With `SITE_DOMAIN` set it gets and renews a Let's Encrypt certificate (kept in the `caddy_data` volume) and redirects http to https; without it, plain http on port 80. Configured by `caddy/Caddyfile`. The website adds `Strict-Transport-Security` to responses served over https. With `MAIL_HOSTNAME` set it also serves the webmail at that name, and its certificate for that name is the mail server's too. |
| `backup` | The nightly backup (`postgres:16-alpine`, the database's own image, running `scripts/backup-service.sh`) | Sleeps until `BACKUP_TIME` (Guam time), then saves the database (`pg_dump`), the `media` volume, `.env`, `config/`, the `caddy_data` volume and the mail volumes to `backups/site/<date>-<time>`, and deletes backups older than `BACKUP_KEEP_DAYS`. Photos that were in the backup before are hard links to it, so each night stores only the new ones. Writes `backups/site/status`, which the stats page and `scripts/auto-update.sh` read. The website mounts `backups/site` read-only to list the backups on `/stats` and stream one as a `.tar` (`web/backups.py`). `scripts/site-backup.sh` runs the same script with `docker compose run` to back up, export and restore. See [Backups](maintenance.md#backups). |
| `mailserver`, `webmail` | Your own mail server ([docker-mailserver](https://docker-mailserver.github.io/docker-mailserver/latest/): Postfix, Dovecot, Rspamd, Fail2Ban) and webmail ([Roundcube](https://roundcube.net/)) | Only with `COMPOSE_PROFILES=mail` (a Compose profile). The mail server publishes ports 25, 465, 587 and 993 and reads Caddy's Let's Encrypt certificate for `MAIL_HOSTNAME` from the `caddy_data` volume (read-only). Inside Docker that name is a network alias of the mail server, so the site (`SMTP_HOST`) and the webmail connect to it directly and the certificate matches. The webmail has no port; Caddy passes visits on. See [email-server.md](email-server.md). |

`web` and `worker` are the same program (`guheadlines`) started with
different commands. Both read `config/` from your folder (mounted
read-only), which is why edits to the YAML files need no rebuild. Both apply
database upgrades (Alembic migrations) when they start.

## What happens every hour

For each news site that is switched on (and not marked `cannot_scrape`):

1. **Discover.** Fetch the configured feeds and listing pages. Feeds are
   requested with `If-None-Match` / `If-Modified-Since`, so an unchanged feed
   answers `304 Not Modified` and costs almost nothing. An identical response
   is also skipped.
2. **Skip what is known.** Every link is normalized (tracking parameters,
   `www`, trailing slashes and AMP variants are removed) and looked up in the
   database. Links already stored, already rejected (not an article, not about
   Guam), or waiting for a retry are not downloaded.
3. **Cheap filters first.** Feed stories in excluded sections, or not about
   Guam for regional sites, are rejected from the feed data alone, without
   downloading the page.
4. **Fetch new pages**, newest first, at most `MAX_NEW_PER_SOURCE` per round.
   From each page, in order of reliability:
   - OpenGraph and JSON-LD (schema.org `NewsArticle`) metadata,
   - common news-site body containers (WordPress, BLOX/TownNews, Drupal, Wix,
     DVIDS, af.mil),
   - story text embedded as JSON by JavaScript-built pages (e.g. KUAM's
     `__PAGE_MODEL__`, Next.js `__NEXT_DATA__`),
   - [trafilatura](https://trafilatura.readthedocs.io) as a general fallback.

   Sites marked `feed_only` are not opened: the story is built from the feed
   entry's headline, text, picture and date. Sites marked `wix_cms` (the
   Guam Power Authority) are not opened either: their listing page carries
   its list of stories as data (headline, intro, date, tags and a link,
   usually a PDF), and each story is built from that.

   The intro is the story's opening paragraphs: it adds paragraphs until it has
   about 280 characters (at most three paragraphs, cut at 700 characters),
   skipping photo captions, bylines and "subscribe" lines.
5. **Tag and store.** Topics are assigned ([Topics](topics.md)). The photo is
   downloaded, resized to `IMAGE_MAX_WIDTH`, and saved as WebP, with a small
   copy 360 pixels wide for larger screens. A photo the site reuses on many
   stories (a logo) is ignored from then on.
6. **Retry or remember.** Pages that fail are retried after 1, 2, 4 and
   8 hours. If an article page is blocked but its feed was readable, the
   feed's headline and summary are used instead.
7. **Catch up.** If pages are left over (the per-round limit was reached, or
   the site answered `429 Too Many Requests`), or a feed or listing page was
   rate-limited, the worker returns for just those sites after
   `CATCH_UP_SECONDS`, or after the site's `Retry-After` if that is longer (up
   to 10 minutes). It continues with the leftover pages and re-reads only the
   rate-limited feeds, until everything is loaded, then returns to the regular
   schedule.

Only one collection runs at a time (a PostgreSQL advisory lock), even if you
start one by hand while the worker is running.

**Being polite:** it identifies itself (`SCRAPER_USER_AGENT`), waits between
requests to the same site (`PER_HOST_DELAY`, `request_delay`, and robots.txt
`Crawl-delay`), obeys robots.txt except for sites marked `ignore_robots`, and
never tries to get around a site's blocking.

## How search works

Each story has a PostgreSQL full-text index built from:
- the headline (weighted highest),
- the intro,
- the byline, section and tags (weighted lowest).

It uses a custom text-search setup, `guam_english`: English word stemming
(so *workers* matches *worker*) plus `unaccent` (so *Hagatna* matches
*Hagåtña*). Queries use PostgreSQL's `websearch_to_tsquery`, which gives the
`"phrase"`, `or` and `-word` syntax. "Best match" ranks by `ts_rank_cd`,
divided by the story's age in years plus one, so a year-old story needs twice
the text score to outrank today's. When nothing matches exactly, a `pg_trgm`
word-similarity search on headlines finds near-misses.

## All commands

Run with `docker compose exec worker guheadlines COMMAND` (or just
`guheadlines COMMAND` without Docker).

| Command | What it does |
|---|---|
| `scrape` | Check all enabled sites now. `--source SLUG` for one site (repeatable). `--until-done` keeps catching up every `CATCH_UP_SECONDS` until nothing is left (`--max-rounds N` limits it, default 60). |
| `check --source SLUG` | Dry run: what the site's feeds and pages give, and what would be saved for the first few new stories (`--limit N`, default 3). Saves nothing. |
| `probe URL…` | Describe a page or feed: status, CMS, advertised feeds, common link shapes, what the extractor gets. `--outline` instead prints the page's headings, tables, repeated blocks and links (and, for a page built with JavaScript, the addresses its scripts call), for writing a job-board parser. `--source SLUG` probes a site's configured addresses; `--all` probes every site except those marked `cannot_scrape`. Needs no database. |
| `backfill --source SLUG --since YYYY-MM-DD` | Import older stories from the site's sitemaps (`--limit N`, default 300). |
| `reclassify` | Re-apply `categories.yaml` to every stored story. |
| `jobs` | Read the job boards in `jobs.yaml` now (`--source SLUG` for one, repeatable). `--check` shows what each board gives without saving anything (`--limit N`, `--details N`). |
| `events` | Read the calendars in `events.yaml` now (`--source SLUG` for one, repeatable). `--check` shows what each calendar gives without saving anything (`--limit N`). |
| `bids` | Read the bid lists in `bids.yaml` now (`--source SLUG` for one, repeatable). `--check` shows what each source gives without saving anything (`--limit N`). |
| `weather` | Read the weather now (NWS alerts, the airport reading, the forecasts, the surf and coastal waters forecasts, the JTWC storm list, NOAA's tides) and save it. Prints what each part gave, or the error. |
| `outages` | Read the outage notices now (GPA on GuamALERTS, GWA's outage updates, Guam EPA's boil-water notices) and save them. Prints how many notices each page gave and the first few titles, or the error. |
| `sources` | List the configured sites with story counts; also validates both YAML files. |
| `alert-test` | Post a test message in the Discord channel of `DISCORD_WEBHOOK_URL` (see [Alerts in Discord](maintenance.md#alerts-in-discord)). |
| `migrate` | Apply database upgrades (done automatically on start). |
| `web` | Run the website (`--port`, `--workers`). |
| `worker` | Run the scheduled news collector. |

## The database

| Table | Holds |
|---|---|
| `sources` | One row per news site: name, homepage, on/off, last check, last error |
| `articles` | The stories: URL (unique), headline, intro, byline, section, tags, topics, photo, publish time, and the search index |
| `seen_urls` | Links that were checked but not saved (rejected, or failed and waiting to retry), so they aren't downloaded every hour |
| `http_cache` | Feed validators (`ETag`, `Last-Modified`, content hash) for conditional requests |
| `ignored_images` | Photos detected as logos or placeholders |
| `scrape_runs` | One row per site per check, for the Sources page (kept 180 days) |
| `job_sources` | One row per job board: name, homepage, on/off, last check, last error, postings found |
| `jobs` | The job postings: URL (unique), title, employer, pay, description, location, open and close date, closing note, PDF, first and last seen, and when the board stopped listing it |
| `event_calendars` | One row per events calendar: name, homepage, on/off, last check, last error, upcoming events found |
| `events` | The events: calendar and its own ID for the event (unique together), name, start and end, all-day, place, organizer, description, link, agenda PDF, first and last seen, and when the calendar stopped listing it |
| `bid_sources` | One row per bid source: name, homepage, on/off, last check, last error, open bids found |
| `bids` | The bids and requests for proposals: source and its own ID for the bid (unique together), title, number, kind, agency, description, link, notice PDF, posting day, due date (and whether its time is known), first and last seen, and when the source stopped listing it |
| `bid_alert_plans` | The PayPal plan (monthly price) of bid alerts for each PayPal app and price (see [Bid alerts](bid-alerts.md)) |
| `bid_alert_subscribers` | Bid alert subscribers: email address, trades and words, the secret token of their page, status (pending, active, suspended, cancelled), PayPal subscription ID, paid until, and the newest bid already looked at |
| `alerts` | News sites and job boards whose latest check failed, and whether their alert was posted, so each problem is posted once |
| `weather` | The last good copy of each weather part (`alerts`, `conditions`, `forecast`, `hourly`, `surf`, `marine`, `storms`, `tides`) and of the outage notices (`outages_gpa`, `outages_gwa`, `outages_epa`) as JSON, with the time it was read |
| `newsletter_editions` | One row per newsletter edition: its scheduled time and the IDs of its stories, in order (see [Newsletter feed](newsletter.md)) |

Schema changes are Alembic migrations in `guheadlines/migrations/versions/`.

## GitHub checks

Four workflows run in GitHub Actions:

- **CI**, on every push and pull request: lint (ruff), the test suite
  against PostgreSQL, and a Docker Compose smoke test that builds the image,
  starts the stack and loads the main pages.
- **Live source check**, started from the Actions tab (*Run workflow*), or by
  a push that changes `config/` or the scraper with `[live]` in the commit
  message. It:
  - runs `probe --all`,
  - runs `check` on every site, `jobs --check` on every job board,
    `events --check` on every calendar and `bids --check` on every bid source
    (*only_jobs* runs just those three),
  - does a full `scrape --until-done` and a second, hourly-style scrape into
    a throwaway database,
  - prints a summary,
  - reads the job boards, the calendars and the bid lists into the same
    database,
  - starts the website and checks every page, the Jobs, Events and Bids
    pages included,
  - saves screenshots of the site as a 3-day artifact on the run page.

  GitHub's servers are in a US data center, so sites that block data-center
  addresses fail there even if they work for you.
- **Release**, when a version tag such as `v1.0.0` is pushed (or run from the
  Actions tab with the tag name): checks that the tag matches the version in
  `pyproject.toml` and publishes a GitHub release with that version's notes
  from `CHANGELOG.md`.

- **Site check**, every 30 minutes once the `SITE_CHECK_URL` variable is
  set: asks the live site's `/healthz` from outside the server and posts in
  Discord when it stops answering and when it answers again (see
  [Watching from outside the server](maintenance.md#watching-from-outside-the-server)).

To make a new release: set the new `version` in `pyproject.toml` and
`guheadlines/__init__.py`, add a section for it at the top of
`CHANGELOG.md`, merge, then tag the merged commit (`git tag v1.1.0` and
`git push origin v1.1.0`).

## Running without Docker

You need Python 3.11+ and PostgreSQL 13+.

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pip install -e .
export DATABASE_URL=postgresql://guheadlines:secret@localhost:5432/guheadlines
guheadlines migrate
guheadlines web --port 8000     # run this as one service (e.g. systemd)
guheadlines worker              # and this as another
```

Without Docker, photos go to `data/media` in the project folder (set
`MEDIA_DIR` to change it), and settings come from environment variables with
the same names as in `.env`. Set `WEBSITE_ADDRESS=http://127.0.0.1:8000` for
the worker, so the weekly health check finds the website (in Docker it is
`http://web:8000`).

## Development

```sh
pip install -e '.[dev]' ruff
ruff check guheadlines tests && ruff format --check guheadlines tests
pytest                                                                      # unit tests
TEST_DATABASE_URL=postgresql://postgres@localhost/guheadlines_test pytest   # + database and website tests
```

The database tests drop and recreate the `public` schema of the test
database, so point `TEST_DATABASE_URL` at a throwaway database.

```
config/                 sources.yaml, categories.yaml
guheadlines/
  scraper/              HTTP client, discovery, extraction, images, pipeline, probe
  web/                  FastAPI app, queries, templates, CSS; seo.py for
                        page titles, canonical links, structured data, sitemap
  migrations/           Alembic schema migrations
  cli.py                the `guheadlines` command
  schedule.py           when the worker wakes up next
tests/                  pytest suite with saved sample pages in tests/fixtures
.github/workflows/      CI, the live source check and releases
scripts/backup.sh       quick database backup (before each automatic update)
scripts/site-backup.sh  back up, export and restore the whole site
scripts/backup-service.sh  what the backup container runs
```
