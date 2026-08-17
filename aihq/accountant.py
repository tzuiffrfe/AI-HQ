"""Model-call accounting. Never report savings as invoices."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from aihq.capabilities import model_prices
from aihq.types import CostBasis


LOCAL_PROVIDERS = frozenset(
    {
        "offline",
        "local-ollama",
        "local-unsloth",
        "local-llamacpp",
        "local-openai",
        "cache",
        "deterministic",
        "transform",
    }
)
SUBSCRIPTION_PROVIDERS = frozenset({"codex"})


@dataclass
class UsageNorm:
    tokens_in: int = 0
    tokens_out: int = 0
    cached_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass
class CallLedger:
    model_calls: int = 0
    paid_calls: int = 0
    free_calls: int = 0
    local_calls: int = 0
    cache_hits: int = 0
    tokens_in: int = 0
    cached_tokens: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    estimated_cost_eur: float | None = None
    measured_cost_eur: float | None = None
    cost_basis: CostBasis = CostBasis.UNKNOWN
    latency_ms: float = 0.0
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_calls": self.model_calls,
            "paid_calls": self.paid_calls,
            "free_calls": self.free_calls,
            "local_calls": self.local_calls,
            "cache_hits": self.cache_hits,
            "tokens_in": self.tokens_in,
            "cached_tokens": self.cached_tokens,
            "tokens_out": self.tokens_out,
            "reasoning_tokens": self.reasoning_tokens,
            "estimated_cost_eur": self.estimated_cost_eur,
            "measured_cost_eur": self.measured_cost_eur,
            "cost_basis": self.cost_basis.value,
            "latency_ms": round(self.latency_ms, 2),
            "notes": self.notes,
        }


def normalize_usage(usage: dict[str, Any] | None) -> UsageNorm:
    usage = usage or {}
    details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
    completion_details = usage.get("completion_tokens_details") or usage.get("output_tokens_details") or {}
    tokens_in = _int(usage.get("prompt_tokens") or usage.get("input_tokens") or usage.get("input") or 0)
    tokens_out = _int(usage.get("completion_tokens") or usage.get("output_tokens") or usage.get("output") or 0)
    cached = _int(details.get("cached_tokens") or usage.get("cached_tokens") or 0)
    reasoning = _int(completion_details.get("reasoning_tokens") or usage.get("reasoning_tokens") or 0)
    return UsageNorm(tokens_in=tokens_in, tokens_out=tokens_out, cached_tokens=cached, reasoning_tokens=reasoning)


def _int(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _float_or_none(value: Any) -> float | None:
    if value in (None, "", "UNKNOWN"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def billing_class(provider: str) -> str:
    if provider in LOCAL_PROVIDERS:
        return "local"
    if provider in SUBSCRIPTION_PROVIDERS:
        return "subscription"
    return "billed"


def account_call(
    *,
    inference_path: str,
    provider: str,
    model: str,
    usage: dict[str, Any] | None,
    latency_ms: float,
    cache_hit: str | None,
    fallback_out_tokens: int = 0,
) -> CallLedger:
    ledger = CallLedger(latency_ms=latency_ms)
    usage_n = normalize_usage(usage)
    if inference_path == "cache":
        ledger.cache_hits = 1
        ledger.cost_basis = CostBasis.MEASURED
        ledger.estimated_cost_eur = 0.0
        ledger.measured_cost_eur = 0.0
        ledger.tokens_out = usage_n.tokens_out or fallback_out_tokens
        ledger.notes.append("Cache hit: zero inference.")
        return ledger
    if inference_path in {"deterministic", "transform"}:
        ledger.local_calls = 1 if inference_path == "deterministic" else 0
        ledger.cost_basis = CostBasis.MEASURED
        ledger.estimated_cost_eur = 0.0
        ledger.measured_cost_eur = 0.0
        ledger.tokens_out = fallback_out_tokens
        ledger.notes.append(f"{inference_path}: zero inference.")
        return ledger

    ledger.model_calls = 1
    ledger.tokens_in = usage_n.tokens_in
    ledger.tokens_out = usage_n.tokens_out or fallback_out_tokens
    ledger.cached_tokens = usage_n.cached_tokens
    ledger.reasoning_tokens = usage_n.reasoning_tokens
    klass = billing_class(provider)
    if klass == "local":
        ledger.local_calls = 1
        ledger.cost_basis = CostBasis.MEASURED
        ledger.estimated_cost_eur = 0.0
        ledger.measured_cost_eur = 0.0
        ledger.notes.append("Local engine: software/provider EUR is MEASURED 0. Hardware energy is optional and separate.")
        return ledger
    if klass == "subscription":
        ledger.free_calls = 1
        ledger.cost_basis = CostBasis.UNKNOWN
        ledger.notes.append("Subscription/quota engine: no EUR invoice in this adapter.")
        return ledger

    ledger.paid_calls = 1
    prices = model_prices(provider, model)
    billed = usage.get("cost") if isinstance(usage, dict) else None
    measured = _float_or_none(billed)
    billable_in = max(0, ledger.tokens_in - ledger.cached_tokens)
    cached_in = ledger.cached_tokens
    if measured is not None:
        ledger.measured_cost_eur = measured
        ledger.cost_basis = CostBasis.MEASURED
        ledger.estimated_cost_eur = measured
        ledger.notes.append("Provider returned a usage cost field.")
        return ledger
    in_price = prices.get("input")
    out_price = prices.get("output")
    cached_price = prices.get("cached_input")
    if in_price is None or out_price is None:
        ledger.cost_basis = CostBasis.UNKNOWN
        ledger.notes.append("Tokens may be known; catalog prices are UNKNOWN.")
        return ledger
    if ledger.tokens_in == 0 and ledger.tokens_out == 0:
        ledger.cost_basis = CostBasis.UNKNOWN
        ledger.notes.append("No usage tokens from provider.")
        return ledger
    cached_rate = cached_price if cached_price is not None else in_price
    estimated = (billable_in * in_price + cached_in * cached_rate + ledger.tokens_out * out_price) / 1_000_000
    ledger.estimated_cost_eur = round(estimated, 8)
    ledger.cost_basis = CostBasis.ESTIMATED
    ledger.notes.append("EUR from catalog $/1M rates and returned token counts. Not an invoice.")
    return ledger


def reportable_cost_eur(ledger: CallLedger) -> float:
    if ledger.cost_basis == CostBasis.MEASURED and ledger.measured_cost_eur is not None:
        return ledger.measured_cost_eur
    if ledger.cost_basis == CostBasis.ESTIMATED and ledger.estimated_cost_eur is not None:
        return ledger.estimated_cost_eur
    return 0.0
