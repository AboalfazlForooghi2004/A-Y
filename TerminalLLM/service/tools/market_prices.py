"""Real-time market prices tool (Dollar, Gold, Coins, Euro, Tether, Bitcoin, PAXG) via Nobitex & TGJU."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import httpx

from .base import BaseTool

NOBITEX_STATS_URL = "https://apiv2.nobitex.ir/market/stats"
TGJU_AJAX_URL = "https://call.tgju.org/ajax.json"

_ASSET_ALIASES: dict[str, str] = {
    "": "all",
    "all": "all",
    "همه": "all",
    "خلاصه": "all",
    "dollar": "dollar_free",
    "usd": "dollar_free",
    "دلار": "dollar_free",
    "usdt": "usdt",
    "تتر": "usdt",
    "eur": "eur",
    "euro": "eur",
    "یورو": "eur",
    "gold": "gold",
    "طلا": "gold",
    "gold_18k": "gold_18k",
    "طلای ۱۸ عیار": "gold_18k",
    "طلای 18 عیار": "gold_18k",
    "سکه": "gold_emami",
    "سکه امامی": "gold_emami",
    "emami": "gold_emami",
    "gold_emami": "gold_emami",
    "بهار آزادی": "gold_bahar",
    "نیم سکه": "gold_nim",
    "ربع سکه": "gold_rob",
    "انس": "gold_ounce_usd",
    "اونس": "gold_ounce_usd",
    "ounce": "gold_ounce_usd",
    "paxg": "paxg",
    "btc": "btc",
    "bitcoin": "btc",
    "بیت کوین": "btc",
    "بیت‌کوین": "btc",
    "eth": "eth",
    "ethereum": "eth",
    "اتریوم": "eth",
    "crypto": "crypto",
    "ارز دیجیتال": "crypto",
}


def _parse_float(val: Any) -> float:
    if val is None:
        return 0.0
    s = str(val).replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def _rial_entry(rial: float, change: float, label_fa: str) -> dict[str, Any]:
    return {
        "label_fa": label_fa,
        "rial": int(round(rial)),
        "toman": int(round(rial / 10.0)),
        "change_pct": round(change, 2),
    }


def fetch_market_prices(
    asset: str = "all",
    client: httpx.Client | None = None,
    timeout_s: float = 6.0,
) -> dict[str, Any]:
    norm_key = " ".join((asset or "all").strip().lower().replace("ي", "ی").replace("ك", "ک").split())
    target = _ASSET_ALIASES.get(norm_key, norm_key or "all")

    need_nobitex = target in ("all", "usdt", "btc", "eth", "paxg", "crypto", "gold")
    need_tgju = target in (
        "all", "dollar_free", "eur", "gold", "gold_18k",
        "gold_emami", "gold_bahar", "gold_nim", "gold_rob", "gold_ounce_usd",
    )
    if not need_nobitex and not need_tgju:
        need_nobitex = True
        need_tgju = True

    rates: dict[str, Any] = {}
    errors: list[str] = []

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout_s)
    try:
        if need_nobitex:
            try:
                r1 = http.get(NOBITEX_STATS_URL, headers={"User-Agent": "VoiceAssistant/2.0"})
                r1.raise_for_status()
                stats = r1.json().get("stats", {})
                if "usdt-rls" in stats:
                    rates["usdt"] = _rial_entry(
                        _parse_float(stats["usdt-rls"].get("latest")),
                        _parse_float(stats["usdt-rls"].get("dayChange")),
                        "تتر (USDT)",
                    )
                if "btc-rls" in stats:
                    rates["btc_rial"] = _rial_entry(
                        _parse_float(stats["btc-rls"].get("latest")),
                        _parse_float(stats["btc-rls"].get("dayChange")),
                        "بیت‌کوین (تومان/ریال)",
                    )
                if "btc-usdt" in stats:
                    rates["btc_usd"] = {
                        "label_fa": "بیت‌کوین (دلار)",
                        "usd": round(_parse_float(stats["btc-usdt"].get("latest")), 2),
                        "change_pct": round(_parse_float(stats["btc-usdt"].get("dayChange")), 2),
                    }
                if "eth-rls" in stats:
                    rates["eth_rial"] = _rial_entry(
                        _parse_float(stats["eth-rls"].get("latest")),
                        _parse_float(stats["eth-rls"].get("dayChange")),
                        "اتریوم (تومان/ریال)",
                    )
                if "eth-usdt" in stats:
                    rates["eth_usd"] = {
                        "label_fa": "اتریوم (دلار)",
                        "usd": round(_parse_float(stats["eth-usdt"].get("latest")), 2),
                        "change_pct": round(_parse_float(stats["eth-usdt"].get("dayChange")), 2),
                    }
                if "paxg-rls" in stats:
                    rates["paxg"] = _rial_entry(
                        _parse_float(stats["paxg-rls"].get("latest")),
                        _parse_float(stats["paxg-rls"].get("dayChange")),
                        "طلای دیجیتال (PAXG)",
                    )
            except Exception as exc:
                errors.append(f"nobitex:{type(exc).__name__}")

        if need_tgju:
            try:
                r2 = http.get(TGJU_AJAX_URL, headers={"User-Agent": "Mozilla/5.0"})
                r2.raise_for_status()
                cur = r2.json().get("current", {})
                tgju_map = [
                    ("price_dollar_rl", "dollar_free", "دلار آزاد"),
                    ("price_eur", "eur", "یورو"),
                    ("tgju_gold_irg18", "gold_18k", "هر گرم طلای ۱۸ عیار"),
                    ("sekee", "gold_emami", "سکه امامی"),
                    ("sekeb", "gold_bahar", "سکه بهار آزادی"),
                    ("nim", "gold_nim", "نیم سکه"),
                    ("rob", "gold_rob", "ربع سکه"),
                ]
                for src_k, dst_k, label in tgju_map:
                    if src_k in cur:
                        rates[dst_k] = _rial_entry(
                            _parse_float(cur[src_k].get("p")),
                            _parse_float(cur[src_k].get("dp")),
                            label,
                        )
                if "ons" in cur:
                    rates["gold_ounce_usd"] = {
                        "label_fa": "انس جهانی طلا",
                        "usd": round(_parse_float(cur["ons"].get("p")), 2),
                        "change_pct": round(_parse_float(cur["ons"].get("dp")), 2),
                    }
            except Exception as exc:
                errors.append(f"tgju:{type(exc).__name__}")
    finally:
        if owns_client:
            http.close()

    if not rates:
        return {"error": f"Failed to fetch live prices ({', '.join(errors) or 'unavailable'})"}

    # Filter if a specific category/asset was requested
    if target == "gold":
        filtered = {k: v for k, v in rates.items() if k.startswith("gold_") or k == "paxg"}
    elif target == "crypto":
        filtered = {k: v for k, v in rates.items() if k.startswith(("btc", "eth", "usdt", "paxg"))}
    elif target == "btc":
        filtered = {k: v for k, v in rates.items() if k.startswith("btc")}
    elif target == "eth":
        filtered = {k: v for k, v in rates.items() if k.startswith("eth")}
    elif target != "all" and target in rates:
        filtered = {target: rates[target]}
    else:
        filtered = rates

    return {
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "prices": filtered or rates,
        "partial_errors": errors,
    }


class MarketPricesTool(BaseTool):
    name = "get_market_prices"
    description = (
        "دریافت قیمت لحظه‌ای دلار، یورو، تتر، طلای ۱۸ عیار، سکه (امامی، بهار آزادی، نیم، ربع)، "
        "انس جهانی طلا، بیت‌کوین، اتریوم و PAXG از APIهای زنده نوبیتکس و TGJU."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "asset": {
                "type": "string",
                "description": "دارایی موردنظر: all, dollar, usdt, eur, gold, gold_18k, gold_emami, ounce, btc, eth, paxg, crypto",
            }
        },
        "required": [],
    }

    def run(self, asset: str = "all", **_: Any) -> dict[str, Any]:
        return fetch_market_prices(asset=asset)
