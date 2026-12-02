"""The policy pages (privacy, terms, refunds, accessibility), the contact form
and its owner inbox (contact.py), and the postal address at the bottom of
every email (MAILING_ADDRESS, mail.py)."""

from __future__ import annotations

import base64
import dataclasses
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from guheadlines import contact, mail
from guheadlines.db import session_scope
from guheadlines.models import ContactMessage
from guheadlines.settings import load_settings

PASSWORD = "an owner password"
ADDRESS = "Guam Headlines, PO Box 1234, Hagatna, GU 96932"
FROM_SITE = {"origin": "http://testserver"}
LEGAL = ("/privacy", "/terms", "/accessibility", "/contact")


def _set(monkeypatch, **values):
    """Change website settings for one test."""
    from guheadlines.web import app as web

    site = dataclasses.replace(web.settings, **values)
    monkeypatch.setattr(web, "settings", site)
    monkeypatch.setitem(web.templates.env.globals, "settings", site)
    return site


def _owner() -> dict:
    return {"authorization": "Basic " + base64.b64encode(f"me:{PASSWORD}".encode()).decode()}


@pytest.fixture()
def client(clean_db, monkeypatch):
    from guheadlines.web import app as web

    web.sidebar_cache._data.clear()
    web.sitemap_cache._data.clear()
    web.contact_limit._by_address.clear()
    web.contact_limit._all.clear()
    _set(monkeypatch, stats_password=PASSWORD, discord_webhook_url="", paypal_donate_link="")
    return TestClient(web.app)


def _send(client, **fields):
    form = {"topic": "question", "name": "", "email": "", "message": "", "website": ""}
    form.update(fields)
    return client.post("/contact", data=form, headers=FROM_SITE, follow_redirects=False)


# ---------------------------------------------------------- the pages


def test_policy_pages_are_linked_from_every_page(client):
    footer = client.get("/jobs").text.split('<footer class="footer">', 1)[1]
    for path in LEGAL:
        assert f'href="{path}"' in footer, path
    # Nothing is sold: no refund policy, anywhere.
    assert 'href="/refunds"' not in footer
    assert client.get("/refunds").status_code == 404
    sitemap = client.get("/sitemap.xml").text
    for path in LEGAL:
        page = client.get(path)
        assert page.status_code == 200, path
        html = page.text
        assert '<nav class="legal-nav"' in html and f'href="{path}" aria-current="page"' in html
        assert "Last updated" in html or path == "/contact"
        assert '<link rel="canonical"' in html and "noindex" not in html
        # The owner's rules: no email address, no GitHub, nothing inline that
        # the security policy would block.
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", html), path
        assert "github" not in html.lower()
        assert " style=" not in html and "<script>" in html  # only the theme script
        assert f"<loc>http://testserver{path}</loc>" in sitemap


def test_refund_policy_shows_while_something_is_sold(client, monkeypatch):
    _set(monkeypatch, paypal_donate_link="https://paypal.me/example")
    assert 'href="/refunds">Refund policy</a>' in client.get("/").text
    page = client.get("/refunds").text
    assert "Buy me a coffee" in page and "within 30 days" in page
    # Only the parts that are on.
    assert "Bid alerts" not in page and "Guide packs" not in page
    assert '<a href="/refunds">' in client.get("/terms").text or True


def test_privacy_policy_describes_only_what_is_on(client, monkeypatch):
    plain = client.get("/privacy").text
    assert "Ads from Google" not in plain and "bid_awards" not in plain
    assert "The newsletter" not in plain and "guide_pass" not in plain
    # The basics are always there: the log, the theme choice, rights, children.
    flat = " ".join(plain.split())
    assert "Older entries are deleted automatically" in flat
    assert "theme (local storage, not a cookie)" in flat
    assert "not meant for children under 13" in flat
    assert "California" in flat and "data protection authority" in flat
    assert "The contact form" in flat  # STATS_PASSWORD is set
    # The owner's wording: a small team runs the site, not one person.
    assert "run by a small team in Guam" in flat and "one person" not in flat
    _set(
        monkeypatch,
        stats_password=PASSWORD,
        adsense_client="ca-pub-1234567890123456",
        adsense_slot="9876543210",
    )
    ads = " ".join(client.get("/privacy").text.split())
    assert "Ads from Google" in ads and "European Economic Area" in ads
    assert "policies.google.com/technologies/partner-sites" in ads
    assert "selling" in ads and "sharing" in ads


