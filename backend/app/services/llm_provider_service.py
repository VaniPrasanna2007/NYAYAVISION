"""Configurable cloud generative AI provider adapter for NYAYA SAHAYAK.

Supports OpenAI-compatible Chat Completions endpoints and Google Gemini REST APIs
via async httpx with token streaming, timeouts, rate-limit handling, and safe
local fallback when unconfigured or unreachable.
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator, Dict, List, Optional
import httpx

from app.core.config import settings

logger = logging.getLogger("nyaya_vision.llm")

_UNCONFIGURED_WARNING_LOGGED = False


class LLMProviderError(RuntimeError):
    """Raised when a configured cloud LLM request fails or times out."""

    def __init__(self, message: str, status_code: Optional[int] = None, retryable: bool = True):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


def resolve_llm_config() -> Dict[str, Any]:
    """Resolve effective LLM provider, credentials flag, model, base URL, and streaming config."""
    provider = (settings.LLM_PROVIDER or "none").strip().lower()
    api_key = (settings.LLM_API_KEY or "").strip()

    if not api_key:
        if provider == "gemini" and settings.GEMINI_API_KEY.strip():
            api_key = settings.GEMINI_API_KEY.strip()
        elif provider == "openai" and settings.OPENAI_API_KEY.strip():
            api_key = settings.OPENAI_API_KEY.strip()
        elif provider in ("none", "", "auto"):
            if settings.OPENAI_API_KEY.strip():
                provider = "openai"
                api_key = settings.OPENAI_API_KEY.strip()
            elif settings.GEMINI_API_KEY.strip():
                provider = "gemini"
                api_key = settings.GEMINI_API_KEY.strip()

    if provider in ("none", "", "off", "disabled") or not api_key:
        return {
            "configured": False,
            "provider": "none" if provider in ("", "auto") else provider,
            "api_key": "",
            "model": "",
            "base_url": "",
            "timeout_seconds": float(settings.LLM_TIMEOUT_SECONDS or 25.0),
            "streaming_enabled": False,
        }

    default_model = "gemini-2.5-flash" if provider == "gemini" else "gpt-4o-mini"
    default_base = (
        "https://generativelanguage.googleapis.com/v1beta"
        if provider == "gemini"
        else "https://api.openai.com/v1"
    )
    return {
        "configured": True,
        "provider": provider,
        "api_key": api_key,
        "model": (settings.LLM_MODEL or default_model).strip(),
        "base_url": (settings.LLM_BASE_URL or default_base).strip().rstrip("/"),
        "timeout_seconds": max(2.0, float(settings.LLM_TIMEOUT_SECONDS or 25.0)),
        "streaming_enabled": bool(settings.LLM_STREAMING_ENABLED),
    }


def log_llm_startup_status() -> None:
    """Emit a one-time startup/runtime log without ever printing credentials."""
    global _UNCONFIGURED_WARNING_LOGGED
    cfg = resolve_llm_config()
    if cfg["configured"]:
        logger.info(
            "Cloud LLM provider active: provider=%s model=%s streaming=%s",
            cfg["provider"],
            cfg["model"],
            cfg["streaming_enabled"],
        )
    elif not _UNCONFIGURED_WARNING_LOGGED:
        _UNCONFIGURED_WARNING_LOGGED = True
        logger.warning(
            "Cloud LLM provider is not configured (set LLM_PROVIDER and LLM_API_KEY in backend/.env). "
            "NYAYA SAHAYAK is running in local grounded fallback mode."
        )


def get_llm_health_status() -> Dict[str, Any]:
    """Return safe runtime status (never exposing secret keys)."""
    cfg = resolve_llm_config()
    return {
        "configured": bool(cfg["configured"]),
        "provider": cfg["provider"] if cfg["configured"] else "none",
        "model": cfg["model"] if cfg["configured"] else None,
        "streaming_enabled": bool(cfg["streaming_enabled"]),
        "mode": "cloud_llm" if cfg["configured"] else "local_fallback",
    }


def _extract_openai_text(data: Dict[str, Any]) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "").strip()


def _extract_gemini_text(data: Dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    return "".join(str(p.get("text") or "") for p in parts).strip()


def _build_gemini_payload(system_prompt: str, messages: List[Dict[str, str]]) -> Dict[str, Any]:
    contents = []
    for m in messages:
        role = "model" if m.get("role") == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": str(m.get("content") or "")}]})
    return {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.25, "maxOutputTokens": 900},
    }


async def generate_chat_completion(
    system_prompt: str,
    messages: List[Dict[str, str]],
) -> str:
    """Invoke the configured cloud LLM provider for a single response."""
    cfg = resolve_llm_config()
    if not cfg["configured"]:
        log_llm_startup_status()
        raise LLMProviderError("Cloud LLM provider is not configured.", retryable=False)

    timeout = httpx.Timeout(cfg["timeout_seconds"])
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if cfg["provider"] == "gemini":
                url = f"{cfg['base_url']}/models/{cfg['model']}:generateContent"
                res = await client.post(
                    url,
                    params={"key": cfg["api_key"]},
                    json=_build_gemini_payload(system_prompt, messages),
                )
            elif cfg["provider"] == "openai":
                url = f"{cfg['base_url']}/chat/completions"
                res = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {cfg['api_key']}"},
                    json={
                        "model": cfg["model"],
                        "temperature": 0.25,
                        "max_tokens": 900,
                        "messages": [{"role": "system", "content": system_prompt}, *messages],
                    },
                )
            else:
                raise LLMProviderError(f"Unsupported LLM provider '{cfg['provider']}'.", retryable=False)
    except httpx.TimeoutException as exc:
        raise LLMProviderError("Cloud LLM request timed out.", status_code=504, retryable=True) from exc
    except httpx.HTTPError as exc:
        raise LLMProviderError(f"Cloud LLM network failure: {type(exc).__name__}", retryable=True) from exc

    if res.status_code == 429:
        raise LLMProviderError("Cloud LLM rate limit exceeded.", status_code=429, retryable=True)
    if res.status_code >= 400:
        raise LLMProviderError(
            f"Cloud LLM returned HTTP {res.status_code}.",
            status_code=res.status_code,
            retryable=res.status_code >= 500,
        )

    data = res.json()
    text = _extract_gemini_text(data) if cfg["provider"] == "gemini" else _extract_openai_text(data)
    if not text:
        raise LLMProviderError("Cloud LLM returned an empty response.", retryable=True)
    return text


async def stream_chat_completion(
    system_prompt: str,
    messages: List[Dict[str, str]],
) -> AsyncIterator[str]:
    """Stream response chunks from the configured cloud LLM provider when streaming is enabled."""
    cfg = resolve_llm_config()
    if not cfg["configured"]:
        log_llm_startup_status()
        raise LLMProviderError("Cloud LLM provider is not configured.", retryable=False)

    if not cfg["streaming_enabled"]:
        full = await generate_chat_completion(system_prompt, messages)
        yield full
        return

    timeout = httpx.Timeout(cfg["timeout_seconds"])
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if cfg["provider"] == "openai":
                url = f"{cfg['base_url']}/chat/completions"
                async with client.stream(
                    "POST",
                    url,
                    headers={"Authorization": f"Bearer {cfg['api_key']}"},
                    json={
                        "model": cfg["model"],
                        "temperature": 0.25,
                        "max_tokens": 900,
                        "stream": True,
                        "messages": [{"role": "system", "content": system_prompt}, *messages],
                    },
                ) as res:
                    if res.status_code == 429:
                        raise LLMProviderError("Cloud LLM rate limit exceeded.", status_code=429, retryable=True)
                    if res.status_code >= 400:
                        raise LLMProviderError(
                            f"Cloud LLM returned HTTP {res.status_code}.",
                            status_code=res.status_code,
                            retryable=res.status_code >= 500,
                        )
                    emitted = False
                    async for raw_line in res.aiter_lines():
                        line = raw_line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        payload_str = line[5:].strip()
                        if payload_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(payload_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = ((choices[0].get("delta") or {}).get("content")) or ""
                        if delta:
                            emitted = True
                            yield str(delta)
                    if not emitted:
                        raise LLMProviderError("Cloud LLM stream produced zero content.", retryable=True)
            elif cfg["provider"] == "gemini":
                url = f"{cfg['base_url']}/models/{cfg['model']}:streamGenerateContent"
                async with client.stream(
                    "POST",
                    url,
                    params={"key": cfg["api_key"], "alt": "sse"},
                    json=_build_gemini_payload(system_prompt, messages),
                ) as res:
                    if res.status_code == 429:
                        raise LLMProviderError("Cloud LLM rate limit exceeded.", status_code=429, retryable=True)
                    if res.status_code >= 400:
                        raise LLMProviderError(
                            f"Cloud LLM returned HTTP {res.status_code}.",
                            status_code=res.status_code,
                            retryable=res.status_code >= 500,
                        )
                    emitted = False
                    async for raw_line in res.aiter_lines():
                        line = raw_line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        try:
                            chunk = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue
                        delta = _extract_gemini_text(chunk)
                        if delta:
                            emitted = True
                            yield delta
                    if not emitted:
                        raise LLMProviderError("Cloud LLM stream produced zero content.", retryable=True)
            else:
                raise LLMProviderError(f"Unsupported LLM provider '{cfg['provider']}'.", retryable=False)
    except httpx.TimeoutException as exc:
        raise LLMProviderError("Cloud LLM stream timed out.", status_code=504, retryable=True) from exc
    except httpx.HTTPError as exc:
        raise LLMProviderError(f"Cloud LLM stream network failure: {type(exc).__name__}", retryable=True) from exc
