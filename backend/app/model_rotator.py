"""
Model Rotator — handles AI model API token exhaustion by rotating through
a prioritized list of models. When one model fails with a token/rate-limit
error, automatically try the next model in the rotation chain.

OCI Free Tier constraints (ARM64, 4 OCPU, ~22GB RAM):
- We prioritize lightweight, fast models to keep costs low
- Rotation order: cheap models first, then escalation tier
"""

import os
import logging
import asyncio
import time
from enum import Enum
from typing import Optional, List, Callable, Any, Dict
import traceback

logger = logging.getLogger("swas.model_rotator")


class ModelErrorCode(Enum):
    TOKEN_EXHAUSTED = "token_exhausted"
    RATE_LIMITED = "rate_limited"
    SERVER_ERROR = "server_error"
    AUTH_ERROR = "auth_error"
    NETWORK_ERROR = "network_error"
    UNKNOWN = "unknown"


class ModelCallError(Exception):
    """Raised when a model API call fails."""
    def __init__(self, code: ModelErrorCode, message: str, retryable: bool = True):
        self.code = code
        self.retryable = retryable
        super().__init__(f"[{code.value}] {message}")


class ModelEntry:
    """Represents a model in the rotation chain."""
    def __init__(
        self,
        name: str,
        provider: str,
        api_key_env: str,
        priority: int = 0,
        is_cheap: bool = True,
        rpm_limit: Optional[int] = None,
        daily_quota: Optional[int] = None,
    ):
        self.name = name
        self.provider = provider
        self.api_key_env = api_key_env
        self.priority = priority
        self.is_cheap = is_cheap
        self.rpm_limit = rpm_limit  # requests per minute
        self.daily_quota = daily_quota
        self._requests_this_minute: List[float] = []
        self._requests_today: int = 0
        self._last_reset: float = time.time()
        self._failed_consecutive: int = 0
        self._max_consecutive_failures: int = 3

    def is_rate_limited(self) -> bool:
        """Check if this model is currently rate limited."""
        now = time.time()
        # Reset minute window
        self._requests_this_minute = [
            t for t in self._requests_this_minute if now - t < 60
        ]
        # Reset daily counter
        if now - self._last_reset > 86400:
            self._requests_today = 0
            self._last_reset = now

        if self.rpm_limit and len(self._requests_this_minute) >= self.rpm_limit:
            return True
        if self.daily_quota and self._requests_today >= self.daily_quota:
            return True
        if self._failed_consecutive >= self._max_consecutive_failures:
            return True
        return False

    def record_request(self):
        """Record a successful request."""
        self._requests_this_minute.append(time.time())
        self._requests_today += 1
        self._failed_consecutive = 0

    def record_failure(self):
        """Record a failed request."""
        self._failed_consecutive += 1

    @property
    def api_key(self) -> Optional[str]:
        return os.environ.get(self.api_key_env)

    @property
    def is_available(self) -> bool:
        return self.api_key is not None and not self.is_rate_limited()

    def __repr__(self):
        return f"ModelEntry({self.name}, provider={self.provider}, priority={self.priority})"


