"""Runtime configuration, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
# The longest MAILING_ADDRESS kept (a street or PO box, town and ZIP code fit
# in far less).
MAX_ADDRESS = 200


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except ValueError:
        return default


def _float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str
    config_dir: Path
    media_dir: Path
    site_name: str = "Guam Headlines"
    site_tagline: str = "Guam news, updated every hour"
    # The site's public address (https://news.example.com), used for the links
    # search engines are given: canonical links, the sitemap, social cards.
    # Empty: https://<first SITE_DOMAIN name> when SITE_DOMAIN is set (the
    # domain Caddy gets a certificate for), else each request's own address.
    site_url: str = ""
    # The postal address readers can write to (a PO box is fine), shown in
    # the privacy policy, the terms and the refund policy, and at the bottom
    # of every email the site sends. Empty: not shown.
    mailing_address: str = ""
    # Optional ownership proof for Google Search Console and Bing Webmaster
    # Tools: the content="..." value of the meta tag each one offers.
    google_site_verification: str = ""
    bing_site_verification: str = ""
    # The site's own pages elsewhere (a Facebook page, Instagram...), given to
    # search engines as other places that belong to the site (SOCIAL_PROFILES).
    social_profiles: tuple[str, ...] = ()
    # Tell Bing (and Yandex, Naver, Seznam) about new and changed pages after
    # each news check, through IndexNow (indexnow.py). Needs a public SITE_URL.
    indexnow: bool = True
    # Google AdSense: the publisher ID (ca-pub-...) and the ad unit's slot
    # number, both from the ad code AdSense gives. With both, an ad block is
    # shown beside the stories on the home, Sources and Jobs pages.
    adsense_client: str = ""
    adsense_slot: str = ""
    # A second ad unit, shown between the stories of the pages with the ad
    # block. It needs adsense_client and adsense_slot too.
    adsense_stories_slot: str = ""
    # The "Buy me a coffee" box: a PayPal.Me or PayPal donate link. Empty:
    # no box.
    paypal_donate_link: str = ""
    # Affiliate links (a booking site's links with your partner ID in them)
    # for the "Plan a trip" box on the Weather and Events pages. Empty: that
    # line is left out; all empty: no box.
    affiliate_hotels_link: str = ""
    affiliate_flights_link: str = ""
    affiliate_tours_link: str = ""
    affiliate_cars_link: str = ""
    # The "Shopping on Amazon?" box on every page: an Amazon Associates link
    # (amazon.com with your tag=, or an amzn.to or link.amazon short link).
    # Empty: no box.
    affiliate_amazon_link: str = ""
    user_agent: str = "Mozilla/5.0 (compatible; GUHeadlinesBot/1.0)"
    scrape_interval_minutes: int = 60
    # When a run leaves pages behind (site rate-limited us, or the per-run cap
    # was reached), come back for just those sources after this many seconds.
    catch_up_seconds: int = 60
    scrape_on_start: bool = True
    request_timeout: float = 25.0
    per_host_delay: float = 1.5
    max_workers: int = 4
    max_new_per_source: int = 40
    respect_robots: bool = True
    store_images: bool = True
    image_max_width: int = 720
    # The most disk space the saved photos may use, in GB. Above it, the
    # photos of the oldest stories are deleted (they then show the news
    # site's own photo). 0: no limit. See photos.py.
    image_storage_gb: float = 5.0
    page_size: int = 30
    log_level: str = "INFO"
    # How often the worker reads the job boards in config/jobs.yaml.
    jobs_interval_hours: int = 6
    # A free key from developer.usajobs.gov, and the email it was issued to,
    # for the USAJOBS board; without them that board is skipped.
    usajobs_api_key: str = ""
    usajobs_email: str = ""
    # How often the worker reads the event calendars in config/events.yaml.
    events_interval_hours: int = 3
    # A free Google API key with the Google Calendar API turned on, for the
    # calendars in events.yaml that are public Google Calendars.
    google_calendar_api_key: str = ""
    # How often the worker reads the bid and proposal lists in config/bids.yaml.
    bids_interval_hours: int = 6
    # Alerts are posted to the Discord channel of this webhook link
    # (https://discord.com/api/webhooks/...). Empty: no alerts. See alerts.py.
    discord_webhook_url: str = ""
    # A news site, job board or event calendar that has not worked for this
    # many hours gets an alert.
    alert_after_hours: int = 24
    # Words and phrases: a new story whose headline or intro mentions one of
    # them is posted in Discord (see alerts.check_keywords). Empty: no
    # keyword alerts.
    alert_keywords: tuple[str, ...] = ()
    # The reports in Discord (see reports.py), at report_time, Guam time: a
    # money summary every morning (daily_report), and a report of the week
    # (readers, sign-ups and money) on weekly_report_day (0 is Monday;
    # None: no weekly report).
    report_time: time = time(8, 0)
    daily_report: bool = True
    weekly_report_day: int | None = 0
    # The weekly health check in Discord (see checkup.py), at report_time on
    # this day (0 is Monday; None: no health check): pages that are broken or
    # slow, news sites whose photos stopped, and how often the site answered.
    health_check_day: int | None = 0
    # A page that takes longer than this to make, in seconds, is slow.
    slow_page_seconds: float = 1.0
    # Where the worker reaches the website for the health check. In Docker,
    # the website is the "web" service; without Docker, set WEBSITE_ADDRESS.
    website_address: str = "http://web:8000"
    # How often the worker reads the weather (NWS alerts, forecast and airport
    # reading; the JTWC storm list), in minutes. 0 turns the warning banner
    # and the weather box off.
    weather_interval_minutes: int = 10
    # How often the worker reads the power and water outage notices (GPA,
    # GWA and Guam EPA's boil-water notices, see outages.py), in minutes.
    # 0 turns the Outages page off.
    outages_interval_minutes: int = 15
    # How many days back the sidebar looks for news stories that give Guam's
    # gas prices (see gas.py). A price older than this is not shown. 0 turns
    # the gas prices off.
    gas_price_days: int = 45
    # The NOAA tide station whose high and low tides the weather box shows.
    # 1630000 is Apra Harbor. Empty: no tides.
    tide_station: str = "1630000"
    # The password of the private visitor stats page (/stats). Empty: no
    # counting, no stats page, and story links go straight to the news sites.
    stats_password: str = ""
    # The newsletter feed (/feed.xml, see newsletter.py): a new edition of the
    # top stories is made on these days of the week (0 is Monday), at
    # newsletter_time, Guam time. No days: no feed.
    newsletter_days: tuple[int, ...] = (1, 4)
    newsletter_time: time = time(10, 0)
    # The number of stories in each edition.
    newsletter_stories: int = 12
    # The newsletter sign-up box (see sendfox.py): a SendFox API token, and
    # the name or number of the SendFox list that new subscribers join. No
    # token: no sign-up box. No list: the account's only list.
    sendfox_api_token: str = ""
    sendfox_list: str = ""
    # The sponsor spot (see web/sponsor.py): a picture in config/sponsor/, the
    # web address it opens, and its words for people who cannot see it. No
    # picture: no sponsor spot.
    sponsor_image: str = ""
    sponsor_link: str = ""
    sponsor_alt: str = ""
    # PayPal (see paypal.py): the Client ID and Secret of an app in the PayPal
    # developer dashboard, and which PayPal they belong to: "sandbox" (test
    # payments with pretend money) or "live" (real payments).
    paypal_client_id: str = ""
    paypal_client_secret: str = ""
    paypal_mode: str = "sandbox"
    # Paid listings (see listings.py): the price of each kind, in US cents
    # (0 turns that kind off), and how many days it shows. A featured event
    # shows until the event is over. A basic business entry is free; the
    # upgrade (photo, link and top spot) costs business_upgrade_price_cents
    # for business_upgrade_days.
    classified_price_cents: int = 500
    classified_days: int = 30
    featured_job_price_cents: int = 2500
    featured_job_days: int = 7
    featured_event_price_cents: int = 1500
    business_upgrade_price_cents: int = 5000
    business_upgrade_days: int = 365
    # A press release (on the Press releases page, with a page of its own,
    # and once in the newsletter) costs press_release_price_cents. A deal
    # (on the Deals page and the home page) costs deal_week_price_cents for
    # each week that it shows.
    press_release_price_cents: int = 2500
    deal_week_price_cents: int = 1000
    # The Advertise page (/advertise, see ads.py): businesses book and pay for
    # the sponsor spot by the week, for one section of the site by the week,
    # and for a sponsor line in the newsletter by the edition, through
    # PayPal. Prices in US cents; 0: not for sale.
    sponsor_week_price_cents: int = 0
    section_sponsor_price_cents: int = 0
    newsletter_sponsor_price_cents: int = 0
    # Sending email (see mail.py): an SMTP server (a mail server) and the
    # sender address. No server or no sender: no email is sent.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    # Bid alerts (see bids/alerts.py): the monthly price, in US cents, of an
    # email alert for new bids. 0: no bid alerts.
    bid_alerts_price_cents: int = 0
    # The award history page (/bids/awards): how many days of awards every
    # visitor sees. Bid alert subscribers see all of it. With bid alerts off,
    # everyone sees all of it.
    bid_awards_free_days: int = 180
    # Renewal reminders (see renewals.py): how many days before a paid
    # listing or a booked ad ends its buyer gets an email. 0: no email.
    renewal_reminder_days: int = 3
    # The nightly backup of the whole site (the "backup" service in
    # docker-compose.yml, scripts/backup-service.sh): the time it runs, Guam
    # time (None: no nightly backups), and for how many days each backup is
    # kept. backup_dir is where the backups are; the stats page lists them
    # and offers them for download (see web/backups.py).
    backup_time: time | None = time(3, 0)
    backup_keep_days: int = 14
    backup_dir: Path = PROJECT_DIR / "backups" / "site"

    @property
    def sources_file(self) -> Path:
        return self.config_dir / "sources.yaml"

    @property
    def categories_file(self) -> Path:
        return self.config_dir / "categories.yaml"

    @property
    def image_dir(self) -> Path:
        return self.media_dir / "images"


def _normalize_db_url(url: str) -> str:
    # Accept plain postgres:// URLs and point SQLAlchemy at psycopg 3.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _site_url(value: str | None) -> str:
    """https://news.example.com (no trailing slash), or "" if not a web address."""
    value = (value or "").strip().rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    return value


