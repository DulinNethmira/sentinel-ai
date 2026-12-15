"""Curated VALORANT competitive knowledge base for grounded post-match coaching."""

from __future__ import annotations

from dataclasses import dataclass

from sentinel_ai.persistence.models import AgentRole, MistakeCategory


@dataclass(frozen=True, slots=True)
class AgentInfo:
    """Metadata and tactical responsibilities for a VALORANT agent."""

    name: str
    role: AgentRole
    signature_abilities: tuple[str, ...]
    primary_responsibilities: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MapInfo:
    """Structural and tactical metadata for a VALORANT map."""

    name: str
    sites: tuple[str, ...]
    key_zones: tuple[str, ...]
    tactical_notes: str


@dataclass(frozen=True, slots=True)
class EconomyRule:
    """VALORANT buy-round classification and credit discipline principles."""

    phase: str
    credit_range_hint: str
    recommended_loadout: str
    strategic_rule: str


@dataclass(frozen=True, slots=True)
class HUDRegion:
    """Screen-space semantics of standard VALORANT HUD elements (16:9)."""

    name: str
    screen_region: str
    signals_to_inspect: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MistakeTaxonomyEntry:
    """Canonical mechanical or tactical mistake definition."""

    code: str
    title: str
    category: MistakeCategory
    visual_cues: str
    prescription: str


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

