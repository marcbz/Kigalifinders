"""Acceptance tests for the AI writer hard writing-rule validator."""

from __future__ import annotations

import pytest

from app.services.ai_writer.schema import AiWriterChosen, AiWriterFactSheet
from app.services.ai_writer.style_guide import load_style_guide, style_guide_path
from app.services.ai_writer.validator import (
    EXCERPT_MAX,
    EXCERPT_MIN,
    AiWriterSiteSettings,
    score_attempt_for_retry,
    validate_chosen_content,
    validate_listing_code,
)

ALLOWLIST = [
    "https://kigalirent.com/properties/spacious-3-bedroom-apartment-kimironko-s22a",
    "https://kigalirent.com/rentals/kimironko",
    "https://kigalirent.com/research/kigali-rental-market/prices",
    "https://kigalirent.com/rentals/kigali/apartments",
    "/rentals/kimironko",
    "/research/kigali-rental-market/prices",
    "/rentals/kigali/apartments",
]


def _facts(**overrides) -> AiWriterFactSheet:
    base = dict(
        listing_type="rent",
        property_type="Apartment",
        neighborhood="Kimironko",
        district="Gasabo",
        bedrooms=3,
        bathrooms=2,
        price=900,
        currency="USD",
        furnished=True,
        pool=False,
        pets_allowed=False,
        listing_code="S22A",
    )
    base.update(overrides)
    return AiWriterFactSheet(**base)


def _valid_description(
    *,
    link1: str = "/rentals/kimironko",
    link2: str = "/research/kigali-rental-market/prices",
    extra_para_link: str | None = None,
) -> str:
    para1_link = extra_para_link or link1
    return f"""A **3 bedroom** furnished apartment is available for rent in Kimironko, Kigali for **$900** per month. It includes **covered parking** as the standout feature. Browse more homes in [Kimironko rentals]({para1_link}).

The layout suits professionals who want space without leaving Gasabo. Neighbors often compare options on the [Kigali rental market prices]({link2}) page when budgeting.

A third paragraph covers the quiet street and nearby market without stacking claims.

Related searches: [Kimironko apartments](/rentals/kigali/apartments) · [Kigali rental market prices]({link2})

## Rental Details

- Rent: $900 per month
- Bedrooms: 3
- Bathrooms: 2
- Furnishing: Furnished
- Pool: No
- Pets: Not allowed
- Location: Kimironko, Gasabo, Kigali
- Listing ID: S22A

## Quick FAQ

**Is this apartment furnished?**
Yes. The listing is furnished.

**Are pets allowed?**
See Rental Details for the pet policy.

## Contact

Ishimwe Marcel, Kigali Rent · +250 784 806 641 · support@kigalirent.com

This property is listed through Oakland Estates Ltd.
"""


def _valid_chosen(**overrides) -> AiWriterChosen:
    excerpt = (
        "Furnished 3 bedroom apartment for rent in Kimironko, Kigali at $900 per month "
        "with covered parking near the market. Ideal for professionals seeking space."
    )
    assert EXCERPT_MIN <= len(excerpt) <= EXCERPT_MAX, len(excerpt)

    base = dict(
        title="Furnished 3 Bedroom Apartment for Rent in Kimironko",
        card_title="Furnished 3 Bedroom Apartment for Rent in Kimironko",
        h1="Furnished 3 Bedroom Apartment for Rent in Kimironko",
        slug="furnished-3-bedroom-apartment-for-rent-in-kimironko-s22a",
        seo_title="3 Bedroom Furnished Apartment Kimironko Rent",
        excerpt=excerpt,
        description_markdown=_valid_description(),
        meta_description=(
            "Rent a furnished 3 bedroom apartment in Kimironko, Kigali for $900 per month "
            "with covered parking. View details and book a visit with Kigali Rent."
        ),
        faq=[
            {"question": "Is this apartment furnished?", "answer": "Yes. The listing is furnished."},
        ],
        internal_links=[
            "/rentals/kimironko",
            "/research/kigali-rental-market/prices",
            "/rentals/kigali/apartments",
        ],
        keywords=["kimironko", "furnished apartment", "3 bedroom"],
        style_tag="family_practical",
    )
    base.update(overrides)
    return AiWriterChosen(**base)


def test_style_guide_file_exists_and_loads():
    path = style_guide_path()
    assert path.is_file(), f"missing style guide at {path}"
    text = load_style_guide(refresh=True)
    assert "Hard writing rules" in text
    assert "Oakland Estates Ltd." in text


