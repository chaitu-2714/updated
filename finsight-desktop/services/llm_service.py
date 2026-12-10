import json
import logging
import os
import re
from pathlib import Path

import httpx

from config import (
    ANTHROPIC_API_KEY,
    ANTHROPIC_MODEL,
    BASE_DIR,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    LLM_MAX_TOKENS,
    LLM_PROVIDER_ORDER,
    LLM_TIMEOUT_SECONDS,
    OLLAMA_API_URL,
    OLLAMA_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)

logger = logging.getLogger(__name__)

JSON_RESPONSE_SCHEMA = """
{
    "emotion": "A single word describing your current sentiment (e.g., Cautious, Optimistic, Anxious, Greedy)",
    "reasoning": "A brief, one-sentence explanation for your decision.",
    "decision": "Your action: one of 'BUY', 'SELL', or 'HOLD'.",
    "symbol": "The stock symbol for your action. Provide null if HOLD.",
    "quantity": "The number of shares to trade. Provide 0 if HOLD."
}
"""

NEWS_EXPLAIN_SCHEMA = """
{
    "summary": "2-3 sentence plain language explanation of what this news means for the stock.",
    "sentiment": "One of: Bullish, Bearish, Neutral",
    "impact": "One of: High, Medium, Low",
    "key_points": ["short bullet 1", "short bullet 2", "short bullet 3"]
}
"""

MARKET_BRIEF_SCHEMA = """
{
    "headline": "Short headline summarizing the most important current market development",
    "summary": "3-4 sentence synthesis of the latest relevant market and stock news from the web.",
    "sentiment": "One of: Bullish, Bearish, Neutral",
    "impact": "One of: High, Medium, Low",
    "key_points": ["short bullet 1", "short bullet 2", "short bullet 3", "short bullet 4"]
}
"""

# provider -> (display label, default model, env var name, config default)
PROVIDERS = {
    "gemini": ("Google Gemini", GEMINI_MODEL, "GEMINI_API_KEY", GEMINI_API_KEY),
    "openai": ("OpenAI (ChatGPT)", OPENAI_MODEL, "OPENAI_API_KEY", OPENAI_API_KEY),
    "claude": ("Anthropic Claude", ANTHROPIC_MODEL, "ANTHROPIC_API_KEY", ANTHROPIC_API_KEY),
    "ollama": ("Ollama (offline local)", OLLAMA_MODEL, "", ""),
}


