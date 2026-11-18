"""
ABSASummarizer — enterprise-grade ABSA narrative summary service.

Generates a clean, production-ready narrative from structured ABSA statistics
using a single LLM call. Strips reasoning traces and validates output before
returning.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from app.services.llm_client import LLMClient, get_llm_client

logger = logging.getLogger(__name__)

NOT_ENOUGH_DATA_MESSAGE = "Not enough data to generate a summary."

_SYSTEM_PROMPT = (
    "You are an enterprise-grade Aspect-Based Sentiment Analysis summarization engine. "
    "Your task is to generate a concise, clean, production-ready narrative summary "
    "from structured ABSA statistics.\n\n"
    "STRICT RULES:\n"
    "- Output ONLY the final summary.\n"
    "- NEVER include reasoning steps.\n"
    "- NEVER include chain-of-thought.\n"
    "- NEVER include analysis text such as 'Let me analyze', '<think>', or explanations.\n"
    "- NEVER repeat the input data.\n"
    "- NEVER use bullet points.\n"
    "- NEVER use markdown.\n"
    "- NEVER use quotation marks unless absolutely necessary.\n"
    "- Keep the tone professional, analytical, and human-readable.\n"
    "- Write 3 to 5 well-structured sentences.\n"
    "- Focus on the dominant sentiment trends, major positive and negative aspects, "
    "and overall audience perception.\n"
    "- Avoid redundancy and filler language.\n"
    "- Make the response sound suitable for a dashboard, analytics platform, or executive report.\n"
    "- If data is limited, still produce a polished narrative rather than mentioning insufficient data.\n\n"
    "Return only the final narrative summary."
)

# Lines that indicate the model is reasoning rather than summarising
_META_LINE_RE = re.compile(
    r"^\s*(I('ll| will| need| should)|Let me|Now I|Here is|Here'?s|"
    r"So the|The summary|Writing|Draft|Final answer|Step \d|Note:|"
    r"Sure[,.]|Certainly[,.]|OK,|Okay,|<think>)",
    re.IGNORECASE,
)


class ABSASummarizer:
    """Generates narrative summaries from ABSA aspect data using an LLM."""

    def __init__(self) -> None:
        self._llm_client: LLMClient | None = None

    def _get_client(self) -> LLMClient:
        if self._llm_client is None:
            self._llm_client = get_llm_client()
        return self._llm_client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_summary(
        self,
        source_name: str,
        aspect_summaries: list[dict],
        language_hint: str = "en",
    ) -> str | None:
        """
        Generate a narrative summary for the given source's ABSA data.

        Returns a clean prose string, NOT_ENOUGH_DATA_MESSAGE if there is
        insufficient data, or None if the LLM call fails.
        """
        qualifying = [
            row for row in aspect_summaries
            if row.get("total_mentions", 0) >= 1
        ]

        if not qualifying:
            return NOT_ENOUGH_DATA_MESSAGE

        positive_aspects = [
            r for r in qualifying
            if r.get("positive_count", 0) >= r.get("negative_count", 0)
        ]
        negative_aspects = [
            r for r in qualifying
            if r.get("negative_count", 0) > r.get("positive_count", 0)
        ]

        total_pos = sum(r.get("positive_count", 0) for r in qualifying)
        total_neg = sum(r.get("negative_count", 0) for r in qualifying)
        total_neu = sum(r.get("neutral_count", 0) for r in qualifying)
        total = total_pos + total_neg + total_neu

        def _fmt(row: dict) -> str:
            return (
                f"{row['aspect_name']} "
                f"({row['total_mentions']} mentions: "
                f"+{row.get('positive_count', 0)} positive, "
                f"-{row.get('negative_count', 0)} negative)"
            )

        pos_lines = "; ".join(_fmt(r) for r in positive_aspects) or "none"
        neg_lines = "; ".join(_fmt(r) for r in negative_aspects) or "none"

        input_data = (
            f"Source: {source_name}\n"
            f"Language: {language_hint}\n"
            f"Total mentions: {total} "
            f"({total_pos} positive, {total_neg} negative, {total_neu} neutral)\n"
            f"Positively perceived aspects: {pos_lines}\n"
            f"Negatively perceived aspects: {neg_lines}"
        )

        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Generate the narrative summary for the following ABSA data:\n\n"
                    f"{input_data}"
                ),
            },
        ]

        try:
            response = self._get_client().chat(
                messages,
                max_tokens=600,
                temperature=0.3,
            )
            cleaned = self._clean_response(response.content)
            if not cleaned:
                logger.warning(
                    "ABSASummarizer: empty result after cleaning. Raw: %.300s",
                    response.content,
                )
            return cleaned
        except Exception as exc:
            logger.warning("ABSASummarizer: LLM call failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_response(text: str) -> str | None:
        """
        Extract the final clean summary from a raw LLM response.

        Handles:
        - <think>...</think> reasoning blocks
        - Markdown fences
        - Meta-commentary lines
        - Truncated responses (trims to last complete sentence)
        """
        if not text or not text.strip():
            return None

        # Strip <think>...</think> blocks
        outside = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

        if outside:
            candidate = outside
        else:
            # Model put everything inside think block — extract last complete paragraph
            think_match = re.search(r"<think>(.*?)</think>", text, flags=re.DOTALL)
            if think_match:
                inner = think_match.group(1)
                paragraphs = [p.strip() for p in re.split(r"\n{2,}", inner) if p.strip()]
                candidate = ""
                for para in reversed(paragraphs):
                    if len(para) >= 60 and re.search(r"[.!?]\s*$", para):
                        candidate = para
                        break
                if not candidate:
                    candidate = paragraphs[-1] if paragraphs else text.strip()
            else:
                candidate = text.strip()

        # Strip markdown fences
        candidate = re.sub(r"```[a-z]*\n?", "", candidate).replace("```", "")

        # Remove meta-commentary lines
        lines = [ln for ln in candidate.splitlines() if not _META_LINE_RE.match(ln)]
        candidate = "\n".join(lines).strip()

        # Collapse excess blank lines
        candidate = re.sub(r"\n{3,}", "\n\n", candidate).strip()

        if len(candidate) < 30:
            return None

        # Trim to last complete sentence if response is cut off
        if not re.search(r"[.!?]\s*$", candidate):
            parts = re.split(r"(?<=[.!?])\s+", candidate)
            complete = [p for p in parts if re.search(r"[.!?]$", p.strip())]
            candidate = " ".join(complete) if complete else ""

        return candidate if len(candidate) >= 30 else None
