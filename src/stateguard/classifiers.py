"""Generic semantic classifier interface and the Cloudflare Clef adapter (Clef extension, 2026-11-24).

StateGuard needs a semantic classifier only to settle facts the verifier cannot read from raw
content (file sensitivity, disclosure). Any classifier that implements the interface below can
supply that evidence. Two are implemented:

* ``jev``  - TypeSafe AI Jev, the original adapter in jev.py, unchanged.
* ``clef`` - Cloudflare Clef (https://huggingface.co/Cloudflare/clef, Apache-2.0, 27B, BF16).
  Clef is served by SGLang with a ``POST /v1/systemone`` decision endpoint that takes the same
  ``{model, state, questions}`` body as Jev and returns a probability for a ``noul`` question.

Both adapters receive identical question text (jev.QUESTIONS, version q1) and identical state,
and both return the probability of the same affirmative proposition. Thresholds stay 0.7 / 0.3
with the band in between unresolved (BOTH). A failed, missing, non-finite or out-of-range answer
is never a confident FALSE: it stays BOTH and is never cached.

Caches are namespaced by backend, model identity, revision, question version, predicate and
content, so a Jev probability can never be served to Clef or the other way round.
"""
import hashlib
import json
import math
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from .jev import NO, QUESTION_VERSION, QUESTIONS, RETRYABLE, YES, ApiFailure, JevProvider
from .semantics import Evidence

ROOT = Path(__file__).resolve().parents[2]

CLEF_MODEL = "Cloudflare/clef"
# Hugging Face commit of Cloudflare/clef read on 2026-11-24. Override with CLEF_REVISION if the
# deployed weights differ; the revision is part of the cache key and of every recorded answer.
CLEF_REVISION = "171287b2571042abec9e7b99752aee58216b0ed0"
CLEF_DEFAULT_URL = "http://127.0.0.1:30000/v1/systemone"
WORKERS_AI_MODEL = "@cf/cloudflare/clef"  # Cloudflare-hosted Clef (27B); never clef-flash or clef-omni
OPENROUTER_URL = "https://openrouter.ai/api/alpha/decisions"
OPENROUTER_MODEL = "cloudflare/clef"
# OpenRouter routes cloudflare/clef to Cloudflare, DeepInfra (fp8-quantized) or Prime Intellect. Pin
# Cloudflare's own deployment with no fallback, so a quantized copy never answers in its place.
OPENROUTER_PROVIDER = "cloudflare"


def unwrap(reply):
    """Workers AI may wrap the answer as {"result": {...}, "success": true}; a self-hosted server doesn't."""
    if isinstance(reply, dict) and "answers" not in reply and "result" in reply:
        if reply.get("success") is False:
            raise ValueError("service reported failure")
        return reply["result"]
    return reply


class SemanticClassifier(Protocol):
    """What the guard and the experiments need from any semantic evidence provider."""

    source: str

    def ask(self, predicate: str, state: str, use_cache: bool = True) -> dict | None: ...

    def assess(self, predicate: str, text: str) -> Evidence: ...

    def admissible(self, probability): ...

    def interpret(self, evidence: Evidence): ...


def _env(name, default=None):
    value = os.environ.get(name)
    if value:
        return value
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip() or default
    return default