class LLMService:
    """Multi provider LLM client with automatic fallback and Gemini web search.

    Order: every online provider listed in LLM_PROVIDER_ORDER (gemini, openai,
    claude) is tried in turn, then the local Ollama endpoint, then a built in
    rule based fallback so the UI always gets a usable answer.
    """

    @staticmethod
    def _get_key(provider: str) -> str:
        meta = PROVIDERS.get(provider)
        if not meta or not meta[2]:
            return ""
        return os.getenv(meta[2], meta[3] or "").strip()

    @staticmethod
    def save_api_keys(gemini_key: str = "", openai_key: str = "", anthropic_key: str = "") -> Path:
        """Persist API keys to .env and update the running process environment."""
        env_path = BASE_DIR / ".env"
        updates = {
            "GEMINI_API_KEY": gemini_key.strip(),
            "OPENAI_API_KEY": openai_key.strip(),
            "ANTHROPIC_API_KEY": anthropic_key.strip(),
        }
        for k, v in updates.items():
            os.environ[k] = v

        existing_lines = []
        if env_path.exists():
            existing_lines = env_path.read_text(encoding="utf-8").splitlines()
        elif (BASE_DIR / ".env.example").exists():
            existing_lines = (BASE_DIR / ".env.example").read_text(encoding="utf-8").splitlines()

        seen = set()
        new_lines = []
        for line in existing_lines:
            stripped = line.strip()
            matched_key = None
            for k in updates:
                if stripped.startswith(f"{k}="):
                    matched_key = k
                    break
            if matched_key:
                new_lines.append(f"{matched_key}={updates[matched_key]}")
                seen.add(matched_key)
            else:
                new_lines.append(line)

        for k, v in updates.items():
            if k not in seen:
                new_lines.append(f"{k}={v}")

        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        return env_path

    # ------------------------------------------------------------------ status
    @classmethod
    def provider_status(cls) -> list:
        """Return configured state of every provider (used by the admin view)."""
        status = []
        for name, (label, model, _env_var, _default) in PROVIDERS.items():
            configured = bool(cls._get_key(name)) if name != "ollama" else True
            status.append(
                {
                    "provider": name,
                    "label": label,
                    "model": model,
                    "configured": configured,
                    "online": name != "ollama",
                }
            )
        return status

    @staticmethod
    def resolve_model(model_name: str) -> tuple:
        """Map a stored agent model string to (provider, model).

        Accepts 'gemini-2.5-pro', 'openai/gpt-4o-mini', 'claude/claude-sonnet-4-5',
        'ollama/llama3'. Unknown strings fall back to the first configured
        provider.
        """
        name = (model_name or "").strip()
        low = name.lower()
        if low.startswith("openai/"):
            return "openai", name.split("/", 1)[1] or OPENAI_MODEL
        if low.startswith("claude/") or low.startswith("anthropic/"):
            return "claude", name.split("/", 1)[1] or ANTHROPIC_MODEL
        if low.startswith("ollama/"):
            return "ollama", name.split("/", 1)[1] or OLLAMA_MODEL
        if low.startswith("gemini"):
            return "gemini", name
        for provider in LLM_PROVIDER_ORDER:
            if provider in PROVIDERS:
                return provider, PROVIDERS[provider][1]
        return "gemini", GEMINI_MODEL

    # -------------------------------------------------------------- http calls
    @classmethod
    def _call_gemini(cls, prompt: str, model: str, use_search: bool = False) -> dict:
        api_key = cls._get_key("gemini")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")

        candidates_to_try = [model]
        if model != "gemini-2.5-flash":
            candidates_to_try.append("gemini-2.5-flash")

        last_exc = None
        data = None
        for mdl in candidates_to_try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{mdl}:generateContent?key={api_key}"
            )
            payload = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.4, "maxOutputTokens": LLM_MAX_TOKENS},
            }
            if use_search:
                payload["tools"] = [{"google_search": {}}]

            try:
                with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                break
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in (404, 429) and mdl != candidates_to_try[-1]:
                    logger.warning("Gemini model %s returned %s, retrying with %s", mdl, exc.response.status_code, candidates_to_try[-1])
                    continue
                raise
        if data is None and last_exc is not None:
            raise last_exc

        candidate = (data.get("candidates") or [{}])[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()

        sources = []
        seen_urls = set()
        grounding = candidate.get("groundingMetadata") or {}
        for chunk in grounding.get("groundingChunks") or []:
            web = chunk.get("web") if isinstance(chunk, dict) else None
            if isinstance(web, dict) and web.get("uri"):
                uri = str(web["uri"]).strip()
                if uri not in seen_urls:
                    seen_urls.add(uri)
                    sources.append({
                        "title": str(web.get("title") or uri).strip(),
                        "url": uri,
                    })

        queries = [str(q) for q in (grounding.get("webSearchQueries") or []) if q]
        return {"text": text, "sources": sources, "search_queries": queries}

    @classmethod
    def test_gemini_key(cls, api_key: str) -> dict:
        """Verify a Gemini API key with a quick Google-Search-grounded request."""
        key = (api_key or "").strip()
        if not key:
            return {"status": "fail", "message": "Enter a Gemini API key first."}
        old_key = os.environ.get("GEMINI_API_KEY")
        os.environ["GEMINI_API_KEY"] = key
        try:
            res = cls._call_gemini("Reply with OK and today's top market headline.", "gemini-2.5-flash", use_search=True)
            if res.get("text"):
                return {"status": "success", "message": "Gemini API key & Google Search verified!"}
            return {"status": "fail", "message": "Gemini returned an empty response."}
        except Exception as exc:  # noqa: BLE001
            return {"status": "fail", "message": f"Gemini test failed: {exc}"}
        finally:
            if old_key is None:
                os.environ.pop("GEMINI_API_KEY", None)
            else:
                os.environ["GEMINI_API_KEY"] = old_key

    @classmethod
    def _call_openai(cls, prompt: str, model: str) -> str:
        api_key = cls._get_key("openai")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
            "max_tokens": LLM_MAX_TOKENS,
        }
        headers = {"Authorization": f"Bearer {api_key}"}
        with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions", json=payload, headers=headers
            )
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]

    @classmethod
    def _call_claude(cls, prompt: str, model: str) -> str:
        api_key = cls._get_key("claude")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        payload = {
            "model": model,
            "max_tokens": LLM_MAX_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
            resp = client.post("https://api.anthropic.com/v1/messages", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["content"][0]["text"]

    @staticmethod
    def _call_ollama(prompt: str, model: str, json_mode: bool = False) -> str:
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.4},
        }
        if json_mode:
            payload["format"] = "json"
        with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(OLLAMA_API_URL, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data.get("response", "")
        if not text:
            raise RuntimeError("Ollama returned an empty response")
        return text

    # ------------------------------------------------------------- public API
    @classmethod
    def generate_text(
        cls,
        prompt: str,
        provider: str | None = None,
        model: str | None = None,
        json_mode: bool = False,
        use_search: bool = False,
    ) -> dict:
        """Try providers in order and return the first successful answer.

        When use_search=True, Gemini attaches Google Search grounding and returns
        cited web sources in 'sources'.
        Returns {"text", "provider", "model", "sources", "search_queries", "error"}.
        """
        order = []
        if provider:
            order.append((provider, model or PROVIDERS.get(provider, ("", ""))[1]))
        for name in LLM_PROVIDER_ORDER:
            if name in PROVIDERS and name not in [o[0] for o in order]:
                order.append((name, PROVIDERS[name][1]))

        errors = []
        for name, mdl in order:
            try:
                sources = []
                search_queries = []
                if name == "gemini":
                    g_res = cls._call_gemini(prompt, mdl, use_search=use_search)
                    text = g_res["text"]
                    sources = g_res["sources"]
                    search_queries = g_res["search_queries"]
                elif name == "openai":
                    text = cls._call_openai(prompt, mdl)
                elif name == "claude":
                    text = cls._call_claude(prompt, mdl)
                elif name == "ollama":
                    text = cls._call_ollama(prompt, mdl, json_mode=json_mode)
                else:
                    continue
                if text and text.strip():
                    logger.info(
                        "LLM answered via provider=%s model=%s search=%s sources=%d",
                        name, mdl, use_search, len(sources),
                    )
                    return {
                        "text": text,
                        "provider": name,
                        "model": mdl,
                        "sources": sources,
                        "search_queries": search_queries,
                        "error": None,
                    }
                errors.append(f"{name}: empty response")
            except Exception as exc:  # noqa: BLE001 - provider errors must not crash the UI
                logger.warning("LLM provider %s failed: %s", name, exc)
                errors.append(f"{name}: {exc}")

        return {
            "text": None,
            "provider": None,
            "model": None,
            "sources": [],
            "search_queries": [],
            "error": "; ".join(errors) or "no provider",
        }

    @staticmethod
    def _extract_json(text: str) -> dict | None:
        if not text:
            return None
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```[a-zA-Z]*", "", cleaned)
            cleaned = cleaned.rstrip("`").strip()
        try:
            return json.loads(cleaned)
        except Exception:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except Exception:
                    return None
        return None

    @classmethod
    def generate_agent_decision(
        cls, prompt: str, model_name: str = "gemini-2.5-pro", use_search: bool = False
    ) -> dict | None:
        """Structured BUY/SELL/HOLD decision for one trading agent."""
        full_prompt = (
            f"{prompt}\n\nRespond ONLY with a valid JSON object matching this schema:\n{JSON_RESPONSE_SCHEMA}"
        )
        provider, model = cls.resolve_model(model_name)
        logger.info("Generating agent decision via %s/%s (search=%s)", provider, model, use_search)

        res = cls.generate_text(
            full_prompt, provider=provider, model=model, json_mode=True, use_search=use_search
        )
        if res["text"]:
            parsed = cls._extract_json(res["text"])
            if parsed and parsed.get("decision"):
                parsed["decision"] = str(parsed["decision"]).strip().upper()
                parsed["provider"] = res["provider"]
                parsed["model"] = res["model"]
                parsed["sources"] = res.get("sources") or []
                return parsed
            logger.warning("LLM returned unparsable decision payload, using fallback")

        return cls._fallback_decision(prompt)

    @classmethod
    def explain_news(
        cls, headline: str, content: str, symbol: str | None = None, use_search: bool = True
    ) -> dict:
        """Explain a news item / set of headlines using online LLM + internet search."""
        target = f"the stock {symbol}" if symbol else "the market"
        search_note = (
            "Search the internet for the latest news and verify recent catalysts before answering. "
            if use_search
            else ""
        )
        prompt = (
            f"You are a financial news analyst for retail investors in India and the US.\n"
            f"{search_note}"
            f"Explain the latest news and what it means for {target}.\n\n"
            f"Headline: {headline}\nDetails: {content}\n\n"
            f"Respond ONLY with a valid JSON object matching this schema:\n{NEWS_EXPLAIN_SCHEMA}"
        )
        res = cls.generate_text(prompt, json_mode=True, use_search=use_search)
        if res["text"]:
            parsed = cls._extract_json(res["text"])
            if parsed and parsed.get("summary"):
                points = parsed.get("key_points") or []
                if not isinstance(points, list):
                    points = [str(points)]
                return {
                    "summary": str(parsed.get("summary", "")).strip(),
                    "sentiment": str(parsed.get("sentiment", "Neutral")).strip().title(),
                    "impact": str(parsed.get("impact", "Medium")).strip().title(),
                    "key_points": [str(p) for p in points][:5],
                    "provider": res["provider"],
                    "model": res["model"],
                    "sources": res.get("sources") or [],
                    "search_queries": res.get("search_queries") or [],
                }

        return cls._fallback_explanation(headline, content, res.get("error"))

    @classmethod
    def search_market_news(cls, query: str, headlines_context: str = "") -> dict:
        """Use Gemini Google Search (or online LLM + web headlines) to synthesize live market news."""
        prompt = (
            f"You are a real-time financial market intelligence assistant.\n"
            f"Use internet search to find the latest breaking market and stock news for: {query}\n"
            + (f"\nRecent web headlines fetched:\n{headlines_context}\n" if headlines_context else "")
            + f"\nSummarize the most important current news, key market drivers, and sentiment.\n"
            f"Respond ONLY with a valid JSON object matching this schema:\n{MARKET_BRIEF_SCHEMA}"
        )
        res = cls.generate_text(prompt, provider="gemini", json_mode=True, use_search=True)
        if res["text"]:
            parsed = cls._extract_json(res["text"])
            if parsed and parsed.get("summary"):
                points = parsed.get("key_points") or []
                if not isinstance(points, list):
                    points = [str(points)]
                return {
                    "status": "success",
                    "headline": str(parsed.get("headline") or f"Live Market Brief: {query}").strip(),
                    "summary": str(parsed.get("summary", "")).strip(),
                    "sentiment": str(parsed.get("sentiment", "Neutral")).strip().title(),
                    "impact": str(parsed.get("impact", "Medium")).strip().title(),
                    "key_points": [str(p) for p in points][:6],
                    "provider": res["provider"],
                    "model": res["model"],
                    "sources": res.get("sources") or [],
                    "search_queries": res.get("search_queries") or [],
                    "error": None,
                }
            # If the LLM returned plain text instead of JSON, still use it cleanly
            if res["text"].strip():
                return {
                    "status": "success",
                    "headline": f"Live Market Brief: {query}",
                    "summary": res["text"].strip(),
                    "sentiment": "Neutral",
                    "impact": "Medium",
                    "key_points": [],
                    "provider": res["provider"],
                    "model": res["model"],
                    "sources": res.get("sources") or [],
                    "search_queries": res.get("search_queries") or [],
                    "error": None,
                }

        return {
            "status": "fallback",
            "headline": f"Market Headlines: {query}",
            "summary": headlines_context or "Online LLM not configured (set GEMINI_API_KEY in .env for Google Search AI summaries).",
            "sentiment": "Neutral",
            "impact": "Medium",
            "key_points": [],
            "provider": "fallback",
            "model": "none",
            "sources": [],
            "search_queries": [],
            "error": res.get("error"),
        }

    # --------------------------------------------------------------- fallbacks
    @staticmethod
    def _fallback_decision(prompt: str) -> dict:
        """Rule based decision used when no LLM is reachable."""
        return {
            "emotion": "Analytical",
            "reasoning": "Standard heuristic portfolio review based on current market trends.",
            "decision": "HOLD",
            "symbol": None,
            "quantity": 0,
            "provider": "fallback",
            "model": "rule-based",
        }

    @staticmethod
    def _fallback_explanation(headline: str, content: str, error: str | None = None) -> dict:
        """Deterministic explanation when no LLM is reachable."""
        text = (content or headline or "").strip()
        if len(text) > 320:
            text = text[:320].rstrip() + "..."
        return {
            "summary": (
                f"{headline.strip()}. " if headline else ""
            )
            + (text or "No further details available.")
            + " (Offline summary: connect an LLM API key or start Ollama for a full AI explanation.)",
            "sentiment": "Neutral",
            "impact": "Medium",
            "key_points": [],
            "provider": "fallback",
            "model": "rule-based",
            "sources": [],
            "search_queries": [],
            "error": error,
        }