def test_valid_chosen_passes():
    offered: list[str] = []
    result = validate_chosen_content(
        _valid_chosen(),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
        offered_link_log=offered,
    )
    assert result.ok, result.to_dict()
    assert result.errors == []
    assert offered


def test_structured_errors_shape():
    chosen = _valid_chosen(title="Furnished 3 Bedroom Apartment — Kimironko")
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    payload = result.to_dict()
    assert "errors" in payload and "warnings" in payload
    err = payload["errors"][0]
    assert set(err.keys()) == {"code", "field", "message"}
    assert result.retry_feedback()[0]["code"]


def test_rejects_em_dash_in_title():
    chosen = _valid_chosen(title="Furnished 3 Bedroom Apartment — Kimironko")
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    assert any(i.code == "dash_forbidden" and i.field == "title" for i in result.errors)


def test_rejects_en_dash_in_excerpt():
    bad = ("Furnished 3 bedroom apartment for rent in Kimironko – Kigali at $900/mo. " + "x" * 80)[
        :155
    ]
    assert "\u2013" in bad
    chosen = _valid_chosen(excerpt=bad)
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    assert any(i.code == "dash_forbidden" and i.field == "excerpt" for i in result.errors)


def test_rejects_hyphen_in_prose_but_allows_in_slug_and_urls():
    excerpt = (
        "Move-in ready 3 bedroom apartment for rent in Kimironko, Kigali at $900 "
        "per month with covered parking near the local market for busy professionals now."
    )
    assert "Move-in" in excerpt
    assert EXCERPT_MIN <= len(excerpt) <= EXCERPT_MAX, len(excerpt)
    chosen = _valid_chosen(excerpt=excerpt)
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    assert any(i.code == "dash_forbidden" and i.field == "excerpt" for i in result.errors)

    clean = _valid_chosen()
    assert "-" in clean.slug
    assert validate_chosen_content(clean, allowlist_urls=ALLOWLIST, facts=_facts()).ok

    desc = _valid_description(
        link1="https://kigalirent.com/rentals/kimironko",
        link2="https://kigalirent.com/research/kigali-rental-market/prices",
    )
    chosen_urls = _valid_chosen(description_markdown=desc)
    assert validate_chosen_content(
        chosen_urls, allowlist_urls=ALLOWLIST, facts=_facts()
    ).ok


def test_rejects_no_pets_allowed_sentence_in_prose():
    desc = _valid_description().replace(
        "A third paragraph covers the quiet street and nearby market without stacking claims.",
        "No pets allowed. A third paragraph covers the quiet street and nearby market.",
    )
    chosen = _valid_chosen(description_markdown=desc)
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    assert any(i.code == "pets_prose_forbidden" for i in result.errors)
    assert validate_chosen_content(_valid_chosen(), allowlist_urls=ALLOWLIST, facts=_facts()).ok


def test_rejects_made_up_url():
    desc = _valid_description(link1="https://evil.example/fake-listing")
    chosen = _valid_chosen(
        description_markdown=desc,
        internal_links=[
            "https://evil.example/fake-listing",
            "/research/kigali-rental-market/prices",
        ],
    )
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    assert any(i.code == "url_not_allowlisted" for i in result.errors)


def test_rejects_two_links_in_one_paragraph():
    para = (
        "A **3 bedroom** furnished apartment is available for rent in Kimironko, Kigali "
        "for **$900** per month with **covered parking**. See [Kimironko rentals](/rentals/kimironko) "
        "and also [market prices](/research/kigali-rental-market/prices) in one breath."
    )
    rest = "\n\n".join(_valid_description().split("\n\n")[1:])
    chosen = _valid_chosen(description_markdown=para + "\n\n" + rest)
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    assert any(i.code == "too_many_links_in_paragraph" for i in result.errors)


def test_excerpt_over_160_is_hard_error():
    chosen = _valid_chosen(excerpt="x" * 170)
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert not result.ok
    err = next(i for i in result.errors if i.code == "excerpt_too_long")
    assert "current=170" in err.message
    assert err.field == "excerpt"


def test_excerpt_under_150_is_warning_only():
    chosen = _valid_chosen(excerpt="x" * 140)
    result = validate_chosen_content(chosen, allowlist_urls=ALLOWLIST, facts=_facts())
    assert result.ok  # warnings alone do not fail
    assert result.errors == []
    warn = next(i for i in result.warnings if i.code == "excerpt_too_short")
    assert "current=140" in warn.message


