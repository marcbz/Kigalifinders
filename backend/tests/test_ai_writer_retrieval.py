"""Unit tests for AI writer retrieval helpers (allowlist + ranking + URL extract)."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from app.services.ai_writer.retrieval import (
    _pick_rentals_category,
    _pick_research_page,
    _score_property,
    extract_internal_urls_from_html_or_markdown,
    normalize_allowlist_url,
    property_public_path,
)
from app.services.ai_writer.validator import validate_chosen_content
from app.services.ai_writer.schema import AiWriterChosen, AiWriterFactSheet


def test_normalize_allowlist_url():
    assert normalize_allowlist_url("/rentals/kimironko/") == "/rentals/kimironko"
    assert normalize_allowlist_url("https://Kigalirent.com/rentals/kimironko/") == (
        "https://kigalirent.com/rentals/kimironko"
    )


def test_score_prefers_same_neighborhood_and_type():
    hood = uuid4()
    ptype = uuid4()
    prop = SimpleNamespace(
        neighborhood_id=hood,
        bedrooms=3,
        property_type_id=ptype,
        property_type=SimpleNamespace(name="Apartment"),
    )
    score, reason = _score_property(
        prop,
        neighborhood_id=hood,
        bedrooms=3,
        property_type_id=ptype,
        property_type_name="Apartment",
    )
    assert score >= 50 + 20 + 25
    assert "same neighborhood" in reason


def test_pick_rentals_and_research():
    rentals = [
        "https://kigalirent.com/rentals/gacuriro",
        "https://kigalirent.com/rentals/kimironko",
        "https://kigalirent.com/rentals/kigali/apartments",
    ]
    picked = _pick_rentals_category(rentals, neighborhood="Kimironko", property_type="Apartment")
    assert picked is not None
    assert "kimironko" in picked.url.lower()
    assert picked.kind == "rentals"

    research = [
        "https://kigalirent.com/research/kigali-rental-market",
        "https://kigalirent.com/research/kigali-rental-market/prices",
    ]
    res = _pick_research_page(research)
    assert res is not None
    assert res.url.endswith("/research/kigali-rental-market/prices")
    assert res.kind == "research"


def test_extract_internal_urls_from_html_and_markdown():
    text = """
    <p>See <a href="/rentals/kimironko">Kimironko</a> and
    <a href="https://kigalirent.com/research/kigali-rental-market/prices">prices</a>.</p>
    Also [apartments](/rentals/kigali/apartments) and https://evil.example/x
    """
    urls = extract_internal_urls_from_html_or_markdown(text)
    assert "/rentals/kimironko" in urls
    assert "/research/kigali-rental-market/prices" in urls
    assert "/rentals/kigali/apartments" in urls
    assert all("evil.example" not in u for u in urls)


def test_own_listing_path_helper():
    assert property_public_path("foo-bar-s22a") == "/properties/foo-bar-s22a"


def test_validator_rejects_link_not_on_retrieval_allowlist():
    """Integration of retrieval allowlist with the validator contract."""
    allowlist = [
        "/rentals/kimironko",
        "/research/kigali-rental-market/prices",
        "/rentals/kigali/apartments",
    ]
    excerpt = (
        "Furnished 3 bedroom apartment for rent in Kimironko, Kigali at $900 per month "
        "with covered parking near the market. Ideal for professionals seeking space."
    )
    desc = f"""A **3 bedroom** furnished apartment is available for rent in Kimironko for **$900** with **covered parking**. See [Kimironko](/rentals/kimironko).

Second paragraph links to [prices](/research/kigali-rental-market/prices) for context.

Third paragraph mentions space near the market.

Related searches: [apartments](/rentals/kigali/apartments) · [prices](/research/kigali-rental-market/prices)

## Rental Details

- Pets: Not allowed
- Listing ID: S22A

## Contact

Ishimwe Marcel, Kigali Rent · +250 784 806 641 · support@kigalirent.com

This property is listed through Oakland Estates Ltd.
"""
    chosen = AiWriterChosen(
        title="Furnished 3 Bedroom Apartment for Rent in Kimironko",
        card_title="Furnished 3 Bedroom Apartment for Rent in Kimironko",
        h1="Furnished 3 Bedroom Apartment for Rent in Kimironko",
        slug="furnished-3-bedroom-apartment-for-rent-in-kimironko-s22a",
        seo_title="3 Bedroom Furnished Apartment Kimironko Rent",
        excerpt=excerpt,
        description_markdown=desc,
        meta_description="Rent a furnished 3 bedroom apartment in Kimironko for $900 per month with parking.",
        internal_links=["/rentals/kimironko", "/does-not-exist"],
        style_tag="quick_facts",
    )
    facts = AiWriterFactSheet(
        property_type="Apartment",
        neighborhood="Kimironko",
        bedrooms=3,
        bathrooms=2,
        price=900,
        furnished=True,
        pool=False,
        listing_code="S22A",
    )
    result = validate_chosen_content(chosen, allowlist_urls=allowlist, facts=facts)
    assert not result.ok
    assert any(i.code == "url_not_allowlisted" for i in result.errors)