def _domain_site_url(value: str | None) -> str:
    """SITE_DOMAIN "guamheadlines.com, www.guamheadlines.com" ->
    https://guamheadlines.com (the first name), or "" if empty or not a name."""
    names = (value or "").replace(",", " ").split()
    if not names:
        return ""
    name = names[0].removeprefix("https://").removeprefix("http://").rstrip("/")
    if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", name):
        return ""
    return "https://" + name.lower()


def _adsense_client(value: str | None) -> str:
    """ca-pub-1234567890123456, or "" if the value has no publisher ID. AdSense
    shows the ID in different forms: without "ca-" on its account page, inside
    the ads.txt line, and inside its verification code. The ID is taken out of
    any of them."""
    found = re.search(r"\bpub-(\d{10,20})\b", value or "")
    return f"ca-pub-{found.group(1)}" if found else ""


def _adsense_slot(value: str | None) -> str:
    value = (value or "").strip()
    return value if re.fullmatch(r"\d{5,20}", value) else ""


def _web_address(value: str | None) -> str:
    """SPONSOR_LINK: an http(s) address as it is, or "" if it is not one."""
    value = (value or "").strip()
    try:
        parts = urlsplit(value)
    except ValueError:  # such as "https://[" (a broken IPv6 address)
        return ""
    if parts.scheme not in ("http", "https") or not parts.netloc or re.search(r"\s", value):
        return ""
    return value