VALORANT_AGENTS: dict[str, AgentInfo] = {
    "jett": AgentInfo(
        "Jett",
        "Duelist",
        ("Updraft", "Tailwind", "Cloudburst", "Blade Storm"),
        ("Create entry space with dash + smoke", "Take aggressive off-angles with escape ready"),
    ),
    "reyna": AgentInfo(
        "Reyna",
        "Duelist",
        ("Leer", "Devour", "Dismiss", "Empress"),
        ("Convert first contact and dismiss safely", "Flash for teammates when taking space"),
    ),
    "raze": AgentInfo(
        "Raze",
        "Duelist",
        ("Boom Bot", "Blast Pack", "Paint Shells", "Showstopper"),
        ("Clear tight corners with nade/bot", "Double-satchel entry onto site with team follow-up"),
    ),
    "phoenix": AgentInfo(
        "Phoenix",
        "Duelist",
        ("Blaze", "Curveball", "Hot Hands", "Run It Back"),
        ("Self-flash tight angles", "Use ult to gather info and force site trades"),
    ),
    "yoru": AgentInfo(
        "Yoru",
        "Duelist",
        ("Fakeout", "Blindside", "Gatecrash", "Dimensional Drift"),
        ("Condition rotations with TP", "Pair pop-flashes with entry timing"),
    ),
    "neon": AgentInfo(
        "Neon",
        "Duelist",
        ("Fast Lane", "Relay Bolt", "High Gear", "Overdrive"),
        (
            "Break crosshair placement with sprint/slide",
            "Stun common anchor positions before scaling",
        ),
    ),
    "iso": AgentInfo(
        "Iso",
        "Duelist",
        ("Contingency", "Undercut", "Double Tap", "Kill Contract"),
        ("Activate shield before isolated peeks", "Use Undercut vulnerable for team executes"),
    ),
    "waylay": AgentInfo(
        "Waylay",
        "Duelist",
        ("Refract", "Light Speed", "Saturate", "Convergent Paths"),
        ("Entry with dash/hinder utility", "Take aggressive space with Refract anchor safety"),
    ),
    "sova": AgentInfo(
        "Sova",
        "Initiator",
        ("Owl Drone", "Shock Bolt", "Recon Bolt", "Hunter's Fury"),
        (
            "Clear choke/backsite with drone or recon before peeking",
            "Save lineups for post-plant or info retakes",
        ),
    ),
    "breach": AgentInfo(
        "Breach",
        "Initiator",
        ("Aftershock", "Flashpoint", "Fault Line", "Rolling Thunder"),
        ("Set up Duelists with stun + flash combos", "Avoid dry-peeking when utility is available"),
    ),
    "skye": AgentInfo(
        "Skye",
        "Initiator",
        ("Regrowth", "Trailblazer", "Guiding Light", "Seekers"),
        (
            "Pop-flash for teammates and call timings",
            "Scout close corners with dog before committing",
        ),
    ),
    "kayo": AgentInfo(
        "KAY/O",
        "Initiator",
        ("FRAG/ment", "FLASH/drive", "ZERO/point", "NULL/cmd"),
        ("Suppress sentinel setups and ops before hit", "Throw pop-flashes behind entry"),
    ),
    "fade": AgentInfo(
        "Fade",
        "Initiator",
        ("Prowler", "Seize", "Haunt", "Nightfall"),
        (
            "Clear close pockets with Prowlers",
            "Throw high Haunts that force defender crosshairs up",
        ),
    ),
    "gekko": AgentInfo(
        "Gekko",
        "Initiator",
        ("Mosh Pit", "Wingman", "Dizzy", "Thrash"),
        (
            "Reclaim Wingman/Dizzy orbs safely",
            "Use Wingman plant only when site control is secured",
        ),
    ),
    "tejo": AgentInfo(
        "Tejo",
        "Initiator",
        ("Stealth Drone", "Special Delivery", "Guided Salvo", "Armageddon"),
        ("Flush entrenched defenders from cubbies", "Support site hits with Salvo timing"),
    ),
    "brimstone": AgentInfo(
        "Brimstone",
        "Controller",
        ("Stim Beacon", "Incendiary", "Sky Smoke", "Orbital Strike"),
        ("Drop flush smokes before entry", "Preserve molly/ult for post-plant stall"),
    ),
    "omen": AgentInfo(
        "Omen",
        "Controller",
        ("Shrouded Step", "Paranoia", "Dark Cover", "From the Shadows"),
        (
            "Time rechargeable smokes for execute and retake",
            "Throw Paranoia through walls to enable swings",
        ),
    ),
    "viper": AgentInfo(
        "Viper",
        "Controller",
        ("Snake Bite", "Poison Cloud", "Toxic Screen", "Viper's Pit"),
        ("Manage fuel gauge and call wall drops", "Lurk or anchor efficiently with orb + decay"),
    ),
    "astra": AgentInfo(
        "Astra",
        "Controller",
        ("Gravity Well", "Nova Pulse", "Nebula", "Cosmic Divide"),
        (
            "Place stars early for global map presence",
            "Recall stars for fake pressure or fast retakes",
        ),
    ),
    "harbor": AgentInfo(
        "Harbor",
        "Controller",
        ("Cascade", "Cove", "High Tide", "Reckoning"),
        (
            "Slice sightlines for safe scaling",
            "Use Cove selectively for spike plant/defuse protection",
        ),
    ),
    "clove": AgentInfo(
        "Clove",
        "Controller",
        ("Pick-Me-Up", "Meddle", "Ruse", "Not Dead Yet"),
        (
            "Drop smokes even after death to support team",
            "Play aggressively around trades when ult is online",
        ),
    ),
    "sage": AgentInfo(
        "Sage",
        "Sentinel",
        ("Barrier Orb", "Slow Orb", "Healing Orb", "Resurrection"),
        ("Delay fast hits with slows", "Wall off choke points or plant angles cleanly"),
    ),
    "cypher": AgentInfo(
        "Cypher",
        "Sentinel",
        ("Trapwire", "Cyber Cage", "Spycam", "Neural Theft"),
        (
            "Vary tripwire placements to prevent pre-fires",
            "Use cam for passive info without exposing body",
        ),
    ),
    "killjoy": AgentInfo(
        "Killjoy",
        "Sentinel",
        ("Nanoswarm", "Alarmbot", "Turret", "Lockdown"),
        (
            "Stay within turret/bot activation radius",
            "Pair swarm + bot setups on default plant/chokes",
        ),
    ),
    "chamber": AgentInfo(
        "Chamber",
        "Sentinel",
        ("Trademark", "Headhunter", "Rendezvous", "Tour De Force"),
        (
            "Hold off-angles only with active TP anchor",
            "Play disciplined economy around Headhunter",
        ),
    ),
    "deadlock": AgentInfo(
        "Deadlock",
        "Sentinel",
        ("GravNet", "Sonic Sensor", "Barrier Mesh", "Annihilation"),
        (
            "Place Sonic Sensors at sound-trigger chokes",
            "Punish GravNet catches with fast swings or utility",
        ),
    ),
    "vyse": AgentInfo(
        "Vyse",
        "Sentinel",
        ("Razorvine", "Shear", "Arc Rose", "Steel Garden"),
        ("Isolate entries with Shear wall trap", "Place Arc Rose for non-line-of-sight info/flash"),
    ),
}


