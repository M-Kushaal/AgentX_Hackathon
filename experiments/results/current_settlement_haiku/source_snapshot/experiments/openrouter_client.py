"""Small OpenRouter client with a persistent, conservative research spend ledger.

Only request bodies and responses are logged. Authorization stays in memory.
There are no automatic retries. Uncertain/missing billing stops further calls.
"""
from __future__ import annotations

import json
import math
import sqlite3
import time
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://openrouter.ai/api/v1"
RATE_CAPS = {
    "deepseek/deepseek-v4.1-flash-1017": (Decimal("0.5"), Decimal("2")),
    "google/gemini-3.8-flash": (Decimal("1"), Decimal("5")),
}


class ResearchError(RuntimeError):
    pass


def read_env(path=ROOT / ".env"):
    values = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def amount(value):
    try:
        number = Decimal(str(value))
    except Exception as error:
        raise ResearchError("Invalid accounting amount") from error
    if not number.is_finite() or number < 0:
        raise ResearchError("Invalid accounting amount")
    return number


class Ledger:
    """A single project ledger survives process failures and separate runs."""
    def __init__(self, path, limit):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.limit = amount(limit)
        self.db = sqlite3.connect(self.path, timeout=20)
        self.db.execute("CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY, state TEXT, reserved TEXT, actual TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS status (id INTEGER PRIMARY KEY, blocked TEXT)")
        self.db.execute("INSERT OR IGNORE INTO status(id,blocked) VALUES(1,NULL)")
        self.db.commit()

    def totals(self):
        rows = self.db.execute("SELECT state,reserved,actual FROM calls").fetchall()
        return dict(calls=len(rows), pending=sum(state == "pending" for state, _, _ in rows),
                    spent=sum((amount(actual) for state, _, actual in rows if actual is not None), Decimal(0)),
                    committed=sum((amount(actual if actual is not None else reserved) for _, reserved, actual in rows), Decimal(0)))

    def reserve(self, maximum):
        maximum = amount(maximum)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            totals = self.totals()
            if self.db.execute("SELECT blocked FROM status WHERE id=1").fetchone()[0]:
                raise ResearchError("Accounting anomaly requires review before any more calls")
            if totals["pending"]:
                raise ResearchError("A previous call has uncertain billing. Reconcile it before sending another request.")
            if totals["committed"] + maximum > self.limit:
                raise ResearchError("Research budget exhausted; no request sent.")
            cursor = self.db.execute("INSERT INTO calls(state,reserved,actual) VALUES('pending',?,NULL)", (str(maximum),))
            self.db.commit()
            return cursor.lastrowid
        except BaseException:
            self.db.rollback()
            raise

    def settle(self, ident, cost):
        cost = amount(cost)
        old = self.db.execute("SELECT state,reserved FROM calls WHERE id=?", (ident,)).fetchone()
        if not old or old[0] != "pending":
            raise ResearchError("Unknown or already settled request")
        self.db.execute("UPDATE calls SET state='complete',actual=? WHERE id=?", (str(cost), ident))
        self.db.commit()
        if cost > amount(old[1]) or self.totals()["committed"] > self.limit:
            self.db.execute("UPDATE status SET blocked='charge_exceeded_bound' WHERE id=1")
            self.db.commit()
            raise ResearchError("Provider charge exceeded the reserved bound; stopped.")


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OpenRouter:
    def __init__(self, *, budget="1", model=None, directory=None, env_path=None, transport=None, ledger_path=None):
        self.config = read_env(env_path or ROOT / ".env")
        self.key = self.config.get("AGENTX_LLM_API_KEY") or self.config.get("OPENROUTER_API_KEY")
        if not self.key or not self.key.startswith("sk-or-"):
            raise ResearchError("Set an OpenRouter key in .env; do not paste it into chat")
        configured_url = self.config.get("AGENTX_LLM_BASE_URL") or BASE_URL
        if configured_url.rstrip("/") != BASE_URL:
            raise ResearchError("This client only sends credentials to https://openrouter.ai/api/v1")
        self.model = model or self.config.get("AGENTX_LLM_MODEL") or next(iter(RATE_CAPS))
        if self.model not in RATE_CAPS:
            raise ResearchError("Model has no reviewed rate cap in this client")
        authorized = amount(self.config.get("AGENTX_LLM_MAX_BUDGET_USD") or "1")
        self.limit = min(amount(budget), authorized)
        if self.limit <= 0:
            raise ResearchError("A positive authorized budget is required")
        self.directory = Path(directory or ROOT / "experiments/results/openrouter")
        self.directory.mkdir(parents=True, exist_ok=True)
        # One project-wide ledger shares the cap across model/output folders.
        self.ledger = Ledger(ledger_path or ROOT / ".cache/openrouter_research/spend.sqlite", self.limit)
        self.trace = self.directory / "calls.jsonl"
        self.transport = transport or self._http

    def scrub(self, value):
        if isinstance(value, str):
            return value.replace(self.key, "[REDACTED]")
        if isinstance(value, dict):
            return {key: self.scrub(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self.scrub(item) for item in value]
        return value

    def _http(self, route, payload=None):
        encoded = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(BASE_URL + route, data=encoded, headers={
            "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
            "User-Agent": "AgentXCommerce-Research/1", "X-OpenRouter-Title": "AgentXCommerce research",
        })
        try:
            opener = urllib.request.build_opener(NoRedirects())
            with opener.open(request, timeout=90) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            try:
                body = json.load(error)
                message = str(body.get('error', {}).get('message', ''))[:400].replace(self.key, '[REDACTED]')
                metadata = body.get('error', {}).get('metadata', {})
                detail = str(metadata.get('raw', ''))[:800].replace(self.key, '[REDACTED]')
            except (ValueError, TypeError, AttributeError):
                message, detail = '', ''
            raise ResearchError(f"OpenRouter HTTP {error.code}: {message} {detail}; no automatic retry") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ResearchError("OpenRouter connection failed or timed out; no automatic retry") from None

    def preflight(self):
        key = self.transport("/key")["data"]
        models = self.transport("/models")["data"]
        chosen = next((model for model in models if model["id"] == self.model), None)
        if chosen is None:
            raise ResearchError("Chosen model is not currently available")
        parameters = chosen.get("supported_parameters", [])
        if "structured_outputs" not in parameters and "response_format" not in parameters:
            raise ResearchError("Chosen model does not advertise structured outputs")
        info = dict(model=self.model, key_limit=key.get("limit"), key_limit_remaining=key.get("limit_remaining"),
                    research_cap_usd=str(self.limit), advertised_pricing=chosen.get("pricing"),
                    supported_parameters=parameters)
        (self.directory / "preflight.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        return info

    def chat(self, messages, schema, *, tag, max_tokens=800):
        if not 1 <= max_tokens <= 1200:
            raise ResearchError("Output token limit must be between1and1200")
        if self.model.startswith('google/'):
            # Gemini3 requires reasoning; its bounded output allowance includes
            # those tokens as well as the final JSON response.
            max_tokens = 1200
        reasoning = {"effort": "low"} if self.model.startswith('google/') else {"enabled": False}
        prompt_rate, completion_rate = RATE_CAPS[self.model]
        payload = dict(model=self.model, messages=messages, stream=False, temperature=0,
                       max_tokens=max_tokens, reasoning=reasoning,
                       provider={"require_parameters": True, "max_price": {
                           "prompt": float(prompt_rate), "completion": float(completion_rate)}},
                       response_format={"type": "json_schema", "json_schema": {
                           "name": "negotiation_action", "strict": True, "schema": schema}})
        # UTF8 bytes plus a large framing allowance conservatively bound input
        # tokens; provider max_price bounds the selected endpoint's token rates.
        input_bound = len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) + 4096
        maximum = (Decimal(input_bound) * prompt_rate + Decimal(max_tokens) * completion_rate) / Decimal(1_000_000)
        ident = self.ledger.reserve(maximum)
        entry = dict(ledger_id=ident, tag=tag, request=payload, reserved_usd=str(maximum))
        started = time.perf_counter()
        try:
            result = self.transport("/chat/completions", payload)
            entry["response"] = result
            usage = result.get("usage") or {}
            if "cost" not in usage:
                raise ResearchError("Provider omitted usage.cost; stopped with billing reservation retained")
            self.ledger.settle(ident, usage["cost"])
            choices = result.get("choices") or []
            if not choices or choices[0].get("finish_reason") != "stop":
                raise ResearchError("Model response incomplete; charged usage recorded, no retry")
            raw = choices[0].get("message", {}).get("content")
            if not isinstance(raw, str):
                raise ResearchError("No final model text; charged usage recorded")
            try:
                proposed = json.loads(raw)
            except (TypeError, ValueError):
                raise ResearchError("Invalid model JSON; charged usage recorded") from None
            entry.update(status="completed", proposed=proposed)
            return proposed, result, ident
        except BaseException as error:
            entry.update(status="failed", error_type=type(error).__name__)
            raise
        finally:
            entry["elapsed_seconds"] = time.perf_counter() - started
            with self.trace.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(self.scrub(entry), ensure_ascii=False) + "\n")

    def summary(self):
        return {key: str(value) if isinstance(value, Decimal) else value for key, value in self.ledger.totals().items()}