def _web_addresses(value: str | None) -> tuple[str, ...]:
    """SOCIAL_PROFILES "https://facebook.com/a, https://instagram.com/b": the
    http(s) addresses in it, in order, without repeats; anything else is left out."""
    found = (_web_address(part) for part in (value or "").split(","))
    return tuple(dict.fromkeys(url for url in found if url))


def _paypal_link(value: str | None) -> str:
    """PAYPAL_DONATE_LINK: a https address on paypal.com or paypal.me ("https://"
    is added when it is missing), or "" if it is not one. A link with an email
    address in it (a donate link with business=you@example.com) is refused
    too: the site never shows an email address."""
    value = (value or "").strip()
    if value.lower().startswith(("paypal.", "www.paypal.")):
        value = "https://" + value
    address = _web_address(value)
    host = (urlsplit(address).hostname or "") if address else ""
    paypal = any(host == name or host.endswith("." + name) for name in ("paypal.com", "paypal.me"))
    if not paypal or not address.startswith("https://") or re.search("@|%40", address, re.I):
        return ""
    return address


def _amazon_link(value: str | None) -> str:
    """AFFILIATE_AMAZON_LINK: an Amazon Associates link, as https, or "" if it
    is not one. Only Amazon's own addresses are used: amazon.com (with the
    tracking ID, "tag=", in it: without it, Amazon pays nothing), and
    Amazon's short links on amzn.to or link.amazon (SiteStripe's newer
    links; only Amazon has addresses that end in ".amazon"). Amazon does not
    allow a link that hides where it leads, such as one from another link
    shortener. "https://" is added when it is missing."""
    value = (value or "").strip()
    if value.lower().startswith(("amazon.", "www.amazon.", "amzn.to/", "link.amazon/")):
        value = "https://" + value
    if value.lower().startswith("http://"):
        value = "https://" + value[len("http://") :]
    address = _web_address(value)
    if not address.startswith("https://"):
        return ""
    parts = urlsplit(address)
    host = (parts.hostname or "").lower()
    if host == "amzn.to" or host.endswith(".amazon"):
        return address if parts.path.strip("/") else ""
    if host == "amazon.com" or host.endswith(".amazon.com"):
        tags = parse_qs(parts.query).get("tag", [])
        return address if any(tag.strip() for tag in tags) else ""
    return ""


