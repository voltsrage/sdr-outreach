"""
Email Brain: build prompts and generate cold email subject/body via OpenAI.

Single place for LLM calls and tone definitions; prompt changes stay here.
"""

from typing import Any, List, Optional

from openai import OpenAI

from sdr_outreach.models import GeneratedEmail, GeneratedEmailSchema

# Order and labels for UI; value is the tone key used in prompts.
TONES = (
    "professional",
    "concise",
    "formal",
    "friendly",
    "consultative",
    "direct",
    "witty",
)
TONE_DESCRIPTIONS = {
    "professional": "Polished, business-appropriate; default.",
    "concise": "Short, scannable; minimal small talk.",
    "formal": "More formal/corporate; suitable for enterprise or C-level.",
    "friendly": "Warm and approachable while staying business-appropriate.",
    "consultative": "Advisory, expert tone; helpful and solution-focused.",
    "direct": "Straight to the point; no fluff.",
    "witty": "Lightly clever or memorable; use sparingly in formal contexts.",
}


def _format_touch(t: Any) -> str:
    """Format one touch for prompt context (Touchpoint or dict-like)."""
    atype = getattr(
        t, "activity_type",
        t.get("activity_type", "touch") if isinstance(t, dict) else "touch",
    )
    created = getattr(
        t, "created_at",
        t.get("created_at", "") if isinstance(t, dict) else "",
    )
    payload = getattr(
        t, "payload",
        t.get("payload", {}) if isinstance(t, dict) else {},
    )
    if isinstance(payload, dict):
        subject = (payload.get("subject") or payload.get("body_snippet") or "")[:80]
    else:
        subject = str(payload)[:80]
    return f"{atype} on {created}: {subject}"


def build_context_snippet(
    company_context: Optional[dict[str, Any]] = None,
    recipient_title: Optional[str] = None,
    recipient_role: Optional[str] = None,
    linkedin_url: Optional[str] = None,
    website_summary: Optional[str] = None,
    previous_touches: Optional[List[Any]] = None,
) -> str:
    """
    Build the single context block used in the prompt (and for UI display).

    Returns a short string summarizing company and recipient for personalization.
    """
    parts = []
    if previous_touches:
        touch_str = "; ".join(_format_touch(t) for t in previous_touches)
        parts.append(
            f"Previous touches with this lead: {touch_str}. "
            "Do not duplicate; if already contacted, consider a follow-up angle."
        )
    if company_context and any(company_context.values()):
        ctx = []
        if company_context.get("industry"):
            ctx.append(f"Industry: {company_context['industry']}")
        if company_context.get("size"):
            ctx.append(f"Size: {company_context['size']} employees")
        if company_context.get("summary"):
            summary = (company_context["summary"] or "").strip()
            if len(summary) > 100:
                summary = summary[:97] + "..."
            ctx.append(f"Summary: {summary}")
        if company_context.get("recent_news"):
            ctx.append(f"Recent: {company_context['recent_news']}")
        if ctx:
            parts.append("Company: " + " | ".join(ctx))
    if website_summary and website_summary.strip():
        parts.append("Company context from their website: " + website_summary.strip())
    role_title_parts = [
        str(x).strip() for x in (recipient_role, recipient_title)
        if x and str(x).strip()
    ]
    if role_title_parts:
        combined = " / ".join(role_title_parts)
        parts.append(f"Recipient role/title: {combined}.")
    if parts:
        snippet = " ".join(parts)
        snippet += " Use only the recipient's real name in the greeting; never "
        snippet += "use [Recipient Name] or placeholders."
        if linkedin_url and linkedin_url.strip():
            snippet += f" LinkedIn: {linkedin_url.strip()}"
        return snippet
    return ""


