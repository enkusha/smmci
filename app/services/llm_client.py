"""
LLM client for the analysis pipeline.
Supports MiniMax (primary) and OpenRouter (fallback) providers.
Handles chat completions, vision calls, retries, and cost tracking.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Optional
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)


# ── Configuration ──────────────────────────────────────────────────────────────

@dataclass
class LLMConfig:
    """Provider-agnostic LLM configuration."""
    provider: str  # "minimax" or "openrouter"
    api_key: str
    base_url: str
    model: str
    vision_model: str
    fallback_model: str = "anthropic/claude-3.5-haiku"  # used when primary fails
    max_retries: int = 3
    retry_delay: float = 1.0
    timeout: float = 60.0
    max_tokens: int = 1024


@dataclass
class LLMResponse:
    content: str
    model: str
    tokens_used: int = 0
    cost: float = 0.0
    success: bool = True
    error: Optional[str] = None


# ── MiniMax Client ────────────────────────────────────────────────────────────

class MiniMaxClient:
    """
    Direct MiniMax API client.
    Endpoint: https://api.minimax.chat/v1/text/chatcompletion_v2
    """

    BASE_URL = "https://api.minimax.io/v1"

    def __init__(self, api_key: str, model: str = "MiniMax-M2.7", timeout: float = 60.0, max_retries: int = 3, retry_delay: float = 1.0):
        self.api_key = api_key
        self.model = model
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._client = httpx.Client(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
        self._total_tokens = 0
        self._total_cost = 0.0

    def chat(
        self,
        messages: list[dict],
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> LLMResponse:
        """Send a chat completion request to MiniMax."""
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "reasoning": {"type": "off"},
        }

        content, tokens, cost = self._request_with_retry(payload)
        self._total_tokens += tokens
        self._total_cost += cost

        return LLMResponse(
            content=content,
            model=self.model,
            tokens_used=tokens,
            cost=cost,
            success=True,
        )

    def vision(
        self,
        image_url: str,
        prompt: str,
        max_tokens: int = 512,
    ) -> LLMResponse:
        """MiniMax vision call — sends image URL + text prompt."""
        # MiniMax uses a different vision format
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": image_url}},
                    {"type": "text", "text": prompt},
                ],
            }
        ]
        return self.chat(messages, max_tokens=max_tokens, temperature=0.2)

    @property
    def total_tokens(self) -> int:
        return self._total_tokens

    @property
    def total_cost(self) -> float:
        return self._total_cost

    def _request_with_retry(self, payload: dict, max_retries: int = 3) -> tuple[str, int, float]:
        last_error = ""
        for attempt in range(max_retries):
            try:
                response = self._client.post("/chat/completions", json=payload)
                response.raise_for_status()
                data = response.json()

                choice = data["choices"][0]
                message = choice["message"]
                content = message.get("content", "") if isinstance(message, dict) else str(message or "")
                if not content:
                    content = ""

                usage = data.get("usage", {})
                tokens = usage.get("total_tokens", 0)
                cost = self._estimate_cost(tokens)

                return content, tokens, cost

            except httpx.HTTPStatusError as e:
                last_error = f"HTTP {e.response.status_code}: {e.response.text[:200]}"
                logger.warning(f"MiniMax request failed (attempt {attempt + 1}): {last_error}")
            except Exception as e:
                last_error = str(e)
                logger.warning(f"MiniMax request failed (attempt {attempt + 1}): {last_error}")

            if attempt < max_retries - 1:
                time.sleep(self.retry_delay * (2 ** attempt))

        raise RuntimeError(f"MiniMax request failed after {max_retries} attempts: {last_error}")

    @staticmethod
    def _estimate_cost(tokens: int) -> float:
        # MiniMax pricing (approximate, update as needed)
        return tokens * 1.0 / 1_000_000  # ~$1/M tokens


# ── OpenRouter Client ──────────────────────────────────────────────────────────

class OpenRouterClient:
    """
    OpenRouter API client.
    Endpoint: https://openrouter.ai/api/v1/chat/completions
    """

    BASE_URL = "https://openrouter.ai/api/v1"

    def __init__(self, api_key: str, model: str = "anthropic/claude-3.5-haiku", timeout: float = 60.0, max_retries: int = 3, retry_delay: float = 1.0):
        self.api_key = api_key
        self.model = model
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._client = httpx.Client(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
        self._total_tokens = 0
        self._total_cost = 0.0

    def chat(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> LLMResponse:
        model = model or self.model
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        content, tokens, cost = self._request_with_retry(payload)
        self._total_tokens += tokens
        self._total_cost += cost

        return LLMResponse(
            content=content,
            model=model,
            tokens_used=tokens,
            cost=cost,
            success=True,
        )

    def vision(
        self,
        image_url: str,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 512,
    ) -> LLMResponse:
        model = model or self.model
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        ]
        return self.chat(messages, model=model, max_tokens=max_tokens, temperature=0.2)

    @property
    def total_tokens(self) -> int:
        return self._total_tokens

    @property
    def total_cost(self) -> float:
        return self._total_cost

    def _request_with_retry(self, payload: dict, max_retries: int = 3) -> tuple[str, int, float]:
        last_error = ""
        for attempt in range(max_retries):
            try:
                response = self._client.post("/chat/completions", json=payload)
                response.raise_for_status()
                data = response.json()

                choice = data["choices"][0]
                message = choice["message"]
                raw = message.get("content", "") if isinstance(message, dict) else str(message or "")
                content = raw or ""

                usage = data.get("usage", {})
                tokens = usage.get("total_tokens", 0)
                cost = self._estimate_cost(tokens, payload.get("model", self.model))

                return content, tokens, cost

            except httpx.HTTPStatusError as e:
                last_error = f"HTTP {e.response.status_code}: {e.response.text[:200]}"
                logger.warning(f"OpenRouter request failed (attempt {attempt + 1}): {last_error}")
            except Exception as e:
                last_error = str(e)
                logger.warning(f"OpenRouter request failed (attempt {attempt + 1}): {last_error}")

            if attempt < max_retries - 1:
                time.sleep(self.retry_delay * (2 ** attempt))

        raise RuntimeError(f"OpenRouter request failed after {max_retries} attempts: {last_error}")

    @staticmethod
    def _estimate_cost(tokens: int, model: str) -> float:
        return tokens * 3.0 / 1_000_000


# ── Unified Client (router) ────────────────────────────────────────────────────

class LLMClient:
    """
    Unified LLM client that routes to MiniMax (primary) or OpenRouter (fallback).
    """

    def __init__(self, config: LLMConfig):
        self.config = config
        self._minimax: Optional[MiniMaxClient] = None
        self._openrouter: Optional[OpenRouterClient] = None

    @property
    def minimax(self) -> MiniMaxClient:
        if self._minimax is None:
            self._minimax = MiniMaxClient(
                api_key=self.config.api_key,
                model=self.config.model,
                timeout=self.config.timeout,
            )
        return self._minimax

    @property
    def openrouter(self) -> OpenRouterClient:
        if self._openrouter is None:
            self._openrouter = OpenRouterClient(
                api_key=self.config.api_key,
                model=self.config.model,
                timeout=self.config.timeout,
            )
        return self._openrouter

    @property
    def provider(self) -> str:
        return self.config.provider

    def chat(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.3,
    ) -> LLMResponse:
        max_tokens = max_tokens or self.config.max_tokens

        if self.config.base_url == "https://api.minimax.io/v1":
            # MiniMax direct — bypass OpenRouter entirely
            try:
                return self.minimax.chat(messages, max_tokens=max_tokens, temperature=temperature)
            except Exception as e:
                logger.warning(f"MiniMax direct failed ({e}), no fallback configured")
                raise
        elif self.config.provider == "openrouter":
            return self.openrouter.chat(messages, model=model, max_tokens=max_tokens, temperature=temperature)
        else:
            # OpenRouter-hosted model (e.g. MiniMax-M2.7 via OpenRouter)
            try:
                return self.openrouter.chat(
                    messages,
                    model=self.config.model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
            except Exception as e:
                logger.warning(f"OpenRouter request failed ({e}), falling back to Haiku")
                return self.openrouter.chat(
                    messages,
                    model=self.config.fallback_model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )

    def vision(
        self,
        image_url: str,
        prompt: str,
        model: Optional[str] = None,
    ) -> LLMResponse:
        if self.config.base_url == "https://api.minimax.chat/v1":
            # MiniMax direct — bypass OpenRouter entirely
            try:
                return self.minimax.vision(image_url, prompt)
            except Exception as e:
                logger.warning(f"MiniMax vision direct failed ({e})")
                raise
        else:
            return self.openrouter.vision(image_url, prompt, model=model or self.config.vision_model)

    @property
    def total_tokens(self) -> int:
        if self.config.base_url == "https://api.minimax.io/v1":
            return self.minimax.total_tokens
        return self.openrouter.total_tokens

    @property
    def total_cost(self) -> float:
        if self.config.base_url == "https://api.minimax.io/v1":
            return self.minimax.total_cost
        return self.openrouter.total_cost


# ── Factory ─────────────────────────────────────────────────────────────────────

_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Get or create the global LLM client instance.
    Uses MiniMax if MINIMAX_API_KEY is set, otherwise OpenRouter.
    """
    global _llm_client
    if _llm_client is None:
        from app.config import settings

        # Primary: MiniMax direct API (bypasses OpenRouter entirely)
        minimax_key = getattr(settings, "minimax_api_key", None) or ""
        openrouter_key = getattr(settings, "openrouter_api_key", None) or ""

        if minimax_key:
            # MiniMax direct API — no dependence on OpenRouter credits
            config = LLMConfig(
                provider="minimax",
                api_key=minimax_key,
                base_url="https://api.minimax.io/v1",
                model="MiniMax-M2.7",
                vision_model="MiniMax-M2.7",
                fallback_model="MiniMax-M2.7",
            )
            logger.info("LLM Client: MiniMax direct API")
        elif openrouter_key:
            # OpenRouter only (for other models / when MiniMax key is absent)
            config = LLMConfig(
                provider="minimax",
                api_key=openrouter_key,
                base_url="https://openrouter.ai/api/v1",
                model="minimax/MiniMax-M2.7",
                vision_model="minimax/MiniMax-M2.7",
                fallback_model="anthropic/claude-3.5-haiku",
            )
            logger.info("LLM Client: MiniMax-M2.7 via OpenRouter (fallback=Haiku)")
        else:
            raise RuntimeError("No LLM API key configured. Set MINIMAX_API_KEY or OPENROUTER_API_KEY in .env")

        _llm_client = LLMClient(config)

    return _llm_client


def reset_llm_client() -> None:
    """Reset the global LLM client (useful when config changes)."""
    global _llm_client
    _llm_client = None