def _file_name(value: str | None) -> str:
    """SPONSOR_IMAGE "ad.jpg" -> "ad.jpg": only the name of the file, without
    a folder in front of it ("config/sponsor/ad.jpg" also gives "ad.jpg").
    "" when it is not the name of a picture (.jpg, .jpeg, .png, .webp, .gif)."""
    name = re.split(r"[\\/]", (value or "").strip())[-1]
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,99}\.(jpe?g|png|webp|gif)", name, re.I):
        return name
    return ""


MAX_PRICE_CENTS = 1_000_000  # $10,000


def _price_cents(value: str | None) -> int:
    """SPONSOR_WEEK_PRICE "25", "25.50", "$25" or "1,200" -> 2500, 2550,
    2500, 120000 (US cents). 0 (not for sale) when empty, not a price, or
    over $10,000."""
    text = (value or "").strip().removeprefix("$").replace(",", "").strip()
    found = re.fullmatch(r"(\d{1,7})(?:\.(\d{1,2}))?", text)
    if not found:
        return 0
    cents = int(found[1]) * 100 + int((found[2] or "0").ljust(2, "0"))
    return cents if cents <= MAX_PRICE_CENTS else 0


def _tide_station(value: str | None, default: str) -> str:
    """A NOAA station ID (letters and digits, such as 1630000), the default
    when the setting is missing, or "" (no tides) when it is empty or not an
    ID."""
    if value is None:
        return default
    value = value.strip()
    return value if re.fullmatch(r"[A-Za-z0-9]{1,16}", value) else ""


def _words(value: str | None) -> tuple[str, ...]:
    """ALERT_KEYWORDS "typhoon, shooting, power outage" -> ("typhoon",
    "shooting", "power outage"). Commas separate the words; quotes around one
    are dropped, and so are repeats."""
    words = (part.strip().strip("\"'").strip() for part in (value or "").split(","))
    return tuple(dict.fromkeys(word for word in words if word.strip("*")))


DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _days(value: str | None, default: tuple[int, ...]) -> tuple[int, ...]:
    """NEWSLETTER_DAYS "tue,fri" -> (1, 4) (0 is Monday). Each day is its
    English name or the first three letters of it. Empty: () (no feed).
    Missing, or no day name in it: the default."""
    if value is None:
        return default
    words = value.replace(",", " ").lower().split()
    if not words:
        return ()
    short = [name[:3] for name in DAY_NAMES]
    days = {short.index(word[:3]) for word in words if word[:3] in short}
    return tuple(sorted(days)) or default