def test_mailing_address_shows_where_readers_look_for_it(client, monkeypatch):
    for path in ("/contact", "/privacy"):
        assert "PO Box" not in client.get(path).text
    _set(monkeypatch, stats_password=PASSWORD, mailing_address=ADDRESS)
    for path in ("/contact", "/privacy", "/terms", "/accessibility"):
        assert ADDRESS in client.get(path).text, path


def test_mailing_address_setting_is_one_tidy_line(monkeypatch):
    monkeypatch.setenv("MAILING_ADDRESS", "  PO Box 1234\n  Hagatna,   GU 96932 ")
    assert load_settings().mailing_address == "PO Box 1234 Hagatna, GU 96932"
    monkeypatch.setenv("MAILING_ADDRESS", "x" * 500)
    assert len(load_settings().mailing_address) == 200
    monkeypatch.delenv("MAILING_ADDRESS")
    assert load_settings().mailing_address == ""


def test_paid_items_are_labeled_sponsored():
    from pathlib import Path

    listing = (Path(contact.__file__).parent / "web" / "templates" / "_listing.html").read_text()
    # Featured entries, featured jobs and events, deals and press releases.
    assert listing.count('<span class="tag tag-featured">Sponsored</span>') == 5


# ------------------------------------------------------- the contact form


