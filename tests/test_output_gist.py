from types import SimpleNamespace

from app.output import GistPublisher


def test_gist_publisher_deduplicates_and_passes_timeout():
    calls = []

    def fake_patch(url, *, headers, json, timeout):
        calls.append((url, headers, json, timeout))
        return SimpleNamespace(status_code=200, text="ok")

    publisher = GistPublisher("tok_123", "gist_abc", timeout=12, http_patch=fake_patch)

    assert publisher.publish("<tv><channel id='1'/></tv>") is True
    assert len(calls) == 1
    assert calls[0][0] == "https://api.github.com/gists/gist_abc"
    assert calls[0][3] == 12

    # Identical content skipped
    assert publisher.publish("<tv><channel id='1'/></tv>") is True
    assert len(calls) == 1

    # Changed content triggers new upload
    assert publisher.publish("<tv><channel id='1'/><programme/></tv>") is True
    assert len(calls) == 2

    # Separate instance has isolated state
    other = GistPublisher("tok_123", "gist_abc", http_patch=fake_patch)
    assert other.publish("<tv><channel id='1'/><programme/></tv>") is True
    assert len(calls) == 3


def test_gist_publisher_skips_when_credentials_missing():
    called = False

    def fake_patch(*args, **kwargs):
        nonlocal called
        called = True
        return SimpleNamespace(status_code=200, text="ok")

    publisher = GistPublisher("", "", http_patch=fake_patch)
    assert publisher.publish("<tv/>") is False
    assert called is False