def _day(value: str | None, default: int | None) -> int | None:
    """WEEKLY_REPORT_DAY "monday" or "Mon" -> 0 (0 is Monday); "off" -> None
    (no weekly report). The default when the setting is missing, empty or
    not a day."""
    text = (value or "").strip().lower()
    if text in ("off", "no", "none", "false"):
        return None
    if text[:3] in [name[:3] for name in DAY_NAMES]:
        return [name[:3] for name in DAY_NAMES].index(text[:3])
    return default


def _slow_page_seconds(value: str | None) -> float:
    """SLOW_PAGE_SECONDS: from 0.1 to 60 seconds; 1 when missing or not a number."""
    seconds = _float(value, 1.0)
    return min(60.0, max(0.1, seconds)) if seconds == seconds else 1.0


def _clock(value: str | None, default: time) -> time:
    """NEWSLETTER_TIME "10:00", "14:30", "9" or "2:30 pm" -> a time of day;
    the default when the setting is missing or not a time."""
    text = (value or "").strip().lower()
    found = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(?:\s*([ap])\.?m?\.?)?", text)
    if not found:
        return default
    hour, minute = int(found[1]), int(found[2] or 0)
    if found[3]:  # a 12-hour clock: 12 am is midnight, 12 pm is noon
        if not 1 <= hour <= 12:
            return default
        hour = hour % 12 + (12 if found[3] == "p" else 0)
    if hour > 23 or minute > 59:
        return default
    return time(hour, minute)


def _backup_time(value: str | None, default: time | None) -> time | None:
    """BACKUP_TIME "03:00" or "3:00" (a 24-hour clock) -> a time of day;
    None (no nightly backups) when it is empty; the default when it is
    missing or not a time. scripts/backup-service.sh reads it the same way."""
    if value is None:
        return default
    text = value.strip()
    if not text:
        return None
    found = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", text)
    return time(int(found[1]), int(found[2])) if found else default


def _cents(value: str | None, default: int) -> int:
    """CLASSIFIED_PRICE and the other listing prices: as _price_cents, but
    the default (not 0) when the setting is missing, empty or not a price.
    An explicit 0 is 0."""
    cents = _price_cents(value)
    if cents or re.fullmatch(r"\$?\s*0+(\.0{1,2})?", (value or "").strip()):
        return cents
    return default


def _paypal_mode(value: str | None) -> str:
    """PAYPAL_MODE: "live" for real payments; anything else is "sandbox"."""
    return "live" if (value or "").strip().lower() in ("live", "production") else "sandbox"