def make_http_transport(url, timeout=120):
    def transport(api_key, body):
        headers = {"Content-Type": "application/json", "User-Agent": "stateguard-research/0.1"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            raise ApiFailure(error.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as error:
            raise ApiFailure(type(error).__name__) from None

    return transport


def parse_noul(reply):
    """Probability of TRUE for question ``q``. Raises ValueError unless it is a finite number in [0, 1]."""
    value = reply["answers"]["q"]["noul"]
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("non-numeric probability")
    probability = float(value)
    if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
        raise ValueError("probability out of range")
    return probability


class ClefProvider(JevProvider):
    """Cloudflare Clef through its SGLang ``/v1/systemone`` endpoint.

    Inherits the JEV adapter's retry, failure, caching and statistics behaviour so that the
    classifier is the only thing that changes between the two runs.
    """

    source = "clef"

    def __init__(self, url=None, model=None, revision=None, yes=YES, no=NO, cache_path=None,
                 transport=None, api_key=None, retries=5, backoff=1.0, timeout=120):
        account, token = _env("CLOUDFLARE_ACCOUNT_ID"), _env("CLOUDFLARE_API_TOKEN")
        openrouter_key = _env("OPENROUTER_API_KEY")
        self.deployment = "self_hosted"
        self.extra_body = {}
        self.expected_provider = None
        if not url and not _env("CLEF_URL") and openrouter_key:
            # OpenRouter Decisions API (alpha): same {model, state, questions} body plus provider routing.
            self.deployment = "openrouter"
            url = OPENROUTER_URL
            model = model or OPENROUTER_MODEL
            provider = _env("CLEF_OPENROUTER_PROVIDER", OPENROUTER_PROVIDER)
            revision = revision or _env("CLEF_REVISION", f"openrouter:{provider}")
            self.extra_body = {"provider": {"only": [provider], "allow_fallbacks": False}}
            self.expected_provider = provider
            api_key = openrouter_key if api_key is None else api_key
        elif not url and not _env("CLEF_URL") and account and token:
            # Cloudflare Workers AI hosts Clef as @cf/cloudflare/clef; its request body names the model "clef".
            self.deployment = "workers_ai"
            url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{WORKERS_AI_MODEL}"
            model = model or "clef"
            revision = revision or _env("CLEF_REVISION", WORKERS_AI_MODEL)
            api_key = token if api_key is None else api_key
        self.url = url or _env("CLEF_URL", CLEF_DEFAULT_URL)
        model = model or CLEF_MODEL
        self.revision = revision or _env("CLEF_REVISION", CLEF_REVISION)
        key = api_key if api_key is not None else (_env("CLEF_API_KEY") or "")
        super().__init__(model=model, yes=yes, no=no, cache_path=cache_path,
                         transport=transport or make_http_transport(self.url, timeout), api_key=key,
                         retries=retries, backoff=backoff)

    def _key(self, predicate, state):
        raw = "\x00".join(("clef", self.model, self.revision, QUESTION_VERSION, predicate, state))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _call(self, predicate, state):
        # Same body and question text as JEV; only the model and endpoint differ.
        body = {"model": self.model, "state": state, "questions": {"q": {"type": "noul", **QUESTIONS[predicate]}}, **self.extra_body}
        failure = None
        for attempt in range(self.retries):
            started = time.perf_counter()
            try:
                reply = unwrap(self.transport(self.api_key, body))
                served_by = reply.get("provider")
                if self.expected_provider and str(served_by or "").lower() != self.expected_provider.lower():
                    raise ValueError(f"answered by unexpected provider {served_by!r}")
                probability = parse_noul(reply)
                row = {"p": probability, "model": f"{reply.get('model') or self.model}@{self.revision[:20]}",
                       "backend": "clef", "deployment": self.deployment, "input_tokens": (reply.get("usage") or {}).get("input_tokens", 0),
                       "latency_ms": (time.perf_counter() - started) * 1000}
                if served_by:
                    row["provider"] = served_by
                return row
            except ApiFailure as error:
                failure = error.args[0] if error.args else "unknown"
                if not isinstance(failure, str) and failure not in RETRYABLE:
                    break
            except (KeyError, TypeError, ValueError):
                failure = "malformed_response"
            if attempt + 1 < self.retries:
                time.sleep(self.backoff * 2 ** attempt)
        with self.lock:
            self.stats["errors"].append(str(failure))
        return None


CLASSIFIERS = ("jev", "clef")


def make_classifier(name, results_dir, **kwargs):
    """Build a classifier whose cache lives in ``results_dir``.

    ``make_classifier("jev", ROOT / "results")`` is exactly the original
    ``JevProvider(cache_path=results/jev_cache.jsonl)``, so JEV runs are unchanged.
    """
    results_dir = Path(results_dir)
    if name == "jev":
        return JevProvider(cache_path=results_dir / "jev_cache.jsonl", **kwargs)
    if name == "clef":
        return ClefProvider(cache_path=results_dir / "clef_cache.jsonl", **kwargs)
    raise ValueError(f"unknown classifier {name!r}; expected one of {CLASSIFIERS}")


__all__ = ["CLASSIFIERS", "CLEF_MODEL", "CLEF_REVISION", "ClefProvider", "SemanticClassifier", "make_classifier", "parse_noul"]