class ModelRotator:
    """
    Manages AI model rotation with automatic fallback.

    Usage:
        rotator = ModelRotator()
        result = await rotator.call_with_rotation(prompt, task_type="triage")
    """

    # OCI Free Tier friendly defaults — prioritize cheap, fast models
    DEFAULT_MODEL_CHAIN: List[ModelEntry] = [
        # Tier 1: Ultra-cheap models for high-volume tasks
        ModelEntry(
            name="gemini-2.5-flash",
            provider="google",
            api_key_env="GEMINI_API_KEY",
            priority=1,
            is_cheap=True,
            rpm_limit=15,  # conservative for free tier
        ),
        # Tier 2: Better quality for low-confidence results
        ModelEntry(
            name="gemini-2.5-pro",
            provider="google",
            api_key_env="GEMINI_API_KEY",
            priority=2,
            is_cheap=False,
            rpm_limit=10,
        ),
        # Tier 3: Fallback models (configure with env vars)
        ModelEntry(
            name="gemini-2.0-flash",
            provider="google",
            api_key_env="GEMINI_API_KEY_2",
            priority=3,
            is_cheap=True,
            rpm_limit=15,
        ),
        ModelEntry(
            name="gemini-1.5-flash",
            provider="google",
            api_key_env="GEMINI_API_KEY_3",
            priority=4,
            is_cheap=True,
            rpm_limit=15,
        ),
    ]

    def __init__(self, custom_chain: Optional[List[ModelEntry]] = None):
        self._chain = custom_chain or self.DEFAULT_MODEL_CHAIN
        self._current_index: int = 0
        self._circuit_breaker_failures: Dict[str, int] = {}
        self._circuit_breaker_threshold: int = 5
        self._circuit_breaker_window: float = 300  # 5 minutes
        self._circuit_history: Dict[str, List[float]] = {}
        logger.info(f"ModelRotator initialized with {len(self._chain)} models")

    def _check_circuit_breaker(self, model_name: str) -> bool:
        """Check if circuit breaker is open for a model."""
        now = time.time()
        history = self._circuit_history.get(model_name, [])
        # Only keep failures in the window
        history = [t for t in history if now - t < self._circuit_breaker_window]
        self._circuit_history[model_name] = history
        return len(history) >= self._circuit_breaker_threshold

    def _record_circuit_failure(self, model_name: str):
        """Record a circuit breaker failure."""
        if model_name not in self._circuit_history:
            self._circuit_history[model_name] = []
        self._circuit_history[model_name].append(time.time())

    def _classify_error(self, error: Exception) -> ModelErrorCode:
        """Classify an exception into a ModelErrorCode."""
        err_str = str(error).lower()
        err_type = type(error).__name__.lower()

        if "token" in err_str and ("exhausted" in err_str or "quota" in err_str or "limit" in err_str):
            return ModelErrorCode.TOKEN_EXHAUSTED
        if "rate" in err_str and "limit" in err_str:
            return ModelErrorCode.RATE_LIMITED
        if "429" in err_str:
            return ModelErrorCode.RATE_LIMITED
        if "403" in err_str and "quota" in err_str:
            return ModelErrorCode.TOKEN_EXHAUSTED
        if any(x in err_str for x in ["500", "502", "503", "504", "server"]):
            return ModelErrorCode.SERVER_ERROR
        if any(x in err_str for x in ["401", "403", "auth", "unauthorized"]):
            return ModelErrorCode.AUTH_ERROR
        if any(x in err_type for x in ["timeout", "connection", "network", "aiohttp"]):
            return ModelErrorCode.NETWORK_ERROR
        return ModelErrorCode.UNKNOWN

    def _get_available_models(self, prefer_cheap: bool = True) -> List[ModelEntry]:
        """Get list of available models sorted by priority."""
        available = []
        for m in self._chain:
            if not m.is_available:
                continue
            if self._check_circuit_breaker(m.name):
                logger.debug(f"Circuit breaker open for {m.name}, skipping")
                continue
            available.append(m)

        # Sort by priority, then optionally by cheap first
        available.sort(key=lambda x: (x.priority, not x.is_cheap if prefer_cheap else 0))
        return available

    async def call_with_rotation(
        self,
        call_fn: Callable[[ModelEntry], Any],
        task_type: str = "generic",
        prefer_cheap: bool = True,
        max_retries: int = 3,
    ) -> Any:
        """
        Execute an AI model call with automatic rotation on failure.

        Args:
            call_fn: Async function that takes a ModelEntry and returns the result
            task_type: Description of the task (for logging)
            prefer_cheap: Whether to prefer cheaper models
            max_retries: Maximum number of rotation attempts

        Returns:
            The result from the successful model call

        Raises:
            ModelCallError: If all models fail
        """
        models = self._get_available_models(prefer_cheap=prefer_cheap)

        if not models:
            # Try all models even if circuit breaker is open
            models = [m for m in self._chain if m.is_available]
            if not models:
                raise ModelCallError(
                    ModelErrorCode.UNKNOWN,
                    "No AI models available. Check API keys and rate limits.",
                    retryable=False,
                )

        last_error: Optional[Exception] = None

        for attempt, model in enumerate(models[:max_retries]):
            try:
                logger.info(
                    f"[{task_type}] Attempt {attempt + 1}/{max_retries} "
                    f"using model={model.name} (provider={model.provider})"
                )

                result = await call_fn(model)
                model.record_request()

                logger.info(
                    f"[{task_type}] Success with model={model.name} "
                    f"(attempt {attempt + 1})"
                )
                return result

            except Exception as e:
                last_error = e
                error_code = self._classify_error(e)
                model.record_failure()

                logger.warning(
                    f"[{task_type}] Model {model.name} failed: {error_code.value} — {e}"
                )

                # Record for circuit breaker
                if error_code in (ModelErrorCode.TOKEN_EXHAUSTED,
                                  ModelErrorCode.RATE_LIMITED,
                                  ModelErrorCode.SERVER_ERROR):
                    self._record_circuit_failure(model.name)

                # Don't retry auth errors with the same key
                if error_code == ModelErrorCode.AUTH_ERROR:
                    logger.error(f"Auth error with {model.name} — check API key")
                    continue

                # Brief backoff before next model
                if attempt < len(models) - 1:
                    await asyncio.sleep(2 ** attempt)

        # All models exhausted
        raise ModelCallError(
            self._classify_error(last_error) if last_error else ModelErrorCode.UNKNOWN,
            f"All {len(models)} models failed for task '{task_type}'. "
            f"Last error: {last_error}",
            retryable=True,
        )

    async def call_gemini_with_rotation(
        self,
        prompt: str,
        task_type: str = "generic",
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
        prefer_cheap: bool = True,
    ) -> Dict[str, Any]:
        """
        Convenience method for calling Gemini models with rotation.
        This wraps the google-genai SDK call.
        """
        try:
            from google import genai
            from google.genai import types
        except ImportError:
            logger.error("google-genai package not installed")
            raise ModelCallError(
                ModelErrorCode.UNKNOWN,
                "google-genai package not installed",
                retryable=False,
            )

        async def _call(model: ModelEntry) -> Dict[str, Any]:
            client = genai.Client(api_key=model.api_key)
            response = client.models.generate_content(
                model=model.name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                ),
            )
            return {
                "text": response.text,
                "model_used": model.name,
                "provider": model.provider,
            }

        return await self.call_with_rotation(
            call_fn=_call,
            task_type=task_type,
            prefer_cheap=prefer_cheap,
        )

    def get_status(self) -> Dict[str, Any]:
        """Get current rotator status for health monitoring."""
        return {
            "models": [
                {
                    "name": m.name,
                    "provider": m.provider,
                    "available": m.is_available,
                    "rate_limited": m.is_rate_limited(),
                    "circuit_open": self._check_circuit_breaker(m.name),
                    "consecutive_failures": m._failed_consecutive,
                    "api_key_configured": m.api_key is not None,
                }
                for m in self._chain
            ],
            "total_models": len(self._chain),
            "available_models": len(self._get_available_models()),
        }


# Singleton instance for the application
_model_rotator: Optional[ModelRotator] = None


def get_model_rotator() -> ModelRotator:
    global _model_rotator
    if _model_rotator is None:
        _model_rotator = ModelRotator()
    return _model_rotator


def reset_model_rotator():
    """Reset the singleton — useful for testing."""
    global _model_rotator
    _model_rotator = None
