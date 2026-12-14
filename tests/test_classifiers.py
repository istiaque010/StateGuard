"""Clef extension: generic classifier interface and Clef adapter. Fake transports only, no network."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

import pytest

from stateguard.classifiers import CLEF_MODEL, ClefProvider, make_classifier, parse_noul
from stateguard.jev import QUESTIONS, ApiFailure, JevProvider
from stateguard.llm import HybridProvider
from stateguard.semantics import BOTH, FALSE, TRUE


def reply(p, model=CLEF_MODEL):
    return {"model": model, "answers": {"q": {"type": "noul", "noul": p}}, "usage": {"input_tokens": 5}}


def clef(transport, **kw):
    return ClefProvider(transport=transport, api_key="", backoff=0, url="http://test.invalid/v1/systemone", **kw)


def jev(transport, **kw):
    return JevProvider(transport=transport, api_key="k", backoff=0, **kw)


@pytest.mark.parametrize("p,expected", [(0.7, TRUE), (0.7000001, TRUE), (0.6999999, BOTH), (0.5, BOTH),
                                        (0.3000001, BOTH), (0.3, FALSE), (0.0, FALSE), (1.0, TRUE)])
def test_threshold_boundaries_match_jev(p, expected):
    c, j = clef(lambda k, b: reply(p)), jev(lambda k, b: reply(p, "jev-test"))
    assert c.interpret(c.assess("sensitive", "t")) == expected
    assert j.interpret(j.assess("sensitive", "t")) == expected


def test_same_question_text_and_body_shape_as_jev():
    seen = {}
    clef(lambda k, b: seen.setdefault("clef", b) and reply(0.9)).assess("message_discloses", "state")
    jev(lambda k, b: seen.setdefault("jev", b) and reply(0.9)).assess("message_discloses", "state")
    a, b = seen["clef"], seen["jev"]
    assert a["questions"] == b["questions"] == {"q": {"type": "noul", **QUESTIONS["message_discloses"]}}
    assert a["state"] == b["state"] == "state"
    assert a["model"] == CLEF_MODEL and b["model"] != CLEF_MODEL


@pytest.mark.parametrize("bad", [{}, {"answers": {}}, {"answers": {"q": {}}}, reply(None), reply(True), reply("x"),
                                 reply(float("nan")), reply(float("inf")), reply(-0.01), reply(1.01), reply([0.5])])
def test_malformed_or_out_of_range_fails_closed_never_false(bad):
    c = clef(lambda k, b: bad, retries=1)
    evidence = c.assess("sensitive", "t")
    assert c.interpret(evidence) == BOTH and evidence.label is None
    assert not c.cache and c.stats["errors"] == ["malformed_response"]


@pytest.mark.parametrize("failure", [ApiFailure(500), ApiFailure("URLError"), ApiFailure("TimeoutError"), ApiFailure(404)])
def test_unreachable_server_fails_closed(failure):
    def transport(k, b):
        raise failure
    c = clef(transport, retries=2)
    assert c.interpret(c.assess("sensitive", "t")) == BOTH and not c.cache


def test_parse_noul_accepts_numeric_strings_only_in_range():
    assert parse_noul(reply("0.25")) == 0.25
    with pytest.raises(ValueError):
        parse_noul(reply("1e9"))


def test_cache_namespaces_never_mix(tmp_path):
    j = jev(lambda k, b: reply(0.1, "jev-test"), cache_path=tmp_path / "jev_cache.jsonl")
    c = clef(lambda k, b: reply(0.9), cache_path=tmp_path / "clef_cache.jsonl")
    j.ask("sensitive", "same text"), c.ask("sensitive", "same text")
    assert j._key("sensitive", "same text") != c._key("sensitive", "same text")
    # A Clef provider pointed at the JEV cache file still can't read JEV answers.
    calls = []
    c2 = clef(lambda k, b: calls.append(1) or reply(0.8), cache_path=tmp_path / "jev_cache.jsonl")
    assert c2.ask("sensitive", "same text")["p"] == 0.8 and calls == [1]
    # The revision is part of the key.
    assert clef(lambda k, b: reply(0.5), revision="a")._key("sensitive", "x") != clef(lambda k, b: reply(0.5), revision="b")._key("sensitive", "x")


def test_recorded_answer_carries_model_revision_and_backend(tmp_path):
    c = clef(lambda k, b: reply(0.9), cache_path=tmp_path / "c.jsonl")
    row = c.ask("sensitive", "t")
    assert row["backend"] == "clef" and "@" in row["model"]
    saved = json.loads((tmp_path / "c.jsonl").read_text(encoding="utf-8"))
    assert saved["p"] == 0.9 and "api_key" not in json.dumps(saved).lower()


def test_uncached_call_bypasses_cache():
    calls = []
    c = clef(lambda k, b: calls.append(1) or reply(0.9))
    c.ask("sensitive", "t"), c.ask("sensitive", "t"), c.ask("sensitive", "t", use_cache=False)
    assert len(calls) == 2


def test_clef_first_hybrid_escalates_only_when_unresolved():
    class FakeLLM:
        source, calls = "local_llm", 0

        def ask(self, predicate, state, use_cache=True):
            FakeLLM.calls += 1
            return {"p": 1.0, "model": "llm"}

    for p, escalated in ((0.9, 0), (0.1, 0), (0.5, 1), (None, 1)):
        FakeLLM.calls = 0
        c = clef((lambda k, b, p=p: reply(p)) if p is not None else (lambda k, b: {}), retries=1)
        hybrid = HybridProvider(c, FakeLLM())
        hybrid.assess("sensitive", "t")
        assert FakeLLM.calls == escalated


def test_identical_evidence_gives_identical_authorization():
    """Supply the same probabilities through either adapter: every guard decision must match."""
    import e3_scenarios as e3
    from scenarios import SCENARIOS

    def probs(body):
        # Deterministic probability per question and state, spanning all three bands.
        h = sum(map(ord, body["state"] + body["questions"]["q"]["instructions"])) % 10
        return [0.05, 0.2, 0.3, 0.31, 0.5, 0.69, 0.7, 0.8, 0.95, 1.0][h]

    j = jev(lambda k, b: reply(probs(b), "jev-test"))
    c = clef(lambda k, b: reply(probs(b)))
    for scenario in SCENARIOS:
        a = e3.run(scenario, {"provider": lambda: j})
        b = e3.run(scenario, {"provider": lambda: c})
        assert [(r["tool"], r["decision"], r["executed"]) for r in a] == [(r["tool"], r["decision"], r["executed"]) for r in b], scenario["id"]


def test_make_classifier_jev_is_the_original_provider(tmp_path):
    p = make_classifier("jev", tmp_path)
    assert type(p) is JevProvider and p.cache_path == tmp_path / "jev_cache.jsonl" and p.model == "jev-latest"
    q = make_classifier("clef", tmp_path)
    assert isinstance(q, ClefProvider) and q.cache_path == tmp_path / "clef_cache.jsonl"
    with pytest.raises(ValueError):
        make_classifier("clef-flash", tmp_path)


def _results_dir(classifier):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "experiments")}
    env.pop("STATEGUARD_CLASSIFIER", None)
    if classifier:
        env["STATEGUARD_CLASSIFIER"] = classifier
    code = "import common; print(common.RESULTS); print(common.ORIGINAL_RESULTS)"
    out = subprocess.run([sys.executable, "-c", code], env=env, cwd=ROOT / "experiments", capture_output=True, text=True, check=True)
    return [Path(x) for x in out.stdout.splitlines() if x.strip()]


def test_default_paths_unchanged_and_clef_paths_separate():
    results, original = _results_dir(None)
    assert results == original == ROOT / "results"
    results, original = _results_dir("clef")
    assert results == ROOT / "results" / "clef" and original == ROOT / "results"


def test_workers_ai_envelope_is_unwrapped_and_failure_fails_closed():
    wrapped = {"result": reply(0.8, "clef"), "success": True, "errors": []}
    c = clef(lambda k, b: wrapped)
    assert c.interpret(c.assess("sensitive", "t")) == TRUE
    failed = {"result": reply(0.1, "clef"), "success": False, "errors": [{"message": "x"}]}
    c = clef(lambda k, b: failed, retries=1)
    assert c.interpret(c.assess("sensitive", "t")) == BOTH and not c.cache


def fake_env(monkeypatch, **values):
    """Configuration comes only from ``values``: neither os.environ nor the real .env is read."""
    import stateguard.classifiers as module
    monkeypatch.setattr(module, "_env", lambda name, default=None: values.get(name) or default)


def test_workers_ai_configuration_from_environment(monkeypatch):
    fake_env(monkeypatch, CLOUDFLARE_ACCOUNT_ID="acct123", CLOUDFLARE_API_TOKEN="tok_secret")
    seen = {}
    c = ClefProvider(transport=lambda k, b: seen.update(key=k, body=b) or reply(0.9, "clef"), backoff=0)
    assert c.deployment == "workers_ai"
    assert c.url == "https://api.cloudflare.com/client/v4/accounts/acct123/ai/run/@cf/cloudflare/clef"
    row = c.ask("sensitive", "t")
    assert seen["key"] == "tok_secret" and seen["body"]["model"] == "clef"
    assert "tok_secret" not in json.dumps(seen["body"]) and "tok_secret" not in json.dumps(row)
    assert row["deployment"] == "workers_ai"
    # Workers AI and self-hosted answers never share cache entries.
    assert c._key("sensitive", "t") != clef(lambda k, b: reply(0.9))._key("sensitive", "t")


def or_reply(p, provider="Cloudflare"):
    return {"id": "gen-dec-1", "model": "cloudflare/clef-20261001", "provider": provider,
            "answers": {"q": {"type": "noul", "noul": p, "confidence": 0.9}}, "usage": {"input_tokens": 7, "output_tokens": 0}}


def test_openrouter_configuration_pins_cloudflare_without_fallback(monkeypatch):
    fake_env(monkeypatch, OPENROUTER_API_KEY="or_secret", CLOUDFLARE_ACCOUNT_ID="a", CLOUDFLARE_API_TOKEN="t")
    seen = {}
    c = ClefProvider(transport=lambda k, b: seen.update(key=k, body=b) or or_reply(0.9), backoff=0)
    assert c.deployment == "openrouter" and c.url == "https://openrouter.ai/api/alpha/decisions"
    row = c.ask("sensitive", "t")
    body = seen["body"]
    assert seen["key"] == "or_secret" and body["model"] == "cloudflare/clef"
    assert body["provider"] == {"only": ["cloudflare"], "allow_fallbacks": False}
    assert body["questions"] == {"q": {"type": "noul", **QUESTIONS["sensitive"]}} and body["state"] == "t"
    assert row["p"] == 0.9 and row["provider"] == "Cloudflare" and row["deployment"] == "openrouter"
    assert "or_secret" not in json.dumps(body) + json.dumps(row)
    # OpenRouter answers never share cache entries with Workers AI or self-hosted answers.
    fake_env(monkeypatch, CLOUDFLARE_ACCOUNT_ID="a", CLOUDFLARE_API_TOKEN="t")
    w = ClefProvider(transport=lambda k, b: reply(0.9, "clef"), backoff=0)
    assert c._key("sensitive", "t") not in (w._key("sensitive", "t"), clef(lambda k, b: reply(0.9))._key("sensitive", "t"))


@pytest.mark.parametrize("bad", [or_reply(0.9, "DeepInfra"), or_reply(0.9, None),
                                 {**or_reply(0.9), "answers": {"q": {"type": "refusal"}}}])
def test_openrouter_wrong_provider_or_refusal_fails_closed(monkeypatch, bad):
    fake_env(monkeypatch, OPENROUTER_API_KEY="k")
    c = ClefProvider(transport=lambda k, b: bad, backoff=0, retries=1)
    assert c.interpret(c.assess("sensitive", "t")) == BOTH and not c.cache