def test_excerpt_at_bounds_clean():
    for length in (EXCERPT_MIN, EXCERPT_MAX):
        result = validate_chosen_content(
            _valid_chosen(excerpt="a" * length),
            allowlist_urls=ALLOWLIST,
            facts=_facts(),
        )
        assert not any(i.code.startswith("excerpt_") for i in result.issues), length


def test_score_attempt_prefers_fewer_errors():
    short = validate_chosen_content(
        _valid_chosen(excerpt="x" * 140), allowlist_urls=ALLOWLIST, facts=_facts()
    )
    long = validate_chosen_content(
        _valid_chosen(excerpt="x" * 170), allowlist_urls=ALLOWLIST, facts=_facts()
    )
    assert score_attempt_for_retry(short) < score_attempt_for_retry(long)


def test_swimming_pool_with_pool_no_fails():
    desc = _valid_description().replace(
        "A third paragraph covers the quiet street and nearby market without stacking claims.",
        "The home has a swimming pool for weekend guests and a quiet street nearby.",
    )
    result = validate_chosen_content(
        _valid_chosen(description_markdown=desc),
        allowlist_urls=ALLOWLIST,
        facts=_facts(pool=False),
    )
    assert not result.ok
    assert any(i.code == "pool_mismatch" for i in result.errors)


@pytest.mark.parametrize(
    "phrase",
    [
        "The lounge has a pool table for guests near the market.",
        "There is a billiards room beside the quiet street and market.",
    ],
)
def test_pool_table_and_billiards_do_not_trigger_swimming_pool_check(phrase: str):
    desc = _valid_description().replace(
        "A third paragraph covers the quiet street and nearby market without stacking claims.",
        phrase,
    )
    result = validate_chosen_content(
        _valid_chosen(description_markdown=desc),
        allowlist_urls=ALLOWLIST,
        facts=_facts(pool=False),
    )
    assert result.ok, result.to_dict()
    assert not any(i.code == "pool_mismatch" for i in result.issues)


