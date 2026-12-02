"""The "Shopping on Amazon?" box (AFFILIATE_AMAZON_LINK) and what the policy
pages say about it."""

from __future__ import annotations

import dataclasses

import pytest
from conftest import ROOT, without_styles
from fastapi.testclient import TestClient

from guheadlines.settings import _amazon_link, load_settings

LINK = "https://www.amazon.com/?tag=example-20"
STATEMENT = "As an Amazon Associate I earn from qualifying purchases."
PAGES = ("/", "/jobs", "/events", "/weather", "/status", "/privacy", "/search?q=wage")


@pytest.fixture()
def client(clean_db):
    from guheadlines.web.app import app, sidebar_cache

    sidebar_cache._data.clear()
    return TestClient(app)


def _set(monkeypatch, **values):
    """Change website settings for one test."""
    from guheadlines.web import app as web

    site = dataclasses.replace(web.settings, **values)
    monkeypatch.setattr(web, "settings", site)
    monkeypatch.setitem(web.templates.env.globals, "settings", site)


def _flat(html: str) -> str:
    return " ".join(without_styles(html).split())


def _box(html: str) -> str:
    sidebar = html.split('<aside class="sidebar">', 1)[1].split("</aside>", 1)[0]
    box = sidebar.split('<section class="panel amazon" aria-labelledby="amazon-title">', 1)[1]
    return box.split("</section>", 1)[0]


def test_amazon_link_setting(monkeypatch):
    for value, link in (
        (f" {LINK} ", LINK),
        ("www.amazon.com/?tag=example-20", LINK),
        ("amazon.com/?tag=example-20", "https://amazon.com/?tag=example-20"),
        ("http://www.amazon.com/?tag=example-20", LINK),
        (
            "https://www.amazon.com/dp/B0EXAMPLE1?tag=example-20&linkCode=ll1",
            "https://www.amazon.com/dp/B0EXAMPLE1?tag=example-20&linkCode=ll1",
        ),
        ("https://amzn.to/3AbCdEf", "https://amzn.to/3AbCdEf"),
        ("amzn.to/3AbCdEf", "https://amzn.to/3AbCdEf"),
        # SiteStripe's newer short links: only Amazon has ".amazon" addresses.
        ("https://link.amazon/B0hbnczAM", "https://link.amazon/B0hbnczAM"),
        (" link.amazon/B0hbnczAM ", "https://link.amazon/B0hbnczAM"),
        ("http://link.amazon/B0hbnczAM", "https://link.amazon/B0hbnczAM"),
    ):
        assert _amazon_link(value) == link, value
    for bad in (
        "",
        None,
        # No tracking ID: Amazon would pay nothing for it.
        "https://www.amazon.com/",
        "https://www.amazon.com/?tag=",
        "https://amzn.to/",
        "https://link.amazon/",
        "https://link.amazon.example.com/B0hbnczAM",
        "https://link-amazon.com/B0hbnczAM",
        # Not Amazon, or a link that hides where it leads.
        "https://amazon.com.example.com/?tag=example-20",
        "https://notamazon.com/?tag=example-20",
        "https://bit.ly/3AbCdEf",
        "https://www.amazon.co.uk/?tag=example-21",
        "javascript:alert(1)",
        '<a href="https://www.amazon.com/?tag=example-20">Amazon</a>',
    ):
        assert _amazon_link(bad) == "", bad

    monkeypatch.setenv("AFFILIATE_AMAZON_LINK", "amzn.to/3AbCdEf")
    assert load_settings().affiliate_amazon_link == "https://amzn.to/3AbCdEf"
    monkeypatch.setenv("AFFILIATE_AMAZON_LINK", "https://link.amazon/B0hbnczAM")
    assert load_settings().affiliate_amazon_link == "https://link.amazon/B0hbnczAM"
    monkeypatch.setenv("AFFILIATE_AMAZON_LINK", "https://www.amazon.com/")
    assert load_settings().affiliate_amazon_link == ""


