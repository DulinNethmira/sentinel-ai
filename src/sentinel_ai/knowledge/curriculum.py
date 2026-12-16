"""Expandable 20-pillar competitive VALORANT coaching curriculum and fundamentals."""

from __future__ import annotations

from dataclasses import dataclass

_BUILTIN_SOURCE = (
    "SENTINEL AI Curated Competitive Fundamentals "
    "(Riot Games VALORANT Tactical Mechanics & Economy Specification)"
)
_BUILTIN_UPDATED = "2026-12-16"


@dataclass(frozen=True, slots=True)
class KnowledgePillar:
    """Structured competitive coaching reference pillar with provenance."""

    topic_key: str
    topic_title: str
    summary: str
    key_principles: tuple[str, ...]
    common_errors: tuple[str, ...]
    practice_cues: tuple[str, ...]
    source: str = _BUILTIN_SOURCE
    updated_at: str = _BUILTIN_UPDATED


COACHING_KNOWLEDGE_PILLARS: tuple[KnowledgePillar, ...] = (
    KnowledgePillar(
        topic_key="aim_fundamentals",
        topic_title="1. Aim Fundamentals",
        summary=(
            "Controlled first-shot accuracy, micro-adjustment discipline, and recoil reset "
            "management across engagement ranges."
        ),
        key_principles=(
            "Prioritize clean first-bullet accuracy before firing follow-up shots.",
            "Match firing cadence to range: tap beyond 25m, controlled bursts mid-range.",
            "Keep mouse grip tension relaxed so micro-flicks stay repeatable under pressure.",
        ),
        common_errors=(
            "Committing to full-auto sprays beyond 20m where reset timing wins duels.",
            "Rushing first shot before crosshair settles on target.",
        ),
        practice_cues=(
            "In The Range, eliminate 50 bots with deliberate headshots before queuing.",
            "Track burst-reset rhythm: 2 bullets -> short strafe -> 2 bullets.",
        ),
    ),
    KnowledgePillar(
        topic_key="crosshair_placement",
        topic_title="2. Crosshair Placement",
        summary=(
            "Pre-aiming enemy head elevation and holding realistic peek offsets to minimize "
            "corrective flick distance."
        ),
        key_principles=(
            "Keep crosshair at head level relative to elevation changes, boxes, and ramps.",
            "Hold wider off the corner for wide swings; tighter when holding jiggle peeks.",
            "Track wall edges smoothly while clearing angles instead of drifting toward the floor.",
        ),
        common_errors=(
            "Resting crosshair at chest or floor height while rotating or clearing.",
            "Hugging wall edges too tightly, forcing late reaction flicks on wide swings.",
        ),
        practice_cues=(
            "Use teammate head level and map wall trim as constant elevation anchors.",
            "Run Sheriff-only Deathmatch focusing strictly on pre-aim height without spraying.",
        ),
    ),
    KnowledgePillar(
        topic_key="movement_mechanics",
        topic_title="3. Movement Mechanics",
        summary=(
            "Deliberate directional input, silent pathing, and velocity control during clears "
            "and gunfights."
        ),
        key_principles=(
            "Move perpendicular to the angle being cleared rather than diagonal W+A/D peeking.",
            "Preserve walk discipline around sound-cue radii unless tempo demands a fast hit.",
            "Reset momentum cleanly between bursts to remain elusive without sacrificing accuracy.",
        ),
        common_errors=(
            "Holding W while peeking corners, giving defenders easy horizontal tracking.",
            "Running loudly into flank timings without checking minimap sound rings.",
        ),
        practice_cues=(
            "Practice pure A/D horizontal angle clears around boxes in custom servers.",
        ),
    ),
    KnowledgePillar(
        topic_key="peeking_techniques",
        topic_title="4. Peeking Techniques",
        summary=(
            "Selecting the right peek—angle slicing, jiggle info peek, jump spot, or wide swing—"
            "for the tactical context."
        ),
        key_principles=(
            "Slice common defensive setups one angle at a time using cover.",
            "Use non-committal jiggle or jump peeks to bait Operator shots and gather info.",
            "Use wide swings selectively when trading a teammate or breaking tight holds.",
        ),
        common_errors=(
            "Over-exposing past cover into two or more un-cleared angles at once.",
            "Wide-swinging an angle dry when a jiggle peek would confirm defender presence safely.",
        ),
        practice_cues=(
            "Clear site chokes step-by-step from outside cover before stepping into open lanes.",
        ),
    ),
    KnowledgePillar(
        topic_key="counter_strafing",
        topic_title="5. Counter-Strafing & Movement Accuracy",
        summary=(
            "Stopping horizontal velocity cleanly before firing so first-shot spread stays low."
        ),
        key_principles=(
            "Release movement key or tap opposite direction before clicking to settle accuracy.",
            "Use the brief deadzone window between A and D transitions for crisp 1–2 bursts.",
            "Check the shooting error graph in practice to verify clean velocity timing.",
        ),
        common_errors=(
            "Clicking while still accelerating out of a swing, causing visible bullet spread.",
            "Crouch-locking immediately on first contact before confirming target alignment.",
        ),
        practice_cues=(
            "Practice 2-bullet strafe-burst-strafe rhythms on strafing bots for 10 minutes.",
        ),
    ),
    KnowledgePillar(
        topic_key="duel_taking",
        topic_title="6. Duel-Taking",
        summary=(
            "Structuring 1v1 engagements with utility, cover, and weapon advantages rather than "
            "taking raw 50/50 coin-flips."
        ),
        key_principles=(
            "Ask whether a duel is necessary given current man-count, spike state, and timer.",
            "Stack an advantage (flash, stun, off-angle, crossfire, or range) before fighting.",
            "Respect weapon effective range: avoid long-range dry fights with SMGs/shotguns.",
        ),
        common_errors=(
            "Taking ego 50/50 mid-round peeks when holding a man advantage or planted spike.",
            "Re-peeking the exact same angle immediately after losing a trade or getting tagged.",
        ),
        practice_cues=(
            "After every first-bullet miss or tag, reposition behind cover before re-engaging.",
        ),
    ),
    KnowledgePillar(
        topic_key="positioning",
        topic_title="7. Positioning",
        summary=(
            "Using hard cover, off-angles, and escape routes to maximize survival and trades."
        ),
        key_principles=(
            "Play from positions with an immediate fall-back route unless anchored in a crossfire.",
            "Avoid standing exposed in open space without a smoke, wall, or teammate cover.",
            "Vary defensive angles across rounds so attackers cannot pre-fire your spot.",
        ),
        common_errors=(
            "Abandoning strong cover to chase kills during post-plant or advantage rounds.",
            "Playing one-and-done corners repeatedly without movement or escape utility.",
        ),
        practice_cues=(
            "Check your escape path before round barriers drop on defense.",
        ),
    ),
    KnowledgePillar(
        topic_key="map_control",
        topic_title="8. Map Control",
        summary=(
            "Contesting and holding neutral zones (Mid, A Main, Hookah) to deny enemy info and "
            "create rotation options."
        ),
        key_principles=(
            "Default early utility to claim or deny key chokes rather than conceding free space.",
            "Punish defender aggression by holding passive watch on contested lanes.",
            "Read minimap gaps: empty sectors without info indicate potential lurks or stacks.",
        ),
        common_errors=(
            "Sitting passively outside a main barrier for 40 seconds without taking info or space.",
            "Leaving Mid completely unwatched on maps where Mid splits bypass site anchors.",
        ),
        practice_cues=(
            "Review minimap spacing during early-round defaults to spot uncontested lanes.",
        ),
    ),
    KnowledgePillar(
        topic_key="attack_strategies",
        topic_title="9. Attack Strategies",
        summary=(
            "Layering defaults, fakes, split executes, and post-plant setups with crisp timing."
        ),
        key_principles=(
            "Bait defensive utility during defaults before committing all smokes and flashes.",
            "Hit sites from two angles (splits) whenever Mid/connector control is secured.",
            "Clear close plant pockets before initiating spike plant and set immediate crossfires.",
        ),
        common_errors=(
            "Five-man rushing a stacked choke through defensive smokes without initiator info.",
            "Planting spike in the open while teammates are still trapped behind choke utility.",
        ),
        practice_cues=(
            "Coordinate smoke drop, initiator flash/recon, and Duelist entry within 2 seconds.",
        ),
    ),
    KnowledgePillar(
        topic_key="defensive_strategies",
        topic_title="10. Defensive Strategies",
        summary=(
            "Holding sites via crossfires, stall utility, info reclears, and disciplined retakes."
        ),
        key_principles=(
            "Anchor sites to stall and survive for teammates rather than dying for 1-for-0.",
            "Pair passive Sentinel info with aggressive Controller/Initiator retake support.",
            "Play off contact or utility cues in 2-player setups so neither dies untraded.",
        ),
        common_errors=(
            "Over-peeking main chokes alone at round start without escape utility.",
            "Retaking a planted site piecemeal before teammates arrive with utility.",
        ),
        practice_cues=(
            "When outnumbered on anchor, fall back to a safe retake angle and ping spike/choke.",
        ),
    ),
    KnowledgePillar(
        topic_key="rotations",
        topic_title="11. Rotations",
        summary=(
            "Reading audio, minimap presence, and spike sightings to rotate on time."
        ),
        key_principles=(
            "Distinguish noise/lurk probes from committed executes (smokes, multiple agents).",
            "Maintain anchor discipline on the weak side until spike or 3+ players are confirmed.",
            "Rotate decisively on attack after hitting a stacked site before defenders flank.",
        ),
        common_errors=(
            "Abandoning a site on a single footstep or throw, leaving it free for lurkers.",
            "Rotating slowly through cleared space while teammates are already fighting retake.",
        ),
        practice_cues=(
            "Glance at the minimap whenever teammates spot enemies or drop utility across the map.",
        ),
    ),
    KnowledgePillar(
        topic_key="trading",
        topic_title="12. Trading",
        summary=(
            "Maintaining 1–2 second follow-up spacing so any teammate death converts into an "
            "even or winning trade."
        ),
        key_principles=(
            "Swing off teammate contact rather than waiting behind cover until the duel finishes.",
            "Set double-swing angles on defense retakes to overwhelm isolated post-plant holders.",
            "Avoid crowding the exact same pixel where one spray or collateral hits both players.",
        ),
        common_errors=(
            "Baiting entry players from too far back to see or shoot the enemy who killed them.",
            "Lining up directly behind a teammate in tight corridors.",
        ),
        practice_cues=(
            "Stay within immediate swing range of your entry partner during site hits and retakes.",
        ),
    ),
    KnowledgePillar(
        topic_key="utility_management",
        topic_title="13. Utility Management",
        summary=(
            "Spending abilities purposefully for space, info, or stall instead of dying with "
            "full charges or wasting them."
        ),
        key_principles=(
            "Check your ability bar before taking contested mid-round duels.",
            "Save stall/post-plant utility (mollies, slows, smokes) for spike defense.",
            "Track enemy ultimates on the top HUD to anticipate executes or retakes.",
        ),
        common_errors=(
            "Dry-peeking contested angles with flashes, stuns, or smokes still unused.",
            "Dumping all defensive stall utility at barrier drop before attackers commit.",
        ),
        practice_cues=(
            "Before mid-round swings, ask: 'Can an ability turn this 50/50 into 70/30?'",
        ),
    ),
    KnowledgePillar(
        topic_key="agent_specific_strategies",
        topic_title="14. Agent-Specific Strategies",
        summary=(
            "Fulfilling your agent's role identity—Duelist space, Initiator info/setup, "
            "Controller vision denial, or Sentinel flank/anchor."
        ),
        key_principles=(
            "Duelists create space and draw crosshairs; Controllers survive for layered smokes.",
            "Initiators clear close pockets and combo flashes/recons with entry timing.",
            "Sentinels protect flanks, anchor weak sites, and force utility on traps.",
        ),
        common_errors=(
            "Controllers dying first on dry lurks before throwing site or retake smokes.",
            "Initiators withholding recon/drone until after Duelists have already died entrying.",
        ),
        practice_cues=(
            "Measure success by role execution (space, info, chokes smoked), not KDA alone.",
        ),
    ),
    KnowledgePillar(
        topic_key="economy_management",
        topic_title="15. Economy Management",
        summary=(
            "Synchronizing team buys, saves, bonuses, and ultimate economy across each half."
        ),
        key_principles=(
            "Check team next-round minimum credits in the buy-phase HUD before purchasing.",
            "Preserve 3,900+ credits on saves to guarantee rifles, heavy armor, and utility.",
            "Play anti-eco and bonus rounds with disciplined spacing to avoid donating rifles.",
        ),
        common_errors=(
            "Solo force-buying Sheriff/Spectre while four teammates save, breaking alignment.",
            "Over-peeking with rifles into enemy eco pistols at close range.",
        ),
        practice_cues=(
            "Match the lowest-credit buy plan of the majority of your team during buy phase.",
        ),
    ),
    KnowledgePillar(
        topic_key="team_coordination",
        topic_title="16. Team Coordination",
        summary=(
            "Aligning timings, concise callouts, crossfires, and post-plant spacing with teammates."
        ),
        key_principles=(
            "Give concise factual comms (agent, location, count, damage) instead of clutter.",
            "Play off teammate positioning visible on the minimap even in low-comm ranked games.",
            "Synchronize retake timing so smokes, flashes, and swings land together.",
        ),
        common_errors=(
            "Pushing solo across the map while teammates are still grouping or buying late.",
            "Letting teammates retake 1-by-1 instead of holding 3 seconds to swing together.",
        ),
        practice_cues=(
            "Check teammate arrows on the minimap before initiating any execute or retake.",
        ),
    ),
    KnowledgePillar(
        topic_key="clutch_situations",
        topic_title="17. Clutch Situations",
        summary=(
            "Converting 1vX scenarios by isolating sequential 1v1s, managing spike timer math, and "
            "preserving HP."
        ),
        key_principles=(
            "Break 1v2/1v3 angles into isolated 1v1 duels using smokes, walls, or cover.",
            "Respect the 7-second defuse clock (3.5s half) and force predictable taps.",
            "After getting a kill in a clutch, expect immediate trade pressure and reposition.",
        ),
        common_errors=(
            "Reloading unnecessarily or over-peeking into a crossfire of multiple opponents.",
            "Faking or sticking defuse without accounting for remaining round seconds.",
        ),
        practice_cues=(
            "In 1vX, isolate the closest threat first while blocking line of sight to others.",
        ),
    ),
    KnowledgePillar(
        topic_key="competitive_decision_making",
        topic_title="18. Competitive Decision-Making",
        summary=(
            "Evaluating risk vs reward strictly from information visible and audible at that "
            "moment—never hindsight."
        ),
        key_principles=(
            "Assess plays from timer, man-count, spike state, and minimap cues available then.",
            "Prioritize high-percentage round-win plays over low-percentage highlight hunting.",
            "Avoid repeating a failed peek or setup without adjusting timing or utility.",
        ),
        common_errors=(
            "Chasing exit frags or solo duels when saving or playing time secures better odds.",
            "Repeating the exact same opening peek after getting countered twice.",
        ),
        practice_cues=(
            "Review deaths by asking: 'With what I knew then, did I need to take this fight?'",
        ),
    ),
    KnowledgePillar(
        topic_key="pro_level_fundamentals",
        topic_title="19. Pro-Level Fundamentals",
        summary=(
            "Disciplined fundamentals: zero wasted movement, purposeful utility combos, clean "
            "trade spacing, and strict round-win-condition focus."
        ),
        key_principles=(
            "Every action serves a clear purpose: gain info, claim space, deny utility, or trade.",
            "Play to the round win condition (spike clock on post-plant, man-count preservation).",
            "Maintain consistent pre-aim, comms, and economy habits regardless of scoreboard lead.",
        ),
        common_errors=(
            "Throwing away 5v3 rounds through uncoordinated ego peeks and careless spacing.",
            "Playing passively when behind instead of taking calculated info plays.",
        ),
        practice_cues=(
            "Focus on 1–2 repeatable fundamental habits per match rather than flashy low-odds "
            "plays.",
        ),
    ),
    KnowledgePillar(
        topic_key="mental_discipline",
        topic_title="20. Mental Discipline & Consistency",
        summary=(
            "Maintaining emotional composure, reset routines between rounds, and objective "
            "self-review across winning and losing streaks."
        ),
        key_principles=(
            "Reset mentally after lost clutches—focus purely on the next round's buy and plan.",
            "Evaluate performance by process quality (crosshair, spacing, utility), not RNG.",
            "End ranked sessions or take short breaks when tilt degrades peeking patience.",
        ),
        common_errors=(
            "Tilting into repetitive dry-peeks or solo hero-buys after losing consecutive rounds.",
            "Changing mouse sensitivity or crosshair mid-match after two missed shots.",
        ),
        practice_cues=(
            "Use buy phase as a 5-second mental reset: check credits, teammates, and opening goal.",
        ),
    ),
)

PILLARS_BY_KEY: dict[str, KnowledgePillar] = {
    p.topic_key: p for p in COACHING_KNOWLEDGE_PILLARS
}


def get_knowledge_pillar(topic_key: str) -> KnowledgePillar | None:
    """Look up one of the 20 competitive coaching curriculum pillars by key."""
    return PILLARS_BY_KEY.get(topic_key.strip().lower())


def search_knowledge_pillars(query: str, limit: int = 4) -> list[KnowledgePillar]:
    """Return matching curriculum pillars ranked by keyword overlap."""
    tokens = [t.lower() for t in query.split() if len(t) > 2]
    if not tokens:
        return list(COACHING_KNOWLEDGE_PILLARS[:limit])
    scored: list[tuple[int, KnowledgePillar]] = []
    for pillar in COACHING_KNOWLEDGE_PILLARS:
        haystack = " ".join(
            [
                pillar.topic_title,
                pillar.summary,
                *pillar.key_principles,
                *pillar.common_errors,
                *pillar.practice_cues,
            ]
        ).lower()
        hits = sum(1 for tok in tokens if tok in haystack)
        if hits > 0:
            scored.append((hits, pillar))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pillar for _, pillar in scored[:limit]]