def test_rejects_fractional_bathroom_in_copy():
    desc = _valid_description().replace(
        "A third paragraph covers the quiet street and nearby market without stacking claims.",
        "The unit offers 2.5 bathrooms and a quiet street near the market.",
    )
    result = validate_chosen_content(
        _valid_chosen(description_markdown=desc),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert not result.ok
    assert any(i.code == "bathroom_not_whole" for i in result.errors)


def test_bathroom_check_ignores_price_amounts():
    desc = _valid_description().replace(
        "A third paragraph covers the quiet street and nearby market without stacking claims.",
        "Deposits around $2,500 are discussed at viewing on this quiet street.",
    )
    result = validate_chosen_content(
        _valid_chosen(description_markdown=desc),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert result.ok, result.to_dict()
    assert not any(i.code == "bathroom_not_whole" for i in result.issues)


def test_rejects_meta_title_over_60():
    result = validate_chosen_content(
        _valid_chosen(seo_title="T" * 61),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert not result.ok
    assert any(i.code == "meta_title_length" for i in result.errors)


def test_rejects_hype_word_not_in_admin_sources():
    excerpt = (
        "Luxury 3 bedroom apartment for rent in Kimironko, Kigali at $900 per month "
        "with covered parking near the market for professionals seeking space today."
    )
    while len(excerpt) < EXCERPT_MIN:
        excerpt += " more."
    excerpt = excerpt[:EXCERPT_MAX]
    result = validate_chosen_content(
        _valid_chosen(excerpt=excerpt),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
        admin_title="3 Bedroom Apartment for Rent in Kimironko",
        raw_notes="Nice place near the market",
    )
    assert not result.ok
    assert any(i.code == "hype_word" for i in result.errors)


def test_allows_hype_word_from_admin_title_raw_notes_or_extras():
    excerpt = (
        "Luxury 3 bedroom apartment for rent in Kimironko, Kigali at $900 per month "
        "with covered parking near the market for professionals seeking space today."
    )
    while len(excerpt) < EXCERPT_MIN:
        excerpt += " more."
    excerpt = excerpt[:EXCERPT_MAX]

    via_title = validate_chosen_content(
        _valid_chosen(excerpt=excerpt),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
        admin_title="Luxury home near the market",
    )
    assert via_title.ok, via_title.to_dict()
    assert not any(i.code == "hype_word" for i in via_title.issues)

    via_notes = validate_chosen_content(
        _valid_chosen(excerpt=excerpt),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
        raw_notes="Client called it a luxury apartment in Kimironko",
    )
    assert via_notes.ok, via_notes.to_dict()

    via_extras = validate_chosen_content(
        _valid_chosen(excerpt=excerpt),
        allowlist_urls=ALLOWLIST,
        facts=_facts(extras=["luxury finish"]),
    )
    assert via_extras.ok, via_extras.to_dict()


def test_title_rules_forbidden_start_and_missing_parts():
    result = validate_chosen_content(
        _valid_chosen(title="Unfurnished 3 Bedroom Apartment for Rent in Kimironko"),
        allowlist_urls=ALLOWLIST,
        facts=_facts(furnished=False),
    )
    assert any(i.code == "title_forbidden_start" for i in result.errors)

    result2 = validate_chosen_content(
        _valid_chosen(title="Beautiful Home in Kimironko"),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    codes = {i.code for i in result2.errors}
    assert "title_start" in codes or "title_listing_intent" in codes


def test_title_under_price_must_exceed_rent():
    title = "3 Bedroom Apartment for Rent in Kimironko Under $800"
    result = validate_chosen_content(
        _valid_chosen(title=title, card_title=title, h1=title),
        allowlist_urls=ALLOWLIST,
        facts=_facts(furnished=False, price=900),
    )
    assert any(i.code == "title_under_price" for i in result.errors)

    ok_title = "3 Bedroom Apartment for Rent in Kimironko Under $1000"
    ok = validate_chosen_content(
        _valid_chosen(title=ok_title, card_title=ok_title, h1=ok_title),
        allowlist_urls=ALLOWLIST,
        facts=_facts(furnished=False, price=900),
    )
    assert not any(i.code == "title_under_price" for i in ok.errors)


def test_slug_rules_and_listing_code_pattern():
    assert validate_listing_code("S22A")
    assert validate_listing_code("J5A")
    assert validate_listing_code("N30B")
    assert not validate_listing_code("S22AB")  # 5 chars
    assert not validate_listing_code("22A")
    assert not validate_listing_code("S222")

    result = validate_chosen_content(
        _valid_chosen(slug="Bad--Slug-S22A"),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    codes = {i.code for i in result.errors}
    assert "slug_lowercase" in codes or "slug_double_hyphen" in codes or "slug_format" in codes

    missing_code = validate_chosen_content(
        _valid_chosen(slug="furnished-3-bedroom-apartment-for-rent-in-kimironko"),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert any(i.code == "slug_listing_code" for i in missing_code.errors)


def test_closing_line_and_contact_must_match_settings():
    desc = _valid_description().replace(
        "This property is listed through Oakland Estates Ltd.",
        "Listed by someone else.",
    )
    result = validate_chosen_content(
        _valid_chosen(description_markdown=desc),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
        settings=AiWriterSiteSettings(),
    )
    assert any(i.code == "closing_line_mismatch" for i in result.errors)

    desc2 = _valid_description().replace("support@kigalirent.com", "other@example.com")
    result2 = validate_chosen_content(
        _valid_chosen(description_markdown=desc2),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert any(i.code == "contact_mismatch" for i in result2.errors)


def test_requires_bold_phrases_and_max_three_intro_paragraphs():
    # Strip bold markers
    desc = _valid_description().replace("**", "")
    result = validate_chosen_content(
        _valid_chosen(description_markdown=desc),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert any(i.code == "bold_phrases" for i in result.errors)

    # Four intro paragraphs before Related searches / Rental Details
    bloated = """A **3 bedroom** furnished apartment is available for rent in Kimironko, Kigali for **$900** per month with **covered parking**. Browse [Kimironko rentals](/rentals/kimironko).

Second paragraph with more detail for professionals.

Third paragraph about the quiet street.

Fourth paragraph that should fail the max three rule.

Related searches: [Kimironko apartments](/rentals/kigali/apartments) · [Kigali rental market prices](/research/kigali-rental-market/prices)

## Rental Details

- Rent: $900 per month
- Pets: Not allowed
- Listing ID: S22A

## Contact

Ishimwe Marcel, Kigali Rent · +250 784 806 641 · support@kigalirent.com

This property is listed through Oakland Estates Ltd.
"""
    result2 = validate_chosen_content(
        _valid_chosen(description_markdown=bloated),
        allowlist_urls=ALLOWLIST,
        facts=_facts(),
    )
    assert any(i.code == "too_many_intro_paragraphs" for i in result2.errors)
