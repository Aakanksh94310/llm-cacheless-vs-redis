from __future__ import annotations

import time
from typing import Optional, List, Dict

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # type: ignore

from app.config import settings


def get_llm_chat_completion(messages: List[Dict[str, str]]) -> str:
    """
    Sends a structured list of messages to the LLM.
    """
    if OpenAI is None:
        return "ERROR: 'openai' package not installed."

    client = OpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key=settings.OPENAI_API_KEY,
    )

    try:
        response = client.chat.completions.create(
            model=settings.MODEL_NAME,
            messages=messages,
            temperature=0.1,
            max_tokens=512,
        )
        return response.choices[0].message.content or ""
    except Exception as e:
        return f"ERROR: LLM call failed: {str(e)}"
