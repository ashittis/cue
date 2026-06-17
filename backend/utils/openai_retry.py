"""
Generic retry logic for OpenAI API calls.
Adapted from Board21's gemini_retry.py — OpenAI error types substituted.
"""
import time
import logging
from typing import Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
RETRYABLE_MESSAGES = (
    "rate limit",
    "rate_limit",
    "resource exhausted",
    "unavailable",
    "timeout",
    "timed out",
    "connection",
    "overloaded",
    "503",
    "429",
    "502",
    "504",
    "internal server error",
    "bad gateway",
)


def is_retryable_error(e: Exception) -> bool:
    try:
        import openai
        if isinstance(
            e,
            (openai.RateLimitError, openai.APIConnectionError,
             openai.APITimeoutError, openai.InternalServerError),
        ):
            return True
    except ImportError:
        pass
    msg = (str(e) or "").lower()
    if any(phrase in msg for phrase in RETRYABLE_MESSAGES):
        return True
    code = getattr(e, "status_code", None) or getattr(e, "code", None)
    if code is not None:
        try:
            if int(code) in RETRYABLE_STATUS_CODES:
                return True
        except (ValueError, TypeError):
            pass
    return False


def retry_openai(
    max_retries: int = 3,
    backoff_base: float = 2.0,
    backoff_max: float = 60.0,
):
    """Decorator: retries up to max_retries times with exponential backoff."""
    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        def wrapper(*args, **kwargs) -> T:
            last_exc = None
            for attempt in range(1 + max_retries):
                try:
                    return fn(*args, **kwargs)
                except Exception as e:
                    last_exc = e
                    if attempt < max_retries and is_retryable_error(e):
                        delay = min(backoff_base ** (attempt + 1), backoff_max)
                        logger.warning(
                            "[OpenAI] Attempt %s/%s failed (%s), retrying in %.1fs: %s",
                            attempt + 1, 1 + max_retries, type(e).__name__,
                            delay, str(e)[:200],
                        )
                        time.sleep(delay)
                    else:
                        raise
            if last_exc:
                raise last_exc
            raise RuntimeError("OpenAI call failed after retries")
        return wrapper
    return decorator


def retry_openai_call(
    callable_fn: Callable[[], T],
    max_retries: int = 3,
    backoff_base: float = 2.0,
    backoff_max: float = 60.0,
) -> T:
    """Run callable_fn() with exponential backoff on transient failures."""
    last_exc = None
    for attempt in range(1 + max_retries):
        try:
            return callable_fn()
        except Exception as e:
            last_exc = e
            if attempt < max_retries and is_retryable_error(e):
                delay = min(backoff_base ** (attempt + 1), backoff_max)
                logger.warning(
                    "[OpenAI] Attempt %s/%s failed (%s), retrying in %.1fs: %s",
                    attempt + 1, 1 + max_retries, type(e).__name__,
                    delay, str(e)[:200],
                )
                time.sleep(delay)
            else:
                raise
    if last_exc:
        raise last_exc
    raise RuntimeError("OpenAI call failed after retries")
