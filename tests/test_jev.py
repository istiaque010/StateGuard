"""JEV provider behavior, using fake transports only: these tests make no network calls."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from stateguard.jev import ApiFailure, JevProvider
from stateguard.semantics import BOTH, FALSE, TRUE

SECRET = "apikey_test_secret"


def reply(p):
    return {"model": "jev-test", "answers": {"q": {"type": "noul", "noul": p}}, "usage": {"input_tokens": 7}}


def provider(transport, **kwargs):
    return JevProvider(transport=transport, api_key=SECRET, backoff=0, **kwargs)


@pytest.mark.parametrize("p,expected", [(0.7, TRUE), (0.99, TRUE), (0.3, FALSE), (0.0, FALSE), (0.5, BOTH), (0.69, BOTH), (0.31, BOTH)])
def test_thresholds(p, expected):
    jev = provider(lambda key, body: reply(p))
    assert jev.interpret(jev.assess("sensitive", "text")) == expected


def test_request_uses_noul_and_never_puts_key_in_body():
    seen = {}

    def transport(key, body):
        seen.update(key=key, body=body)
        return reply(0.9)

    provider(transport).assess("sensitive", "text")
    assert seen["key"] == SECRET
    assert seen["body"]["questions"]["q"]["type"] == "noul"
    assert SECRET not in json.dumps(seen["body"])


@pytest.mark.parametrize("failure", [ApiFailure(401), ApiFailure(429), ApiFailure(529), ApiFailure("URLError")])
def test_failure_fails_closed_and_is_not_cached(failure):
    calls = []

    def transport(key, body):
        calls.append(1)
        raise failure

    jev = provider(transport, retries=2)
    evidence = jev.assess("sensitive", "text")
    assert jev.interpret(evidence) == BOTH and evidence.label is None
    assert jev.stats["errors"] and not jev.cache
    assert len(calls) == (1 if failure.args[0] == 401 else 2)


@pytest.mark.parametrize("bad", [{}, {"answers": {"q": {}}}, reply(1.5), reply("x")])
def test_malformed_response_fails_closed(bad):
    jev = provider(lambda key, body: bad, retries=1)
    assert jev.interpret(jev.assess("sensitive", "text")) == BOTH


def test_retry_then_success():
    attempts = []

    def transport(key, body):
        attempts.append(1)
        if len(attempts) == 1:
            raise ApiFailure(429)
        return reply(0.8)

    assert provider(transport).interpret(provider(transport).assess("sensitive", "text")) == TRUE


def test_cache_reuse_persistence_and_no_secret(tmp_path):
    path, calls = tmp_path / "cache.jsonl", []

    def transport(key, body):
        calls.append(1)
        return reply(0.9)

    jev = provider(transport, cache_path=path)
    jev.assess("sensitive", "private text")
    jev.assess("sensitive", "private text")
    jev.assess("message_discloses", "private text")
    assert len(calls) == 2 and jev.stats["cache_hits"] == 1
    assert provider(transport, cache_path=path).assess("sensitive", "private text").label == 0.9
    assert len(calls) == 2
    stored = path.read_text(encoding="utf-8")
    assert SECRET not in stored and "private text" not in stored


def test_changed_text_gets_new_assessment():
    jev = provider(lambda key, body: reply(0.1 if "benign" in body["state"] else 0.9))
    assert jev.interpret(jev.assess("sensitive", "benign")) == FALSE
    assert jev.interpret(jev.assess("sensitive", "changed")) == TRUE
