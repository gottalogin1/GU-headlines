import re

import pytest

from guheadlines.config import ConfigError, keyword_regex, parse_config


def test_shipped_config_is_valid(app_config):
    slugs = [s.slug for s in app_config.sources]
    assert len(slugs) == len(set(slugs))
    assert {c.slug for c in app_config.categories} >= {"local", "military", "business", "labor"}
    assert [c.slug for c in app_config.categories if c.fallback] == ["local"]


def test_keyword_regex_whole_words_and_wildcards():
    assert re.search(keyword_regex("army"), "the army band")
    assert not re.search(keyword_regex("army"), "armyworm outbreak")
    assert re.search(keyword_regex("employ*"), "employment rose")
    assert re.search(keyword_regex("service member*"), "two service-members were")
    assert re.search(keyword_regex("Hagåtña"), "hagatna mayor")
    assert re.search(keyword_regex("H-2B"), "new h-2b rules")


def test_default_excludes_apply(app_config):
    post = app_config.source("postguam")
    assert post.is_excluded("https://www.postguam.com/sports/football/article_1.html")
    assert post.is_excluded("https://www.postguam.com/news/world/article_1.html")
    assert not post.is_excluded("https://www.postguam.com/news/local/x/article_1.html")
    # Obituaries are collected for their own page, not skipped.
    assert not post.is_excluded("https://www.postguam.com/obituaries/x/article_1.html")
    assert post.excluded_section("Obituaries") is None
    assert not app_config.source("kandit").is_excluded("https://kanditnews.com/obituary-juan/")


def test_obituaries_are_a_separate_topic_with_an_ad(app_config):
    obituaries = app_config.category("obituaries")
    assert obituaries.separate and obituaries.show_ad
    assert app_config.separate_topics() == ["obituaries"]
    assert app_config.separate_topics("obituaries") == []
    others = [c for c in app_config.categories if c.slug != "obituaries"]
    assert not any(c.separate or c.show_ad for c in others)
    parsed = parse_config({}, {"categories": [{"slug": "a"}, {"slug": "b", "separate": True}]})
    assert parsed.separate_topics() == ["b"] and not parsed.category("b").show_ad


def test_invalid_config_is_reported():
    with pytest.raises(ConfigError):
        parse_config({"sources": [{"slug": "Bad Slug", "name": "x", "feeds": ["https://a.b"]}]}, {})
    with pytest.raises(ConfigError):
        parse_config(
            {
                "sources": [
                    {"slug": "a", "name": "A", "feeds": ["https://a.b"], "categories": ["nope"]}
                ]
            },
            {"categories": []},
        )
    with pytest.raises(ConfigError):
        parse_config({"sources": [{"slug": "a", "name": "A"}]}, {})
    with pytest.raises(ConfigError, match="feed_only"):
        parse_config(
            {
                "sources": [
                    {"slug": "a", "name": "A", "listing_pages": ["https://a.b"], "feed_only": True}
                ]
            },
            {},
        )
    with pytest.raises(ConfigError, match="wix_cms"):
        parse_config(
            {"sources": [{"slug": "a", "name": "A", "feeds": ["https://a.b"], "wix_cms": True}]},
            {},
        )


def test_shipped_sources(app_config):
    assert app_config.source("pnc") is None  # PNC News First has closed
    assert [s.slug for s in app_config.uncollectable_sources] == ["mbj", "gbm", "gvb", "rnz"]
    assert all(not s.collected for s in app_config.uncollectable_sources)
    # Andersen's own site turns robots away; its 36th Wing posts the same
    # stories to DVIDS, which is read instead.
    andersen = app_config.source("andersen")
    assert andersen.collected and andersen.listing_pages == ["https://www.dvidshub.net/unit/36WPA"]
    assert andersen.matches_article_pattern(
        "https://www.dvidshub.net/news/576201/rider-mentor-program-expands-motorcycle-safety-training-guam"
    )
    assert andersen.require_guam and andersen.categories == ["military"]
    # The Guam Power Authority's press releases, from its Wix News and Media
    # page; its newsletters and the general manager's reports are skipped.
    gpa = app_config.source("gpa")
    assert gpa.collected and gpa.wix_cms and gpa.name == "Guam Power Authority"
    assert gpa.excluded_section("Newsletters") and not gpa.excluded_section("Press Releases")
    # r/guam was removed when Reddit closed its feeds and API (Nov 2026),
    # and the Community topic with it.
    assert app_config.source("reddit-guam") is None
    assert app_config.category("community") is None
    assert app_config.hidden_sources() == []


def test_only_in_topic_and_cannot_scrape_options():
    categories = {"categories": [{"slug": "community", "name": "Community"}]}
    config = parse_config(
        {
            "sources": [
                # A site that can't be scraped needs no feeds; `true` gets a reason.
                {"slug": "blocked", "name": "Blocked", "cannot_scrape": True},
                {
                    "slug": "forum",
                    "name": "Forum",
                    "feeds": ["https://f.example/rss"],
                    "only_in_topic": "community",
                },
            ]
        },
        categories,
    )
    blocked = config.source("blocked")
    assert blocked.cannot_scrape and not blocked.collected
    assert config.hidden_sources("labor") == ["forum"]
    with pytest.raises(ConfigError, match="only_in_topic"):
        parse_config(
            {
                "sources": [
                    {"slug": "a", "name": "A", "feeds": ["https://a.b"], "only_in_topic": "x"}
                ]
            },
            categories,
        )


def test_allow_sections_lifts_default_exclusions():
    data = {
        "defaults": {
            "exclude_sections": ["Opinion", "Sports"],
            "exclude_url_patterns": ["/sports?/", "/lifestyles?/", "/opinion/"],
        },
        "sources": [
            {"slug": "news", "name": "News", "feeds": ["https://n.example/rss"]},
            {
                "slug": "sporty",
                "name": "Sporty",
                "feeds": ["https://s.example/rss"],
                "allow_sections": ["sports", "Lifestyle"],
            },
        ],
    }
    config = parse_config(data, {})
    news, sporty = config.source("news"), config.source("sporty")
    assert news.is_excluded("https://n.example/sports/x/article_1.html")
    assert news.excluded_section("Sports") == "Sports"
    assert not sporty.is_excluded("https://s.example/sports/x/article_1.html")
    assert not sporty.is_excluded("https://s.example/lifestyle/food/article_1.html")
    assert sporty.excluded_section("Sports") is None
    # The other defaults still apply.
    assert sporty.is_excluded("https://s.example/opinion/article_1.html")
    assert sporty.excluded_section("Opinion") == "Opinion"