# ---------------------------------------------------------------------------
# Maps
# ---------------------------------------------------------------------------

VALORANT_MAPS: dict[str, MapInfo] = {
    "ascent": MapInfo(
        "Ascent",
        ("A", "B"),
        ("A Main", "A Tree", "A Heaven", "Mid Top", "Market", "B Main", "B Lane"),
        "Mid control dictates fast splits into A Tree or B Market.",
    ),
    "bind": MapInfo(
        "Bind",
        ("A", "B"),
        ("A Short", "A Bath/Showers", "A Lamps", "B Long", "Hookah", "Teleporters"),
        "No Mid lane; fast teleporter rotations punish over-commitments.",
    ),
    "haven": MapInfo(
        "Haven",
        ("A", "B", "C"),
        ("A Long", "A Short", "Mid Window", "B Site", "Garage", "C Long"),
        "Three bomb sites stretch defenders; early info and fast lurk discipline matter.",
    ),
    "split": MapInfo(
        "Split",
        ("A", "B"),
        ("A Ramp", "A Heaven", "Mid Mail", "Vents", "B Heaven", "B Main"),
        "High-ground Heaven control on A and B is critical to hold or retake.",
    ),
    "icebox": MapInfo(
        "Icebox",
        ("A", "B"),
        ("A Pipes", "A Belt", "Mid Boiler", "Mid Kitchen", "B Green", "B Yellow"),
        "Vertical angles and tight plant spots require Sage/Harbor/smoke protection.",
    ),
    "breeze": MapInfo(
        "Breeze",
        ("A", "B"),
        ("A Cave", "A Shop", "Mid Pillar", "Mid Doors", "B Elbow", "B Main"),
        "Long-range rifle/Operator sightlines punish wide dry peeks without flashes/smokes.",
    ),
    "fracture": MapInfo(
        "Fracture",
        ("A", "B"),
        ("A Main", "A Dish", "A Drop", "B Main", "B Arcade", "Ziplines"),
        "Dual-pinch map design; defenders must contest space or coordinate crossfires.",
    ),
    "pearl": MapInfo(
        "Pearl",
        ("A", "B"),
        ("A Main", "A Art", "Mid Plaza", "Mid Link", "B Ramp", "B Long"),
        "Post-plant B Long spam and Mid Art split timings define round wins.",
    ),
    "lotus": MapInfo(
        "Lotus",
        ("A", "B", "C"),
        ("A Rubble", "A Tree", "B Main", "C Mound", "C Waterfall", "Rotating Doors"),
        "Three sites with breakable/rotating doors reward early A Rubble control.",
    ),
    "sunset": MapInfo(
        "Sunset",
        ("A", "B"),
        ("A Elbow", "A Main", "Mid Tiles", "Mid Courtyard", "B Market", "B Main"),
        "Mid Courtyard control opens Market splits into B and rear flanks on A.",
    ),
    "abyss": MapInfo(
        "Abyss",
        ("A", "B"),
        ("A Main", "A Bridge", "Mid Catwalk", "Mid Library", "B Main", "B Tower"),
        "Lethal fall hazards and long sightlines demand careful movement and jump-peeks.",
    ),
    "corrode": MapInfo(
        "Corrode",
        ("A", "B"),
        ("A Main", "A Elbow", "Mid", "B Main", "B Link"),
        "Layered mid connectors reward disciplined spacing and utility trades.",
    ),
}


# ---------------------------------------------------------------------------
# Economy & HUD
# ---------------------------------------------------------------------------