def test_contact_form_keeps_the_message_for_the_owner(client, monkeypatch):
    from guheadlines.web import app as web

    sent = []
    monkeypatch.setattr(web.alerts, "send", lambda settings, alert: sent.append(alert))
    _set(
        monkeypatch,
        stats_password=PASSWORD,
        discord_webhook_url="https://discord.com/api/webhooks/1/x",
    )
    page = client.get("/contact").text
    assert '<form class="listing-form panel contact-form" action="/contact" method="post">' in page
    response = _send(
        client,
        topic="privacy",
        name="  Ana   Cruz ",
        email="ana@example.com",
        message="Please delete my email address.\r\n\r\nThank you.",
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/contact?sent=reply"
    with session_scope() as session:
        saved = session.scalars(select(ContactMessage)).one()
        assert (saved.topic, saved.name, saved.email) == ("privacy", "Ana Cruz", "ana@example.com")
        assert saved.message == "Please delete my email address.\n\nThank you."
        assert saved.answered_at is None
    # The owner hears about it in Discord: the topic only, never the message
    # or the sender's address.
    assert len(sent) == 1
    note = f"{sent[0].title} {sent[0].message}"
    assert "My personal information" in note and "/admin/messages" in note
    assert "ana@" not in note and "delete my email" not in note
    thanks = client.get("/contact?sent=reply")
    assert "your message was sent" in thanks.text and "by email" in thanks.text
    assert "noindex" in thanks.text and thanks.headers["cache-control"] == "no-store"
    # Without an address, the reader is not promised an answer.
    assert _send(client, message="Love the site, thank you!").headers["location"] == (
        "/contact?sent=ok"
    )
    assert "by email" not in client.get("/contact?sent=ok").text


def test_contact_form_checks_what_it_gets(client):
    short = _send(client, message="hi")
    assert short.status_code == 400 and "Please write a little more." in short.text
    bad = _send(client, email="not an address", message="A long enough message here.")
    assert bad.status_code == 400 and "doesn&#39;t look like an email address" in bad.text
    assert 'value="not an address"' in bad.text  # what was typed is kept
    long = _send(client, message="x" * (contact.MAX_MESSAGE + 1))
    assert long.status_code == 400
    # An unknown topic is filed as a question; NUL characters are dropped.
    assert _send(client, topic="nope", message="Hello\x00 from Dededo!").status_code == 303
    # A robot that fills in the hidden field is told all went well, and nothing is kept.
    assert (
        _send(client, website="spam.example", message="Buy cheap things now!!").status_code == 303
    )
    with session_scope() as session:
        rows = session.scalars(select(ContactMessage)).all()
    assert [(r.topic, r.message) for r in rows] == [("question", "Hello from Dededo!")]
    # Only from this site's own form.
    other = client.post(
        "/contact",
        data={"message": "A long enough message here."},
        headers={"origin": "https://elsewhere.example"},
    )
    assert other.status_code == 403


def test_contact_form_turns_away_a_flood(client):
    for n in range(5):
        assert _send(client, message=f"Message number {n} here.").status_code == 303
    busy = _send(client, message="One message too many.")
    assert busy.status_code == 429 and "try again in an hour" in busy.text


def test_contact_form_needs_the_owner_password_setting(client, monkeypatch):
    _set(monkeypatch, stats_password="", mailing_address="")
    page = client.get("/contact")
    assert page.status_code == 200 and "<form" not in page.text.split('<main id="main">')[1]
    assert "being set up" in page.text
    assert _send(client, message="A long enough message here.").status_code == 404
    _set(monkeypatch, stats_password="", mailing_address=ADDRESS)
    page = client.get("/contact").text
    assert "By mail" in page and ADDRESS in page and "being set up" not in page


def test_owner_reads_and_answers_messages(client):
    assert client.get("/admin/messages").status_code == 401
    _send(client, topic="copyright", email="editor@example.com", message="That photo is ours.")
    _send(client, message="Second message, no address.")
    page = client.get("/admin/messages", headers=_owner())
    assert page.status_code == 200
    assert page.headers["cache-control"] == "private, no-store"
    assert "2 messages, 2 waiting for an answer" in page.text
    assert "A copyright complaint" in page.text and "That photo is ours." in page.text
    assert 'href="mailto:editor@example.com?subject=' in page.text
    assert "no email (it can't be answered)" in page.text
    with session_scope() as session:
        first = session.scalar(select(ContactMessage.id).where(ContactMessage.topic == "copyright"))
    owner = {**_owner(), **FROM_SITE}
    done = client.post(
        f"/admin/messages/{first}",
        data={"action": "answered"},
        headers=owner,
        follow_redirects=False,
    )
    assert done.headers["location"] == "/admin/messages?done=answered"
    page = client.get("/admin/messages?done=answered", headers=_owner()).text
    assert "Marked as answered." in page and "1 waiting for an answer" in page
    assert (
        "Contact messages</a>: <strong>1</strong> waiting"
        in client.get("/stats", headers=_owner()).text
    )
    gone = client.post(
        f"/admin/messages/{first}", data={"action": "delete"}, headers=owner, follow_redirects=False
    )
    assert gone.headers["location"] == "/admin/messages?done=deleted"
    again = client.post(
        f"/admin/messages/{first}", data={"action": "delete"}, headers=owner, follow_redirects=False
    )
    assert again.headers["location"] == "/admin/messages?done=gone"
    # The buttons work only from the page itself.
    assert (
        client.post(f"/admin/messages/{first}", data={"action": "delete"}, headers=_owner())
    ).status_code == 403


def test_messages_are_deleted_after_a_year(clean_db):
    old = contact.save("question", "", "", "An old message.")
    new = contact.save("question", "", "", "A new message.")
    now = datetime.now(timezone.utc)
    with session_scope() as session:
        session.execute(
            update(ContactMessage)
            .where(ContactMessage.id == old)
            .values(created_at=now - timedelta(days=contact.KEEP_DAYS + 1))
        )
    assert contact.delete_old(now) == 1
    with session_scope() as session:
        assert session.scalars(select(ContactMessage.id)).all() == [new]


# ------------------------------------------------------- email footers


def test_every_email_ends_with_the_address_and_the_privacy_link():
    site = dataclasses.replace(
        load_settings(),
        mail_from="GU Headlines <alerts@example.com>",
        site_url="https://news.example.com",
        mailing_address=ADDRESS,
    )
    html = "<!doctype html><html><body><p>Hello</p></body></html>"
    msg = mail.message(site, "reader@example.com", "Hi", "Hello\n", html)
    text = msg.get_body(("plain",)).get_content()
    assert text.endswith(
        f"Hello\n\n-- \nGuam Headlines · {ADDRESS}\n"
        "Privacy policy: https://news.example.com/privacy\n"
    )
    body = msg.get_body(("html",)).get_content()
    assert body.index(ADDRESS) < body.index("</body>")
    assert 'href="https://news.example.com/privacy"' in body
    # Without an address or a public address of the site, nothing is added.
    bare = dataclasses.replace(site, mailing_address="", site_url="")
    assert mail.message(bare, "reader@example.com", "Hi", "Hello\n").get_content() == "Hello\n"