def test_env_example_has_the_amazon_setting_off():
    lines = (ROOT / ".env.example").read_text().splitlines()
    assert "AFFILIATE_AMAZON_LINK=" in lines
    assert any(STATEMENT in line for line in lines)


def test_no_amazon_box_until_a_link_is_set(client):
    for path in PAGES:
        html = without_styles(client.get(path).text)
        assert "panel amazon" not in html, path
        assert "Amazon" not in html, path
    assert "Amazon" not in client.get("/terms").text


def test_amazon_box_on_every_page(client, monkeypatch):
    donate = "https://paypal.me/example"
    _set(monkeypatch, affiliate_amazon_link=LINK, paypal_donate_link=donate)
    for path in PAGES:
        page = client.get(path)
        box = _box(page.text)
        assert '<h2 id="amazon-title">Shopping on Amazon?</h2>' in box, path
        # Straight to Amazon, never through a redirect of the site's own
        # (such as /go/), which Amazon's rules forbid; marked as a paid link.
        assert (
            f'<a class="btn amazon-link" href="{LINK}" target="_blank" '
            'rel="sponsored noopener">Shop on Amazon ↗</a>'
        ) in box, path
        # Amazon's required sentence, word for word, and no price.
        assert f'<p class="muted small">{STATEMENT}</p>' in box, path
        assert "$" not in box
        # A plain link: no Amazon script, and the strict security rules stay.
        policy = page.headers["content-security-policy"]
        assert "amazon" not in policy and "amzn" not in policy
        assert "<script" not in box
        # Above the coffee box.
        sidebar = page.text.split('<aside class="sidebar">', 1)[1]
        assert sidebar.index("panel amazon") < sidebar.index("panel donate"), path


def test_amazon_box_with_visitor_stats_on_still_links_straight_to_amazon(client, monkeypatch):
    _set(monkeypatch, affiliate_amazon_link=LINK, stats_password="an owner password")
    box = _box(client.get("/").text)
    assert f'href="{LINK}"' in box and "/go/" not in box


def test_policy_pages_disclose_the_amazon_link(client, monkeypatch):
    _set(monkeypatch, affiliate_amazon_link=LINK)
    status = _flat(client.get("/status").text)
    assert f"<strong>Amazon.</strong> {STATEMENT}" in status
    assert "Amazon is a trademark of Amazon.com, Inc. or its affiliates." in status
    assert "not run, sponsored or endorsed by Amazon" in status

    terms = _flat(client.get("/terms").text)
    assert 'The "Shop on Amazon" link is an affiliate link: as an Amazon Associate' in terms

    privacy = _flat(client.get("/privacy").text)
    assert '<h3 id="affiliate-links">Affiliate links</h3>' in privacy
    assert 'that means the "Shop on Amazon" link. These are plain links' in privacy
    assert STATEMENT in privacy
    assert "<tr><td>Affiliate cookies</td><td>Amazon, after you follow a link from" in privacy
    assert "<li>Amazon, which learns only that a visit came from" in privacy


def test_privacy_policy_names_both_kinds_of_affiliate_links(client, monkeypatch):
    _set(
        monkeypatch,
        affiliate_amazon_link=LINK,
        affiliate_hotels_link="https://hotels.example.com/guam?aid=12345",
    )
    privacy = _flat(client.get("/privacy").text)
    assert (
        'that means the "Plan a trip" links to booking websites, and the "Shop on Amazon" link.'
    ) in privacy
    assert "<td>Amazon and the booking websites, after you follow a link" in privacy
    assert 'the "Plan a trip" box, which learn only that a visit came from' in privacy

    # Travel links alone: affiliate cookies, and nothing about Amazon.
    _set(monkeypatch, affiliate_amazon_link="")
    privacy = _flat(client.get("/privacy").text)
    assert '<h3 id="affiliate-links">Affiliate links</h3>' in privacy
    assert "<td>the booking websites, after you follow a link" in privacy
    assert "Amazon" not in privacy