ECONOMY_RULES: tuple[EconomyRule, ...] = (
    EconomyRule(
        "Pistol Round",
        "800 credits",
        "Classic + Ghost/Frenzy + utility or light shield",
        "Avoid buying zero utility; prioritize team win condition.",
    ),
    EconomyRule(
        "Anti-Eco (Post-Pistol Win)",
        "3,000–3,900 credits",
        "Spectre/Bulldog/Marshal + Heavy or Light Shield",
        "Do not drop rifles into close-range enemy ecos without support; clear corners with util.",
    ),
    EconomyRule(
        "Full Eco / Save",
        "< 3,400 credits (target next round 3,900+)",
        "Classic/Sheriff/Shorty only as needed",
        "Preserve minimum credits for next-round rifle + full shield + utility.",
    ),
    EconomyRule(
        "Half-Buy / Force",
        "2,400–3,800 credits",
        "Sheriff/Spectre/Guardian + Light Shield",
        "Only force when team agrees; synchronize next-round buy minimums.",
    ),
    EconomyRule(
        "Full Buy",
        ">= 3,900 credits",
        "Vandal/Phantom/Operator + Heavy Shield + full utility",
        "Wait for team buy alignment; avoid solo hero-buying when 4 teammates are saving.",
    ),
)

HUD_LAYOUT: tuple[HUDRegion, ...] = (
    HUDRegion(
        "Minimap",
        "Top-left",
        (
            "Teammate positions & facing cones",
            "Spotted enemy question marks/icons",
            "Spike carrier & dropped spike icon",
            "Smoke/utility circles",
        ),
    ),
    HUDRegion(
        "Match Header",
        "Top-center",
        (
            "Round timer",
            "Alive agent portraits & ultimate pips",
            "Round scoreline & spike planted pulse",
        ),
    ),
    HUDRegion(
        "Killfeed",
        "Top-right",
        (
            "Weapon used in kills",
            "Headshot vs bodyshot kills",
            "Trade timing and man-advantage swings",
        ),
    ),
    HUDRegion(
        "Player Vitals & Abilities",
        "Bottom-center",
        ("HP & Armor values", "Remaining ability charges", "Ultimate charge progress"),
    ),
    HUDRegion(
        "Weapon & Ammo",
        "Bottom-right",
        (
            "Equipped weapon",
            "Magazine ammo count / premature reload exposure",
            "Credit balance during buy phase",
        ),
    ),
)


# ---------------------------------------------------------------------------
# Standardized Mistake Taxonomy
# ---------------------------------------------------------------------------

