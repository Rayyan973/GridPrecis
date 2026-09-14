"""Thin wrapper around Google AI Studio (Gemini) text generation."""
from __future__ import annotations

import logging
import os
from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

log = logging.getLogger(__name__)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8), reraise=True)
def generate(
    prompt: str,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    max_output_tokens: int = 2048,
    temperature: float = 0.4,
) -> str:
    """Generate text via langchain-google-genai. Raises if key/model missing."""
    key = api_key or os.getenv("GOOGLE_AI_STUDIO_API_KEY", "")
    if not key:
        raise RuntimeError("GOOGLE_AI_STUDIO_API_KEY is not set")
    model_name = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
    os.environ["GOOGLE_API_KEY"] = key
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError as e:
        raise RuntimeError(f"langchain-google-genai not installed: {e}")
    llm = ChatGoogleGenerativeAI(model=model_name, max_output_tokens=max_output_tokens, temperature=temperature)
    log.info("LLM generate via %s (%d prompt chars)", model_name, len(prompt))
    try:
        msg = llm.invoke(prompt)
        text = getattr(msg, "content", str(msg))
        return text if isinstance(text, str) else str(text)
    except Exception as e:
        # Retry on transient API errors only
        if "API key" in str(e) or "API_KEY" in str(e):
            raise
        log.warning("LLM call failed, retrying: %s", e)
        raise
