"""Acceptance tests for rule-based extract (conflicts) — no Anthropic required."""

from __future__ import annotations

from app.services.ai_writer.contracts import AiWriterFormSnapshot
from app.services.ai_writer.extract import extract_facts
from app.services.ai_writer.listing_code import _prefix_for
from app.services.ai_writer.validator import validate_listing_code


def _form(**overrides) -> AiWriterFormSnapshot:
    base = dict(
        listing_type="rent",
        property_type="Apartment",
        neighborhood="Kimironko",
        district="Gasabo",
        bedrooms=3,
        bathrooms=2,
        price=900,
        currency="USD",
        furnished=False,
        pool=False,
        raw_notes="",
    )
    base.update(overrides)
    return AiWriterFormSnapshot(**base)


def test_furnished_conflict_form_no_notes_yes():
    result = extract_facts(
        _form(furnished=False, raw_notes="Beautiful fully furnished apartment in Kimironko")
    )
    assert result.needs_confirmation
    assert any(c.field == "furnished" for c in result.conflicts)
    # Must not silently set furnished=True
    assert result.facts.furnished is False or any(c.field == "furnished" for c in result.conflicts)


def test_furnished_resolved_by_confirmation():
    result = extract_facts(
        _form(furnished=False, raw_notes="fully furnished"),
        confirmations={"furnished": True},
    )
    assert not any(c.field == "furnished" for c in result.conflicts)
    assert result.facts.furnished is True


def test_price_currency_mismatch_900000_usd_vs_900k():
    result = extract_facts(
        _form(price=900_000, currency="USD", raw_notes="Rent 900k per month near market")
    )
    assert result.needs_confirmation
    assert any(c.field == "price" for c in result.conflicts)


def test_fractional_bathrooms_flagged():
    result = extract_facts(_form(raw_notes="Spacious flat with 2.5 bathrooms and balcony"))
    assert any(c.field == "bathrooms" for c in result.conflicts)
    confirmed = extract_facts(
        _form(raw_notes="Spacious flat with 2.5 bathrooms"),
        confirmations={"bathrooms": 2},
    )
    assert confirmed.facts.bathrooms == 2
    assert not any(c.field == "bathrooms" for c in confirmed.conflicts)


def test_pool_table_keeps_pool_no():
    result = extract_facts(
        _form(pool=False, raw_notes="Living room has a pool table and TV")
    )
    assert result.facts.pool is False
    assert not any(c.field == "pool" and "swimming" in (c.message or "").lower() for c in result.conflicts)

    conflicted = extract_facts(
        _form(pool=True, raw_notes="Nice billiards room for guests")
    )
    assert any(c.field == "pool" for c in conflicted.conflicts)


def test_listing_code_pattern_and_prefix():
    assert validate_listing_code("S22A")
    assert validate_listing_code("N30B")
    prefix = _prefix_for()
    assert prefix[0].isalpha()
    assert prefix[1:].isdigit()


def test_regenerate_picks_different_style_tag():
    from app.services.ai_writer.generate import _pick_style
    from app.services.ai_writer.schema import STYLE_TAGS

    prev = "family_practical"
    nxt = _pick_style(None, prev)
    assert nxt in STYLE_TAGS
    assert nxt != prev
    assert _pick_style("quick_facts", "quick_facts") != "quick_facts"


def test_title_never_keeps_listing_code():
    from app.services.ai_writer.generate import _strip_listing_code_from_title

    assert (
        _strip_listing_code_from_title(
            "4 Bedroom Apartment for Rent in Nyarutarama (D4A)", "D4A"
        )
        == "4 Bedroom Apartment for Rent in Nyarutarama"
    )
    assert "S22A" not in _strip_listing_code_from_title("Furnished House S22A", "S22A")


def test_usd_listing_does_not_flag_source_was_rwf():
    result = extract_facts(_form(price=900, currency="USD", raw_notes="Nice flat $900"))
    assert result.facts.source_was_rwf is False


def test_rwf_form_sets_source_was_rwf_and_converts():
    result = extract_facts(_form(price=1_305_000, currency="RWF", raw_notes="Rent 1.3m RWF"))
    assert result.facts.source_was_rwf is True
    assert result.facts.currency == "USD"
    assert result.facts.price is not None and result.facts.price < 1_305_000


def test_notes_infer_amenities_when_form_blank():
    result = extract_facts(
        _form(
            furnished=None,
            pool=None,
            jacuzzi=None,
            garden=None,
            parking=None,
            balcony=None,
            raw_notes="Fully furnished with balcony, parking, garden and jacuzzi. Swimming pool. Built in 2022. Living area 180 m2.",
        )
    )
    assert result.facts.furnished is True
    assert result.facts.balcony is True
    assert result.facts.parking is True
    assert result.facts.garden is True
    assert result.facts.jacuzzi is True
    assert result.facts.pool is True
    assert result.facts.year_built == 2022
    assert result.facts.living_area_sqm == 180


def test_sanitize_strips_script_tags():
    from app.services.ai_writer.sanitize import sanitize_description_markdown

    dirty = 'Hello <script>alert(1)</script> world [x](javascript:alert(1))'
    clean = sanitize_description_markdown(dirty)
    assert "<script" not in clean.lower()
    assert "javascript:" not in clean.lower()
    assert "Hello" in clean


def test_repair_truncated_json_closes_open_string():
    from app.services.ai_writer.llm_client import _extract_json

    truncated = '{"chosen": {"title": "3 Bedroom Apartment for Rent in Kimironko", "excerpt": "Fully furnished'
    data = _extract_json(truncated)
    assert data["chosen"]["title"].startswith("3 Bedroom")
    assert "excerpt" in data["chosen"]
