"""Tests for the curated VALORANT knowledge base."""

from __future__ import annotations

from sentinel_ai.knowledge import (
    MISTAKE_TAXONOMY,
    VALORANT_AGENTS,
    VALORANT_MAPS,
    build_knowledge_context_summary,
    get_agent,
    get_map,
    get_mistake_entry,
)


def test_agent_and_map_lookups() -> None:
    omen = get_agent("  Omen ")
    assert omen is not None
    assert omen.role == "Controller"
    assert "Paranoia" in omen.signature_abilities

    ascent = get_map("ASCENT")
    assert ascent is not None
    assert ascent.sites == ("A", "B")

    assert len(VALORANT_AGENTS) >= 25
    assert len(VALORANT_MAPS) >= 10


def test_mistake_taxonomy_and_prompt_summary() -> None:
    dry_peek = get_mistake_entry("tac_dry_peek")
    assert dry_peek is not None
    assert dry_peek.category == "utility"
    assert len(MISTAKE_TAXONOMY) >= 8

    summary = build_knowledge_context_summary()
    assert "VALORANT HUD Inspection Regions" in summary
    assert "TAC_DRY_PEEK" in summary
    assert "ECON_DESYNC_BUY" in summary
