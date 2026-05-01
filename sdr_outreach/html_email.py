"""Convert plain-text email body to HTML for sending."""

import html as html_module
import re
from typing import Optional

from openai import OpenAI


def text_to_html_body(
    plain_text: str,
    *,
    openai_client: OpenAI,
    model: str = "gpt-4o-mini",
) -> str:
    """
    Convert a plain-text (or lightly markdown) email body to HTML.

    Uses the LLM for a simple, clear layout. On failure, returns minimally
    escaped HTML so we always have valid content to send.
    """
    if not (plain_text or "").strip():
        return ""

    try:
        response = openai_client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You convert a text email body to an HTML email body. "
                        "Output only the HTML fragment (body content), no preamble. "
                        "Use simple, clear, compelling layout: paragraphs in <p>, "
                        "line breaks as <br>, links as <a href=\"...\">. "
                        "No markdown code fences or explanation."
                    ),
                },
                {"role": "user", "content": plain_text.strip()},
            ],
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            return _minimal_html_escape(plain_text)
        # Strip ```html ... ``` or ``` ... ``` if present
        text = re.sub(r"^```(?:html)?\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
        return text.strip() or _minimal_html_escape(plain_text)
    except Exception:
        return _minimal_html_escape(plain_text)


def _minimal_html_escape(plain: str) -> str:
    """Escape plain text for safe HTML; preserve line breaks as <br>."""
    escaped = html_module.escape(plain.strip())
    return escaped.replace("\n", "<br>\n")