class PromptBuilder:
    """Builds the user prompt for cold email generation from lead and campaign."""

    def build(
        self,
        lead_name: str,
        company_name: str,
        product_description: str,
        tone: str = "professional",
        sender_name: Optional[str] = None,
        sender_position: Optional[str] = None,
        sender_company: Optional[str] = None,
        sender_contact: Optional[str] = None,
        company_context: Optional[dict[str, Any]] = None,
        recipient_title: Optional[str] = None,
        recipient_role: Optional[str] = None,
        recipient_linkedin: Optional[str] = None,
        website_summary: Optional[str] = None,
        previous_touches: Optional[List[Any]] = None,
    ) -> str:
        """
        Return a single prompt string for the model.

        Uses one context snippet from company + recipient data. Strict format
        and placeholder rules for reliable output.
        """
        effective_tone = tone if tone in TONES else "professional"
        tone_instruction = TONE_DESCRIPTIONS.get(
            effective_tone, "Polished, business-appropriate."
        )
        lines = [
            "You are writing a cold sales email.",
            (
                f"Recipient: {lead_name} at {company_name}. "
                f"Product/offer: {product_description}. "
                f"Tone: {effective_tone} — {tone_instruction}"
            ),
        ]
        context_snippet = build_context_snippet(
            company_context=company_context,
            recipient_title=recipient_title,
            recipient_role=recipient_role,
            linkedin_url=recipient_linkedin,
            website_summary=website_summary,
            previous_touches=previous_touches,
        )
        if context_snippet:
            lines.append("Context for personalization: " + context_snippet)
        lines.append(
            "Output a subject (one short line) and body (2–4 short paragraphs, "
            "under 150 words). No preamble. Never use [Recipient's Name], "
            "[Your Name], or any bracketed placeholders; use the actual "
            "names and details given above."
        )
        if any([sender_name, sender_position, sender_company, sender_contact]):
            sig = [x for x in [sender_name, sender_position, sender_company, sender_contact] if x]
            lines.append(
                "Use this exact signature — do not use [Your Name] or any "
                "placeholders: " + " | ".join(sig)
            )
        else:
            lines.append(
                "No sender details provided; you may use placeholders in the "
                "signature (e.g. [Your Name], [Your Position], [Your Company], "
                "[Your Contact Information])."
            )
        return " ".join(lines)


class EmailGenerator:
    """Calls the OpenAI model with PromptBuilder output; returns GeneratedEmail."""

    def __init__(self, client: OpenAI, model: str = "gpt-4o-mini") -> None:
        self.client = client
        self.model = model
        self.prompt_builder = PromptBuilder()

    def generate(
        self,
        lead_name: str,
        company_name: str,
        product_description: str,
        tone: str = "professional",
        sender_name: Optional[str] = None,
        sender_position: Optional[str] = None,
        sender_company: Optional[str] = None,
        sender_contact: Optional[str] = None,
        company_context: Optional[dict[str, Any]] = None,
        recipient_title: Optional[str] = None,
        recipient_role: Optional[str] = None,
        recipient_linkedin: Optional[str] = None,
        website_summary: Optional[str] = None,
        previous_touches: Optional[List[Any]] = None,
    ) -> GeneratedEmail:
        """Generate one cold email for the given lead and product."""
        prompt = self.prompt_builder.build(
            lead_name=lead_name,
            company_name=company_name,
            product_description=product_description,
            tone=tone,
            sender_name=sender_name,
            sender_position=sender_position,
            sender_company=sender_company,
            sender_contact=sender_contact,
            company_context=company_context,
            recipient_title=recipient_title,
            recipient_role=recipient_role,
            recipient_linkedin=recipient_linkedin,
            website_summary=website_summary,
            previous_touches=previous_touches,
        )
        try:
            response = self.client.beta.chat.completions.parse(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                response_format=GeneratedEmailSchema,
            )
            parsed = response.choices[0].message.parsed
            if parsed is None:
                raw = (response.choices[0].message.content or "") if response.choices else ""
                return self._fallback_email(raw)
            return GeneratedEmail(subject=parsed.subject, body=parsed.body)
        except Exception:
            return self._fallback_email("")

    def _fallback_email(self, raw: str) -> GeneratedEmail:
        """Return safe defaults when structured output fails."""
        subject, body = "Cold outreach", (raw or "").strip()
        if "Subject:" in raw and "Body:" in raw:
            parts = raw.split("Body:", 1)
            if len(parts) == 2:
                subject = (
                    parts[0].replace("Subject:", "").strip().split("\n")[0].strip()
                    or subject
                )
                body = parts[1].strip() or body
        return GeneratedEmail(subject=subject, body=body)