def load_settings() -> Settings:
    env = os.environ
    db_url = env.get("DATABASE_URL")
    if not db_url:
        user = env.get("POSTGRES_USER", "guheadlines")
        password = env.get("POSTGRES_PASSWORD", "guheadlines")
        host = env.get("POSTGRES_HOST", "localhost")
        port = env.get("POSTGRES_PORT", "5432")
        name = env.get("POSTGRES_DB", "guheadlines")
        # Quote credentials so passwords with @, / or : still work.
        db_url = (
            f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}/{name}"
        )

    defaults = Settings(database_url="", config_dir=Path(), media_dir=Path())
    weather_minutes = _int(env.get("WEATHER_INTERVAL_MINUTES"), defaults.weather_interval_minutes)
    outage_minutes = _int(env.get("OUTAGES_INTERVAL_MINUTES"), defaults.outages_interval_minutes)
    return Settings(
        database_url=_normalize_db_url(db_url),
        config_dir=Path(env.get("CONFIG_DIR", PROJECT_DIR / "config")),
        media_dir=Path(env.get("MEDIA_DIR", PROJECT_DIR / "data" / "media")),
        site_name=env.get("SITE_NAME", defaults.site_name),
        site_tagline=env.get("SITE_TAGLINE", defaults.site_tagline),
        site_url=_site_url(env.get("SITE_URL")) or _domain_site_url(env.get("SITE_DOMAIN")),
        mailing_address=" ".join(env.get("MAILING_ADDRESS", "").split())[:MAX_ADDRESS],
        google_site_verification=env.get("GOOGLE_SITE_VERIFICATION", "").strip(),
        bing_site_verification=env.get("BING_SITE_VERIFICATION", "").strip(),
        social_profiles=_web_addresses(env.get("SOCIAL_PROFILES")),
        indexnow=_bool(env.get("INDEXNOW"), defaults.indexnow),
        adsense_client=_adsense_client(env.get("ADSENSE_CLIENT")),
        adsense_slot=_adsense_slot(env.get("ADSENSE_SLOT")),
        adsense_stories_slot=_adsense_slot(env.get("ADSENSE_STORIES_SLOT")),
        paypal_donate_link=_paypal_link(env.get("PAYPAL_DONATE_LINK")),
        affiliate_hotels_link=_web_address(env.get("AFFILIATE_HOTELS_LINK")),
        affiliate_flights_link=_web_address(env.get("AFFILIATE_FLIGHTS_LINK")),
        affiliate_tours_link=_web_address(env.get("AFFILIATE_TOURS_LINK")),
        affiliate_cars_link=_web_address(env.get("AFFILIATE_CARS_LINK")),
        affiliate_amazon_link=_amazon_link(env.get("AFFILIATE_AMAZON_LINK")),
        user_agent=env.get("SCRAPER_USER_AGENT", defaults.user_agent),
        scrape_interval_minutes=max(5, _int(env.get("SCRAPE_INTERVAL_MINUTES"), 60)),
        catch_up_seconds=max(30, _int(env.get("CATCH_UP_SECONDS"), 60)),
        scrape_on_start=_bool(env.get("SCRAPE_ON_START"), True),
        request_timeout=_float(env.get("REQUEST_TIMEOUT"), defaults.request_timeout),
        per_host_delay=_float(env.get("PER_HOST_DELAY"), defaults.per_host_delay),
        max_workers=max(1, _int(env.get("SCRAPER_WORKERS"), defaults.max_workers)),
        max_new_per_source=max(1, _int(env.get("MAX_NEW_PER_SOURCE"), defaults.max_new_per_source)),
        respect_robots=_bool(env.get("RESPECT_ROBOTS_TXT"), True),
        store_images=_bool(env.get("STORE_IMAGES"), True),
        image_max_width=_int(env.get("IMAGE_MAX_WIDTH"), defaults.image_max_width),
        image_storage_gb=max(0.0, _float(env.get("IMAGE_STORAGE_GB"), defaults.image_storage_gb)),
        page_size=max(5, min(100, _int(env.get("PAGE_SIZE"), defaults.page_size))),
        log_level=env.get("LOG_LEVEL", "INFO").upper(),
        jobs_interval_hours=max(1, _int(env.get("JOBS_INTERVAL_HOURS"), 6)),
        usajobs_api_key=env.get("USAJOBS_API_KEY", "").strip(),
        usajobs_email=env.get("USAJOBS_EMAIL", "").strip(),
        events_interval_hours=max(1, _int(env.get("EVENTS_INTERVAL_HOURS"), 3)),
        google_calendar_api_key=env.get("GOOGLE_CALENDAR_API_KEY", "").strip(),
        bids_interval_hours=max(1, _int(env.get("BIDS_INTERVAL_HOURS"), 6)),
        discord_webhook_url=env.get("DISCORD_WEBHOOK_URL", "").strip(),
        alert_after_hours=max(1, _int(env.get("ALERT_AFTER_HOURS"), defaults.alert_after_hours)),
        alert_keywords=_words(env.get("ALERT_KEYWORDS")),
        report_time=_clock(env.get("REPORT_TIME"), defaults.report_time),
        daily_report=_bool(env.get("DAILY_REPORT"), defaults.daily_report),
        weekly_report_day=_day(env.get("WEEKLY_REPORT_DAY"), defaults.weekly_report_day),
        health_check_day=_day(env.get("HEALTH_CHECK_DAY"), defaults.health_check_day),
        slow_page_seconds=_slow_page_seconds(env.get("SLOW_PAGE_SECONDS")),
        website_address=(env.get("WEBSITE_ADDRESS") or "").strip().rstrip("/")
        or defaults.website_address,
        weather_interval_minutes=max(5, weather_minutes) if weather_minutes > 0 else 0,
        outages_interval_minutes=max(5, outage_minutes) if outage_minutes > 0 else 0,
        gas_price_days=max(0, min(365, _int(env.get("GAS_PRICE_DAYS"), defaults.gas_price_days))),
        tide_station=_tide_station(env.get("TIDE_STATION"), defaults.tide_station),
        stats_password=env.get("STATS_PASSWORD", "").strip(),
        newsletter_days=_days(env.get("NEWSLETTER_DAYS"), defaults.newsletter_days),
        newsletter_time=_clock(env.get("NEWSLETTER_TIME"), defaults.newsletter_time),
        newsletter_stories=max(
            1, min(50, _int(env.get("NEWSLETTER_STORIES"), defaults.newsletter_stories))
        ),
        sendfox_api_token=env.get("SENDFOX_API_TOKEN", "").strip(),
        sendfox_list=env.get("SENDFOX_LIST", "").strip(),
        sponsor_image=_file_name(env.get("SPONSOR_IMAGE")),
        sponsor_link=_web_address(env.get("SPONSOR_LINK")),
        sponsor_alt=" ".join(env.get("SPONSOR_ALT", "").split())[:200],
        paypal_client_id=env.get("PAYPAL_CLIENT_ID", "").strip(),
        paypal_client_secret=env.get("PAYPAL_CLIENT_SECRET", "").strip(),
        paypal_mode=_paypal_mode(env.get("PAYPAL_MODE")),
        classified_price_cents=_cents(env.get("CLASSIFIED_PRICE"), defaults.classified_price_cents),
        classified_days=max(
            1, min(365, _int(env.get("CLASSIFIED_DAYS"), defaults.classified_days))
        ),
        featured_job_price_cents=_cents(
            env.get("FEATURED_JOB_PRICE"), defaults.featured_job_price_cents
        ),
        featured_job_days=max(
            1, min(365, _int(env.get("FEATURED_JOB_DAYS"), defaults.featured_job_days))
        ),
        featured_event_price_cents=_cents(
            env.get("FEATURED_EVENT_PRICE"), defaults.featured_event_price_cents
        ),
        business_upgrade_price_cents=_cents(
            env.get("BUSINESS_UPGRADE_PRICE"), defaults.business_upgrade_price_cents
        ),
        business_upgrade_days=max(
            1, min(3650, _int(env.get("BUSINESS_UPGRADE_DAYS"), defaults.business_upgrade_days))
        ),
        press_release_price_cents=_cents(
            env.get("PRESS_RELEASE_PRICE"), defaults.press_release_price_cents
        ),
        deal_week_price_cents=_cents(env.get("DEAL_WEEK_PRICE"), defaults.deal_week_price_cents),
        sponsor_week_price_cents=_price_cents(env.get("SPONSOR_WEEK_PRICE")),
        section_sponsor_price_cents=_price_cents(env.get("SECTION_SPONSOR_PRICE")),
        newsletter_sponsor_price_cents=_price_cents(env.get("NEWSLETTER_SPONSOR_PRICE")),
        smtp_host=env.get("SMTP_HOST", "").strip(),
        smtp_port=_int(env.get("SMTP_PORT"), defaults.smtp_port),
        smtp_user=env.get("SMTP_USER", "").strip(),
        smtp_password=env.get("SMTP_PASSWORD", "").strip(),
        mail_from=" ".join(env.get("MAIL_FROM", "").split()),
        bid_alerts_price_cents=_price_cents(env.get("BID_ALERTS_PRICE")),
        bid_awards_free_days=max(
            7, min(3650, _int(env.get("BID_AWARDS_FREE_DAYS"), defaults.bid_awards_free_days))
        ),
        renewal_reminder_days=max(
            0, min(30, _int(env.get("RENEWAL_REMINDER_DAYS"), defaults.renewal_reminder_days))
        ),
        backup_time=_backup_time(env.get("BACKUP_TIME"), defaults.backup_time),
        backup_keep_days=max(
            1, min(365, _int(env.get("BACKUP_KEEP_DAYS"), defaults.backup_keep_days))
        ),
        backup_dir=Path(env.get("BACKUP_DIR") or defaults.backup_dir),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
