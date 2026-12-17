"""Update feed from the environment (a mirror or in-house release host) and
the HTTPS proxy selection (HTTPS_PROXY / ALL_PROXY, with NO_PROXY)."""

import pytest

from freefall.update import Feed, UpdateError, custom_feed, default_feed, https_proxy


def test_custom_feed_from_env():
    f = custom_feed({
        "FREEFALL_UPDATE_API_BASE": "https://api.example.cn",
        "FREEFALL_UPDATE_DOWNLOAD_BASE": "https://dl.example.cn",
    })
    assert f.api_base == "https://api.example.cn" and f.download_base == "https://dl.example.cn"
    assert f.allowed == frozenset({"api.example.cn", "dl.example.cn"})
    f.check_url("https://dl.example.cn/releases/download/v1/x.dmg")
    with pytest.raises(UpdateError, match="Refused"):
        f.check_url("https://github.com/x")


def test_custom_feed_requires_https_and_no_credentials():
    with pytest.raises(UpdateError):
        custom_feed({"FREEFALL_UPDATE_DOWNLOAD_BASE": "http://dl.example.cn"})
    with pytest.raises(UpdateError):
        custom_feed({"FREEFALL_UPDATE_API_BASE": "https://user:pw@api.example.cn"})
    assert custom_feed({}) is None


def test_default_feed_uses_the_environment(monkeypatch):
    for name in ("FREEFALL_UPDATE_TEST_FEED", "FREEFALL_UPDATE_API_BASE", "FREEFALL_UPDATE_REPO"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FREEFALL_UPDATE_DOWNLOAD_BASE", "https://dl.example.cn")
    assert default_feed().download_base == "https://dl.example.cn"
    monkeypatch.delenv("FREEFALL_UPDATE_DOWNLOAD_BASE")
    plain = default_feed()
    assert isinstance(plain, Feed) and plain.api_base == "https://api.github.com"


def test_https_proxy_selection(monkeypatch):
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    assert https_proxy("github.com") is None
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    assert https_proxy("github.com") == ("127.0.0.1", 7890)
    monkeypatch.setenv("NO_PROXY", "localhost, .internal, github.com")
    assert https_proxy("github.com") is None
    assert https_proxy("api.example.cn") == ("127.0.0.1", 7890)
    monkeypatch.setenv("HTTPS_PROXY", "socks5://127.0.0.1:1080")
    assert https_proxy("api.example.cn") is None
