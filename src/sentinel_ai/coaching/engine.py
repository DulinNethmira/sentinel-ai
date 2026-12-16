"""Professional VALORANT coaching intelligence, 6-part findings, and training routines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sentinel_ai.coaching.rank_adaptive import adapt_coaching_framing
from sentinel_ai.knowledge import get_knowledge_pillar, get_mistake_entry
from sentinel_ai.persistence.models import (
    CoachingRecommendation,
    MatchAnalysisReport,
    MistakeCategory,
    MistakeEvidence,
    PlayerProfile,
    RankGroupKey,
    StructuredFinding,
    TrainingPlanItem,
)

if TYPE_CHECKING:
    from sentinel_ai.coaching.context_engine import CompetitiveContextPackage

_SEVERITY_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "low": 1}


@dataclass(frozen=True, slots=True)
class CoachingFindingCard:
    """Professional 6-part coaching breakdown grounded in observable match evidence."""

    title: str
    is_positive: bool
    category: MistakeCategory
    severity_or_impact: str
    what_happened: str
    mistake_or_good_decision: str
    why_it_mattered: str
    stronger_player_consideration: str
    what_to_practice: str
    timestamp_seconds: float
    confidence: float
    evidence_source: str
    is_repeated_pattern: bool = False
    uncertainty_note: str | None = None


@dataclass(frozen=True, slots=True)
class MatchEvaluationSummary:
    """Complete professional coach evaluation of a completed match report."""

    coach_overview: str
    top_weaknesses: list[CoachingFindingCard]
    validated_strengths: list[CoachingFindingCard]
    uncertain_notes: list[StructuredFinding]
    mechanical_evaluation: str
    tactical_evaluation: str
    decision_making_evaluation: str
    personalized_routines: list[TrainingPlanItem]
    calibration_summary: str = ""


_SPECIFIC_ROUTINES: dict[str, dict[str, str]] = {
    "MECH_CROSSHAIR_LOW": {
        "skill": "Head-Level Crosshair Placement",
        "pillar": "crosshair_placement",
        "exercise": (
            "Play 2 Sheriff-only Deathmatches focused strictly on keeping your crosshair at head "
            "height relative to map boxes and wall trim; never crouch-spray."
        ),
        "time": "15 minutes",
        "difficulty": "Beginner",
        "objective": "Eliminate downward crosshair drift while clearing angles and rotating.",
        "eval": "Track headshot percentage and whether first contact requires vertical flicks.",
    },
    "MECH_MOVEMENT_ERROR": {
        "skill": "Counter-Strafing & Movement Accuracy",
        "pillar": "counter_strafing",
        "exercise": (
            "In The Range with Movement Error graph enabled, strafe left/right and fire 2-bullet "
            "Vandal bursts only inside the zero-velocity deadzone window for 100 eliminations."
        ),
        "time": "10 minutes",
        "difficulty": "Intermediate",
        "objective": "Ensure movement velocity reaches zero before the first bullet is fired.",
        "eval": "Check the shooting error graph for blue (clean) vs yellow (movement error) bars.",
    },
    "MECH_CROUCH_SPRAY": {
        "skill": "Burst-Strafe Discipline & Aim Reset",
        "pillar": "aim_fundamentals",
        "exercise": (
            "Run 1 Deathmatch with crouch unbound (or strictly avoided past 15m), firing 2–3 "
            "round bursts with a micro-strafe between bursts."
        ),
        "time": "15 minutes",
        "difficulty": "Intermediate",
        "objective": "Replace panic crouch-sprays at range with controlled burst-strafe resets.",
        "eval": "Count how many 20m+ duels end in clean 1–2 burst kills vs full-auto sprays.",
    },
    "MECH_WIDE_EXPOSE": {
        "skill": "Angle Slicing & Peeking Isolation",
        "pillar": "peeking_techniques",
        "exercise": (
            "Walk through a custom map choke (e.g., Ascent A Main or Haven C Long) clearing "
            "each common defender angle one step at a time using hard cover to stay hidden from "
            "secondary angles."
        ),
        "time": "10 minutes",
        "difficulty": "Intermediate",
        "objective": (
            "Isolate contested peeks into sequential 1v1s instead of exposing to multiple angles."
        ),
        "eval": "In your next VOD, verify deaths happen to the angle you are actively clearing.",
    },
    "TAC_DRY_PEEK": {
        "skill": "Utility-Assisted Peeking & Ability Timing",
        "pillar": "utility_management",
        "exercise": (
            "In 1 Unrated/Swiftplay match, apply a mandatory pre-swing rule: glance at your bottom "
            "ability bar before every mid-round duel and spend flash/recon/smoke if available."
        ),
        "time": "20 minutes",
        "difficulty": "Beginner",
        "objective": "Convert coin-flip dry peeks into utility-advantaged engagements.",
        "eval": "Review next match deaths and count how many occurred with full unused utility.",
    },
    "TAC_NO_TRADE_SPACING": {
        "skill": "Trade Spacing & Team Swing Timing",
        "pillar": "trading",
        "exercise": (
            "When playing second-in during executes or retakes, stay within 1–2 seconds of your "
            "teammate's peek path on the minimap and swing immediately on first contact."
        ),
        "time": "20 minutes",
        "difficulty": "Intermediate",
        "objective": "Prevent untraded entry deaths and convert openings into 1-for-1 or better.",
        "eval": "Check killfeed timing: aim for < 1.5s gap between teammate death and trade shot.",
    },
    "TAC_OVERPEEK_ADVANTAGE": {
        "skill": "Advantage Preservation & Cover Discipline",
        "pillar": "competitive_decision_making",
        "exercise": (
            "In post-plant or man-advantage rounds (5v3, 4v2), hold passive crossfires from hard "
            "cover and allow the spike timer to force opponents to swing into you."
        ),
        "time": "15 minutes",
        "difficulty": "Intermediate",
        "objective": "Stop throwing away man-advantage rounds via unnecessary solo ego-peeks.",
        "eval": (
            "Track round conversion rate whenever your team reaches a 2-player or post-plant lead."
        ),
    },
    "TAC_PANIC_RELOAD": {
        "skill": "Ammo Discipline & Cover Reloading",
        "pillar": "positioning",
        "exercise": (
            "Practice playing out duels with 10+ bullets in Deathmatch; only press reload "
            "once fully behind hard cover with immediate angles cleared."
        ),
        "time": "10 minutes",
        "difficulty": "Beginner",
        "objective": "Eliminate mid-animation reload deaths in exposed positions.",
        "eval": "Verify zero deaths while reloading with >= 8 bullets still in the magazine.",
    },
    "TAC_MINIMAP_BLINDNESS": {
        "skill": "Minimap Cadence & Rotation Awareness",
        "pillar": "rotations",
        "exercise": (
            "Build a rhythmic minimap check after every cleared corner, killfeed event, or utility "
            "call across 2 Swiftplay/Competitive matches."
        ),
        "time": "20 minutes",
        "difficulty": "Intermediate",
        "objective": "Spot flank warnings, teammate spacing gaps, and enemy pings early.",
        "eval": "Check VODs for earlier reactions to visible minimap icons and spike drops.",
    },
    "ECON_DESYNC_BUY": {
        "skill": "Team Economy Alignment",
        "pillar": "economy_management",
        "exercise": (
            "During every buy phase, check teammates' next-round credits before clicking any "
            "weapon and match the majority save/buy threshold (3,900+ for full buy)."
        ),
        "time": "10 minutes",
        "difficulty": "Beginner",
        "objective": "Prevent solo force-buys that leave you on pistols during team rifle rounds.",
        "eval": "Audit round-by-round buy table for 100% alignment with team rifle rounds.",
    },
}


class CoachingEngine:
    """Evaluates match reports with evidence-first professional VALORANT coaching."""

    MAX_SCRIPT_CHARS = 6000
    MAX_PRIORITIZED_WEAKNESSES = 3

    def enrich_report(
        self, report: MatchAnalysisReport, profile: PlayerProfile
    ) -> MatchAnalysisReport:
        """Rank mistakes/recommendations, correlate recurring habits, and refine spoken script."""
        sorted_mistakes = sorted(
            report.mistakes,
            key=lambda m: (
                -_SEVERITY_WEIGHT.get(m.severity, 1),
                -m.confidence,
                m.timestamp_seconds,
            ),
        )

        sorted_recs = sorted(report.recommendations, key=lambda r: r.priority)
        if not sorted_recs and sorted_mistakes:
            top = sorted_mistakes[0]
            kb = get_mistake_entry(top.mistake_code)
            sorted_recs = [
                CoachingRecommendation(
                    priority=1,
                    title=top.title,
                    category=top.category,
                    drill_or_habit=kb.prescription if kb else top.corrective_action,
                    expected_impact=top.impact_explanation,
                    related_timestamps=[top.timestamp_seconds],
                )
            ]
        normalized_recs = [
            rec.model_copy(update={"priority": idx})
            for idx, rec in enumerate(sorted_recs[:10], start=1)
        ]

        spoken_script = report.spoken_script.strip()
        if not spoken_script:
            spoken_script = self.build_spoken_script(
                report.model_copy(
                    update={"mistakes": sorted_mistakes, "recommendations": normalized_recs}
                ),
                profile,
            )
        if len(spoken_script) > self.MAX_SCRIPT_CHARS:
            spoken_script = spoken_script[: self.MAX_SCRIPT_CHARS - 3].rstrip() + "..."

        return report.model_copy(
            update={
                "mistakes": sorted_mistakes,
                "recommendations": normalized_recs,
                "spoken_script": spoken_script,
            }
        )

    def evaluate_match(
        self,
        report: MatchAnalysisReport,
        profile: PlayerProfile,
        *,
        competitive_context: CompetitiveContextPackage | None = None,
    ) -> MatchEvaluationSummary:
        """Build the 6-part professional review prioritizing the top 3 impactful weaknesses."""
        repeated_codes = {
            w.mistake_code for w in profile.recurring_weaknesses if w.occurrences >= 2
        }

        rank_group_key: RankGroupKey | None = (
            competitive_context.rank_group_key if competitive_context else None
        )
        priority_keywords = (
            " ".join(competitive_context.rank_group_profile.coaching_priorities).lower()
            if competitive_context
            else ""
        )

        ranked_mistakes = sorted(
            report.mistakes,
            key=lambda m: (
                -int(m.mistake_code in repeated_codes),
                -_SEVERITY_WEIGHT.get(m.severity, 1),
                -int(m.category in priority_keywords),
                -m.confidence,
                m.timestamp_seconds,
            ),
        )

        top_three = [
            self._mistake_to_card(
                m,
                is_repeated=(m.mistake_code in repeated_codes),
                rank_group_key=rank_group_key,
            )
            for m in ranked_mistakes[: self.MAX_PRIORITIZED_WEAKNESSES]
        ]

        strengths = [
            self._positive_to_card(p)
            for p in sorted(
                report.positive_decisions, key=lambda x: -x.confidence
            )[:2]
        ]

        difficulty_override = (
            competitive_context.rank_group_profile.default_drill_difficulty
            if competitive_context is not None
            else None
        )
        routines = self.generate_personalized_routines(
            report=report,
            top_mistakes=ranked_mistakes[: self.MAX_PRIORITIZED_WEAKNESSES],
            difficulty_override=difficulty_override,
        )

        coach_overview = self._build_coach_overview(
            report=report,
            top_weaknesses=top_three,
            strengths=strengths,
            repeated_codes=repeated_codes,
            competitive_context=competitive_context,
        )

        mech_eval = self._build_category_evaluation(
            label="Mechanical Performance",
            base_summary=report.mechanical_summary,
            score_hint=(
                f"Crosshair {report.skill_scores.crosshair_placement:.0f}/100, "
                f"Duel Mechanics {report.skill_scores.duel_mechanics:.0f}/100."
            ),
            mistakes=[m for m in ranked_mistakes if m.category == "mechanical"],
        )
        tac_eval = self._build_category_evaluation(
            label="Tactical Performance",
            base_summary=report.tactical_summary,
            score_hint=(
                f"Positioning {report.skill_scores.positioning:.0f}/100, "
                f"Utility {report.skill_scores.utility_usage:.0f}/100."
            ),
            mistakes=[
                m
                for m in ranked_mistakes
                if m.category in {"tactical", "positioning", "utility"}
            ],
        )
        dec_eval = self._build_category_evaluation(
            label="Decision-Making (Visible-Info Standard)",
            base_summary=report.economy_summary,
            score_hint=(
                f"Map Awareness {report.skill_scores.map_awareness:.0f}/100, "
                f"Economy {report.skill_scores.economy_management:.0f}/100. "
                "Evaluated strictly on HUD/minimap/audio information available at each moment."
            ),
            mistakes=[
                m for m in ranked_mistakes if m.category in {"awareness", "economy"}
            ],
        )

        cal_summary = ""
        if competitive_context is not None:
            cal_summary = (
                f"Calibrated for {competitive_context.rank_display} "
                f"({competitive_context.rank_group_profile.display_name} · "
                f"{competitive_context.rank_source}, "
                f"{competitive_context.rank_verification_status}). "
                f"{competitive_context.rank_group_profile.explanation_style}"
            )

        return MatchEvaluationSummary(
            coach_overview=coach_overview,
            top_weaknesses=top_three,
            validated_strengths=strengths,
            uncertain_notes=list(report.uncertain_observations),
            mechanical_evaluation=mech_eval,
            tactical_evaluation=tac_eval,
            decision_making_evaluation=dec_eval,
            personalized_routines=routines,
            calibration_summary=cal_summary,
        )

    def generate_personalized_routines(
        self,
        *,
        report: MatchAnalysisReport,
        top_mistakes: list[MistakeEvidence] | None = None,
        difficulty_override: str | None = None,
    ) -> list[TrainingPlanItem]:
        """Generate targeted 7-field practice routines from specific observed weaknesses."""
        candidates = top_mistakes if top_mistakes is not None else report.mistakes[:3]
        routines: list[TrainingPlanItem] = []
        seen_skills: set[str] = set()

        for mistake in candidates:
            tpl = _SPECIFIC_ROUTINES.get(mistake.mistake_code)
            if tpl:
                skill_name = tpl["skill"]
                if skill_name in seen_skills:
                    continue
                seen_skills.add(skill_name)
                pillar = get_knowledge_pillar(tpl["pillar"])
                pillar_ref = f" ({pillar.topic_title})" if pillar else ""
                routines.append(
                    TrainingPlanItem(
                        report_id=report.id,
                        title=f"{skill_name}",
                        category=mistake.category,
                        skill_being_trained=f"{skill_name}{pillar_ref}",
                        reason_for_training=(
                            f"Observed at {int(mistake.timestamp_seconds)}s: {mistake.title}. "
                            f"{mistake.impact_explanation}"
                        )[:390],
                        drill_description=tpl["exercise"],
                        time_allocation=tpl["time"],
                        difficulty=(difficulty_override or tpl["difficulty"]),  # type: ignore[arg-type]
                        expected_learning_objective=tpl["objective"],
                        progress_evaluation=tpl["eval"],
                        target_frequency=f"{tpl['time']} pre-queue",
                    )
                )
            else:
                skill_name = f"{mistake.category.title()} Adjustment: {mistake.title[:60]}"
                if skill_name in seen_skills:
                    continue
                seen_skills.add(skill_name)
                routines.append(
                    TrainingPlanItem(
                        report_id=report.id,
                        title=mistake.title[:150],
                        category=mistake.category,
                        skill_being_trained=skill_name,
                        reason_for_training=(
                            f"Observed at {int(mistake.timestamp_seconds)}s: "
                            f"{mistake.visual_evidence}"
                        )[:390],
                        drill_description=mistake.corrective_action[:590],
                        time_allocation="15 minutes",
                        difficulty=(difficulty_override or "Intermediate"),  # type: ignore[arg-type]
                        expected_learning_objective=(
                            f"Reduce recurrence of {mistake.mistake_code} in similar rounds."
                        ),
                        progress_evaluation=(
                            "Re-check next 2 analyzed VODs for clean execution at similar timings."
                        ),
                        target_frequency="15 minutes daily",
                    )
                )

        if not routines and report.recommendations:
            rec = report.recommendations[0]
            routines.append(
                TrainingPlanItem(
                    report_id=report.id,
                    title=rec.title,
                    category=rec.category,
                    skill_being_trained=f"{rec.category.title()} Fundamentals",
                    reason_for_training=rec.expected_impact[:390],
                    drill_description=rec.drill_or_habit[:590],
                    time_allocation="15 minutes",
                    difficulty="Intermediate",
                    expected_learning_objective=rec.expected_impact[:390],
                    progress_evaluation="Verify consistency across your next 2–3 match reviews.",
                    target_frequency="15 minutes before queue",
                )
            )
        return routines

    @staticmethod
    def _mistake_to_card(
        m: MistakeEvidence,
        *,
        is_repeated: bool,
        rank_group_key: RankGroupKey | None = None,
    ) -> CoachingFindingCard:
        kb = get_mistake_entry(m.mistake_code)
        uncertainty = None
        if m.evidence_source == "uncertain" or m.confidence < 0.65:
            uncertainty = (
                f"Moderate/low visual confidence ({int(m.confidence * 100)}%). "
                "Verify the raw clip around this timestamp before treating it as conclusive."
            )

        default_consideration = (
            f"Using only HUD, minimap, and visible angles at {int(m.timestamp_seconds)}s: "
            f"{m.corrective_action}"
        )
        why_text = m.impact_explanation
        stronger_consideration = default_consideration
        if rank_group_key is not None:
            adapted_why, adapted_consider = adapt_coaching_framing(
                mistake_code=m.mistake_code,
                group_key=rank_group_key,
                default_interpretation=m.impact_explanation,
                default_stronger_consideration=default_consideration,
            )
            why_text = (
                f"{adapted_why} ({m.impact_explanation})"
                if adapted_why not in m.impact_explanation
                else m.impact_explanation
            )
            stronger_consideration = adapted_consider

        practice_text = kb.prescription if kb else m.corrective_action

        return CoachingFindingCard(
            title=m.title,
            is_positive=False,
            category=m.category,
            severity_or_impact=m.severity.upper(),
            what_happened=m.visual_evidence,
            mistake_or_good_decision=f"{m.title} ({m.mistake_code})",
            why_it_mattered=why_text,
            stronger_player_consideration=stronger_consideration,
            what_to_practice=practice_text,
            timestamp_seconds=m.timestamp_seconds,
            confidence=m.confidence,
            evidence_source=m.evidence_source,
            is_repeated_pattern=is_repeated,
            uncertainty_note=uncertainty,
        )

    @staticmethod
    def _positive_to_card(f: StructuredFinding) -> CoachingFindingCard:
        return CoachingFindingCard(
            title=f.observation[:80],
            is_positive=True,
            category=f.category,
            severity_or_impact="STRENGTH",
            what_happened=f.evidence,
            mistake_or_good_decision=f"Good Decision: {f.observation}",
            why_it_mattered=f.why_it_matters,
            stronger_player_consideration=(
                "Strong fundamental choice based on the information visible at that moment."
            ),
            what_to_practice=f.suggested_improvement,
            timestamp_seconds=f.timestamp_seconds,
            confidence=f.confidence,
            evidence_source=f.evidence_source,
            is_repeated_pattern=False,
            uncertainty_note=None,
        )

    @staticmethod
    def _build_coach_overview(
        *,
        report: MatchAnalysisReport,
        top_weaknesses: list[CoachingFindingCard],
        strengths: list[CoachingFindingCard],
        repeated_codes: set[str],
        competitive_context: CompetitiveContextPackage | None = None,
    ) -> str:
        context = (
            f"{report.map_name} on {report.agent_name} ({report.scoreline})"
            if report.map_name != "Unknown" and report.agent_name != "Unknown"
            else "this match recording"
        )
        lines: list[str] = []
        if competitive_context is not None:
            lines.append(
                f"Calibrated for {competitive_context.rank_display} "
                f"({competitive_context.rank_group_profile.display_name}, "
                f"source: {competitive_context.rank_source}; gameplay evidence takes priority "
                "over rank expectations)."
            )
        lines.append(f"Reviewing {context}: {report.executive_summary.strip()}")
        if strengths:
            lines.append(f"Validated positive play: {strengths[0].mistake_or_good_decision}.")
        if top_weaknesses:
            top = top_weaknesses[0]
            habit_note = (
                " (matches a recurring multi-match habit)"
                if top.is_repeated_pattern
                else " (single-match observation; watch for repetition)"
            )
            lines.append(
                f"Primary focus area{habit_note}: {top.title} at {int(top.timestamp_seconds)}s."
            )
        if report.uncertain_observations:
            lines.append(
                f"Note: {len(report.uncertain_observations)} moment(s) had low visual certainty "
                "and are kept separate from confirmed feedback."
            )
        return " ".join(lines)

    @staticmethod
    def _build_category_evaluation(
        *,
        label: str,
        base_summary: str,
        score_hint: str,
        mistakes: list[MistakeEvidence],
    ) -> str:
        count_note = (
            f" {len(mistakes)} specific finding(s) linked here."
            if mistakes
            else " No major mistakes flagged in this category from available footage."
        )
        return f"{label}: {base_summary.strip()} ({score_hint}){count_note}"

    @staticmethod
    def build_spoken_script(report: MatchAnalysisReport, profile: PlayerProfile) -> str:
        """Synthesize a calm, evidence-linked English debrief script under TTS token limits."""
        parts: list[str] = []
        if report.map_name != "Unknown" and report.agent_name != "Unknown":
            parts.append(
                f"Here is your post-match review for {report.map_name} on {report.agent_name}."
            )
        else:
            parts.append("Here is your post-match VALORANT review.")

        parts.append(report.executive_summary.strip())

        if report.positive_decisions:
            pos = report.positive_decisions[0]
            parts.append(f"One decision worth keeping: {pos.observation}.")

        repeated_codes = {
            w.mistake_code for w in profile.recurring_weaknesses if w.occurrences >= 2
        }
        if report.mistakes:
            top = report.mistakes[0]
            prefix = (
                "This connects to a repeated pattern from earlier matches: "
                if top.mistake_code in repeated_codes
                else "The highest-impact adjustment from this match is: "
            )
            parts.append(
                f"{prefix}{top.title} around {int(top.timestamp_seconds)} seconds. "
                f"{top.corrective_action}"
            )

        if report.recommendations:
            rec = report.recommendations[0]
            parts.append(f"Before your next match, practice this: {rec.drill_or_habit}")

        return " ".join(parts)