MISTAKE_TAXONOMY: dict[str, MistakeTaxonomyEntry] = {
    "MECH_CROSSHAIR_LOW": MistakeTaxonomyEntry(
        "MECH_CROSSHAIR_LOW",
        "Low / Floor-Aiming Crosshair Placement",
        "mechanical",
        (
            "Crosshair rests below head height or drifts toward ground while "
            "clearing angles or rotating."
        ),
        (
            "Pre-aim head-level elevation markers (boxes, wall trim, teammate "
            "head height) before swinging."
        ),
    ),
    "MECH_MOVEMENT_ERROR": MistakeTaxonomyEntry(
        "MECH_MOVEMENT_ERROR",
        "Shooting Before Counter-Strafe / Stop",
        "mechanical",
        (
            "Firing bursts while velocity has not settled, causing visible "
            "bullet spread / movement inaccuracy."
        ),
        (
            "Practice deadzone / full-stop timing before first bullet; shoot "
            "2-3 bullet bursts then strafe."
        ),
    ),
    "MECH_CROUCH_SPRAY": MistakeTaxonomyEntry(
        "MECH_CROUCH_SPRAY",
        "Instant Crouch-Spray Commitment",
        "mechanical",
        (
            "Immediate crouch + full-auto spray on first contact at medium/long "
            "range against multiple threats."
        ),
        (
            "Tap/burst-strafe at range; reserve crouching for close-quarters "
            "spray transfers or duel micro-adjustments."
        ),
    ),
    "MECH_WIDE_EXPOSE": MistakeTaxonomyEntry(
        "MECH_WIDE_EXPOSE",
        "Over-Peeking / Multi-Angle Exposure",
        "mechanical",
        (
            "Swinging past cover so two or more un-cleared enemy angles have "
            "line of sight simultaneously."
        ),
        "Slice corners one angle at a time (A/D micro-peeks) using cover to isolate 1v1s.",
    ),
    "TAC_DRY_PEEK": MistakeTaxonomyEntry(
        "TAC_DRY_PEEK",
        "Dry-Peeking With Unused Utility",
        "utility",
        (
            "HUD shows flash/recon/smoke charges available while player peeks "
            "a contested choke or Operator angle dry."
        ),
        "Spend recon, flash, or smoke utility to displace/blind defenders before swinging.",
    ),
    "TAC_NO_TRADE_SPACING": MistakeTaxonomyEntry(
        "TAC_NO_TRADE_SPACING",
        "Poor Trade Spacing / Baiting",
        "tactical",
        (
            "Minimap shows large gap behind entry teammate or solo "
            "over-extension where no teammate can trade."
        ),
        (
            "Maintain 1-2 second trade distance behind entry or wait for "
            "teammate contact before committing."
        ),
    ),
    "TAC_OVERPEEK_ADVANTAGE": MistakeTaxonomyEntry(
        "TAC_OVERPEEK_ADVANTAGE",
        "Over-Peeking With Man or Post-Plant Advantage",
        "positioning",
        (
            "Top HUD shows man advantage or planted spike, yet player swings "
            "aggressively and dies untraded."
        ),
        (
            "Play passive crossfires, hide until spike tap, or jiggle-peek "
            "only for non-committal info."
        ),
    ),
    "TAC_PANIC_RELOAD": MistakeTaxonomyEntry(
        "TAC_PANIC_RELOAD",
        "Exposed / Premature Reload",
        "mechanical",
        (
            "Ammo count is > 10 bullets when player reloads in an uncleared "
            "area, getting caught mid-animation."
        ),
        (
            "Only reload behind hard cover after clearing immediate threat "
            "angles; 10+ rifle bullets suffice for 2 kills."
        ),
    ),
    "TAC_MINIMAP_BLINDNESS": MistakeTaxonomyEntry(
        "TAC_MINIMAP_BLINDNESS",
        "Missed Minimap / Flank / Spike Cue",
        "awareness",
        "Minimap reveals enemy ping, dropped spike, or teammate death angle ignored by player.",
        "Habitually glance at minimap after every cleared angle or killfeed event.",
    ),
    "ECON_DESYNC_BUY": MistakeTaxonomyEntry(
        "ECON_DESYNC_BUY",
        "Team Economy Desync / Unnecessary Force",
        "economy",
        (
            "Buy-phase HUD shows team saving (<2000) while player buys "
            "rifle/no-armor or breaks next-round full buy."
        ),
        (
            "Align buys with team minimum credits for the upcoming round; "
            "preserve 3,900+ for full-buy rounds."
        ),
    ),
}


def get_agent(name: str) -> AgentInfo | None:
    """Look up an agent case-insensitively by name."""
    return VALORANT_AGENTS.get(name.strip().lower())


def get_map(name: str) -> MapInfo | None:
    """Look up a map case-insensitively by name."""
    return VALORANT_MAPS.get(name.strip().lower())


def get_mistake_entry(code: str) -> MistakeTaxonomyEntry | None:
    """Look up a standardized mistake taxonomy entry by code."""
    return MISTAKE_TAXONOMY.get(code.strip().upper())


def build_knowledge_context_summary() -> str:
    """Build a compact domain reference prompt block for Gemini post-match analysis."""
    taxonomy_lines = [
        f"- {entry.code} ({entry.category}): {entry.title} — Visual cue: {entry.visual_cues}"
        for entry in MISTAKE_TAXONOMY.values()
    ]
    hud_lines = [
        f"- {region.name} ({region.screen_region}): {', '.join(region.signals_to_inspect)}"
        for region in HUD_LAYOUT
    ]
    econ_lines = [
        f"- {rule.phase} ({rule.credit_range_hint}): {rule.strategic_rule}"
        for rule in ECONOMY_RULES
    ]
    return "\n".join(
        [
            "### VALORANT HUD Inspection Regions",
            *hud_lines,
            "",
            "### VALORANT Economy Principles",
            *econ_lines,
            "",
            "### Standardized Mistake Taxonomy Codes",
            *taxonomy_lines,
        ]
    )
