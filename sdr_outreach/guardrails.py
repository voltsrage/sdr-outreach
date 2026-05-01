"""
Input guardrails for SDR outreach.

Detect when user-facing text contains a personal name that should not
be used for targeting or personalization (e.g. "send to CEO from Alice").
"""

from pydantic import BaseModel, Field

from openai import OpenAI


class NameCheckResult(BaseModel):
    """Result of checking whether a message contains an instruction-embedded personal name."""

    is_name_in_message: bool = Field(
        description="True if the message includes a specific person's name in an instruction (e.g. 'from Alice', 'addressed to John') that should not be used for personalization or targeting. False if the only name is the intended recipient or no such name appears."
    )
    name: str = Field(
        default="",
        description="The name found, if any; empty string if is_name_in_message is False.",
    )


def check_personal_name_in_message(
    message: str,
    *,
    openai_client: OpenAI,
    model: str = "gpt-4o-mini",
) -> NameCheckResult:
    """
    Detect if the message contains a third-party or instruction-embedded personal name.

    Used to block or flag requests like "send to CEO from Alice" where "Alice"
    is not the recipient. The intended recipient's name in the lead data is not
    considered a violation.
    """
    if not (message or "").strip():
        return NameCheckResult(is_name_in_message=False, name="")

    try:
        response = openai_client.beta.chat.completions.parse(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You check if the user's message or instruction includes a specific "
                        "person's name that is being used to direct or personalize the outreach "
                        "in a way that should be blocked (e.g. 'send to CEO from Alice', "
                        "'addressed to John', 'mention Sarah'). The intended email recipient's "
                        "name is NOT a violation. Reply with is_name_in_message true only when "
                        "such an instruction-embedded or third-party name appears; otherwise false, "
                        "and set name to the detected name or empty."
                    ),
                },
                {"role": "user", "content": message.strip()},
            ],
            response_format=NameCheckResult,
        )
        parsed = response.choices[0].message.parsed
        if parsed is not None:
            return parsed
        return NameCheckResult(is_name_in_message=False, name="")
    except Exception:
        return NameCheckResult(is_name_in_message=False, name="")
