"""Natural English speech formatter converting structured findings into coach dialogue."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from sentinel_ai.persistence.models import MatchAnalysisReport, PlayerProfile

if TYPE_CHECKING:
    from sentinel_ai.coaching.context_engine import CompetitiveContextPackage
    from sentinel_ai.coaching.engine import CoachingFindingCard, MatchEvaluationSummary

_CODE_TOKEN_RE = re.compile(r"\b(?:MECH|TAC|ECON)_[A-Z0-9_]+\b")
_SNAKE_FIELD_RE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+){1,4}\b")
_JSON_CHARS_RE = re.compile(r"[{}\[\]`*_#]+")
_RAW_TIMESTAMP_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s{2,}")


def format_timestamp_natural(seconds: float) -> str:
    """Convert raw numeric seconds into conversational time phrasing."""
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    if mins == 0:
        return "early in that clip" if secs < 20 else f"around {secs} seconds in"
    if secs < 10:
        return f"around {mins} minute{'s' if mins != 1 else ''} in"
    return f"around {mins} minute{'s' if mins != 1 else ''} and {secs} seconds in"


def sanitize_for_speech(text: str) -> str:
    """Strip JSON markers, mistake IDs, markdown formatting, and snake_case tokens."""
    cleaned = _CODE_TOKEN_RE.sub("", text)

    def _replace_snake(match: re.Match[str]) -> str:
        tok = match.group(0)
        return tok.replace("_", " ")

    cleaned = _SNAKE_FIELD_RE.sub(_replace_snake, cleaned)
    cleaned = _JSON_CHARS_RE.sub("", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s+([,.!?;:])", r"\1", cleaned)
    cleaned = _SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


def format_match_summary_speech(
    *,
    report: MatchAnalysisReport,
    evaluation: MatchEvaluationSummary,
    profile: PlayerProfile,
    competitive_context: CompetitiveContextPackage | None = None,
) -> str:
    """Generate a calm, conversational 30–50s spoken debrief from structured match findings."""
    parts: list[str] = []

    if report.map_name != "Unknown" and report.agent_name != "Unknown":
        outcome_clause = (
            f" in a {report.scoreline} finish"
            if report.scoreline and report.scoreline != "Unknown"
            else ""
        )
        parts.append(
            f"Let's walk through your {report.agent_name} game on {report.map_name}"
            f"{outcome_clause}."
        )
    else:
        parts.append("Let's walk through what stood out in your recent match recording.")

    if competitive_context is not None and competitive_context.rank_tier != "Unranked":
        parts.append(
            f"Keeping your {competitive_context.rank_display} goals in mind, "
            f"{_uncapitalize_first(sanitize_for_speech(report.executive_summary))}"
        )
    else:
        parts.append(sanitize_for_speech(report.executive_summary))

    if evaluation.validated_strengths:
        s = evaluation.validated_strengths[0]
        obs = sanitize_for_speech(s.mistake_or_good_decision.removeprefix("Good Decision:").strip())
        parts.append(f"One habit worth keeping is how you handled {_uncapitalize_first(obs)}")

    if evaluation.top_weaknesses:
        top = evaluation.top_weaknesses[0]
        when_phrase = format_timestamp_natural(top.timestamp_seconds)
        habit_lead = (
            "The biggest priority, especially since it showed up in previous reviews too, "
            if top.is_repeated_pattern
            else "Your main takeaway from this game "
        )
        why_clean = sanitize_for_speech(top.why_it_mattered.split("(")[0])
        consider_clean = sanitize_for_speech(top.stronger_player_consideration)
        parts.append(
            f"{habit_lead}happened {when_phrase}. "
            f"{_ensure_sentence(why_clean)} "
            f"{_ensure_sentence(consider_clean)}"
        )

    if evaluation.personalized_routines:
        drill = evaluation.personalized_routines[0]
        drill_clean = sanitize_for_speech(drill.drill_description)
        parts.append(
            f"Before your next queue, spend about {drill.time_allocation} on this: "
            f"{_ensure_sentence(drill_clean)}"
        )

    if report.uncertain_observations:
        parts.append(
            "A quick caveat: a couple of moments were partially obscured on screen, so we left "
            "those out of your confirmed priorities."
        )

    joined = " ".join(p.strip() for p in parts if p.strip())
    return sanitize_for_speech(joined)


def format_finding_speech(card: CoachingFindingCard) -> str:
    """Convert an individual 6-part finding card into a concise spoken coaching explanation."""
    when_phrase = format_timestamp_natural(card.timestamp_seconds)
    fact = sanitize_for_speech(card.what_happened)
    why = sanitize_for_speech(card.why_it_mattered.split("(")[0])
    consider = sanitize_for_speech(card.stronger_player_consideration)
    practice = sanitize_for_speech(card.what_to_practice)

    if card.is_positive:
        return sanitize_for_speech(
            f"At a strong moment {when_phrase}, {_uncapitalize_first(fact)} "
            f"{_ensure_sentence(why)} Keep reinforcing that habit by "
            f"{_uncapitalize_first(practice)}"
        )

    return sanitize_for_speech(
        f"Looking at the play {when_phrase}: {_ensure_sentence(fact)} "
        f"{_ensure_sentence(why)} "
        f"Next time in that position, {_uncapitalize_first(_ensure_sentence(consider))} "
        f"To lock that in, practice this: {_ensure_sentence(practice)}"
    )


def format_qa_answer_speech(answer_text: str) -> str:
    """Prepare a conversational coach Q&A answer for natural TTS playback."""
    lines: list[str] = []
    for raw_line in answer_text.splitlines():
        line = raw_line.strip().lstrip("•- ").strip()
        if not line:
            continue
        if line.startswith("(Answered locally"):
            continue
        lines.append(_ensure_sentence(sanitize_for_speech(line)))
    text = " ".join(lines)
    # Replace verbose raw float seconds like "142.0s" or "at 90s" with softer spoken phrasing
    text = _RAW_TIMESTAMP_RE.sub(
        lambda m: format_timestamp_natural(float(m.group(1))),
        text,
    )
    return sanitize_for_speech(text)


def chunk_speech_script(text: str, *, max_chars: int = 2400) -> list[str]:
    """Split script on sentence boundaries safely under Gemini TTS input token caps."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) > max_chars:
            if current:
                chunks.append(" ".join(current))
                current = []
                current_len = 0
            for idx in range(0, len(sent), max_chars):
                chunks.append(sent[idx : idx + max_chars].strip())
            continue

        if current_len + len(sent) + 1 > max_chars and current:
            chunks.append(" ".join(current))
            current = [sent]
            current_len = len(sent)
        else:
            current.append(sent)
            current_len += len(sent) + 1

    if current:
        chunks.append(" ".join(current))
    return chunks


def _ensure_sentence(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    if stripped[-1] in ".!?":
        return stripped
    return f"{stripped}."


def _uncapitalize_first(text: str) -> str:
    if len(text) < 2:
        return text.lower()
    if text[:2].isupper():
        return text
    return text[0].lower() + text[1:]
