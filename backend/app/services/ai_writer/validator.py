"""Hard writing-rule validator for AI-generated listing copy.

Returns structured issues `{code, field, message}` for retry feedback.
Errors fail validation; warnings (e.g. excerpt under 150) do not — the generate
layer may retry with the char count, then return the best attempt with warnings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional, Sequence
from urllib.parse import urlparse, urlunparse

from app.services.ai_writer.schema import AiWriterChosen, AiWriterFactSheet

EM_DASH = "\u2014"
EN_DASH = "\u2013"
HYPHEN = "-"

EXCERPT_MIN = 150
EXCERPT_MAX = 160
META_TITLE_MAX = 60
META_DESCRIPTION_MAX = 160
CARD_TITLE_SOFT_MAX = 75
SLUG_MAX = 100
MIN_BOLD_PHRASES = 3
MAX_INTRO_PARAGRAPHS = 3

LISTING_CODE_RE = re.compile(r"^[A-Za-z]\d{1,2}[A-Za-z]{1,2}$")

NO_PETS_PROSE_RE = re.compile(
    r"\bno\s+pets?\s+allowed\b|\bpets?\s+(?:are\s+)?not\s+allowed\b|\bnot\s+pet[\s-]?friendly\b",
    re.IGNORECASE,
)

HYPE_WORDS_RE = re.compile(
    r"\b(cheapest|best|luxury|luxurious)\b",
    re.IGNORECASE,
)

AI_CHATTER_RE = re.compile(
    r"(here is a polished version|here'?s a polished|"
    r"\[current exchange rate\]|as an ai\b|i hope this helps)",
    re.IGNORECASE,
)

MARKDOWN_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
BARE_URL_RE = re.compile(r"https?://[^\s\)\]<>\"']+", re.IGNORECASE)
BOLD_MD_RE = re.compile(r"\*\*([^*]+)\*\*")
PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")

RENTAL_DETAILS_HEADING_RE = re.compile(
    r"^#{1,6}\s*rental\s+details\b|^rental\s+details\s*:?\s*$",
    re.IGNORECASE | re.MULTILINE,
)

# Swimming pool only — "pool table" / billiards must not match.
SWIMMING_POOL_RE = re.compile(
    r"\bswimming\s+pools?\b|"
    r"\b(?:has|with|featuring|includes?)\s+(?:a\s+|an\s+)?(?!pool\s+table)pools?\b",
    re.IGNORECASE,
)
POOL_TABLE_RE = re.compile(r"\bpool\s+table\b|\bbilliards?\b|\bsnooker\b", re.IGNORECASE)

# Fractional bathroom counts — require the word stem "bath" (never match $2,500).
FRACTIONAL_BATH_RE = re.compile(r"\b\d+\.\d+\s*bath", re.IGNORECASE)

TITLE_START_RE = re.compile(
    r"^(?P<adj>[A-Za-z]+)\s+(?P<beds>\d+)\b|^(?P<beds_only>\d+)\b"
)
TITLE_FOR_LISTING_RE = re.compile(r"\bfor\s+(Rent|Sale)\b", re.IGNORECASE)
TITLE_PRICE_RE = re.compile(r"\$\s*[\d,]+|\bUnder\s+\$\s*[\d,]+", re.IGNORECASE)
TITLE_UNDER_PRICE_RE = re.compile(r"\bUnder\s+\$\s*(\d[\d,]*)\b", re.IGNORECASE)

_PATH_ONLY_RE = re.compile(r"(?<![`\w])(/[a-z0-9][a-z0-9\-_/]*)", re.IGNORECASE)
_MD_LIST_MARKER_RE = re.compile(r"(?m)^(\s*)[-*+](\s+)")
_MD_HR_RE = re.compile(r"(?m)^(\s*)(-{3,}|\*{3,}|_{3,})\s*$")


@dataclass
class ValidationIssue:
    code: str
    field: Optional[str]
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "field": self.field, "message": self.message}


@dataclass
class ValidationResult:
    """`ok` is True when there are no errors (warnings alone still pass)."""

    ok: bool = True
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)

    @property
    def issues(self) -> list[ValidationIssue]:
        """All issues (errors then warnings) — for logging / retry payloads."""
        return [*self.errors, *self.warnings]

    def add_error(self, code: str, message: str, field: Optional[str] = None) -> None:
        self.errors.append(ValidationIssue(code=code, field=field, message=message))
        self.ok = False

    def add_warning(self, code: str, message: str, field: Optional[str] = None) -> None:
        self.warnings.append(ValidationIssue(code=code, field=field, message=message))

    # Back-compat alias used by early tests / callers
    def add(self, code: str, message: str, field: Optional[str] = None) -> None:
        self.add_error(code, message, field=field)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings],
        }

    def retry_feedback(self) -> list[dict[str, Any]]:
        """Structured list to send back to the model on retry."""
        return [i.to_dict() for i in self.issues]


@dataclass(frozen=True)
class AiWriterSiteSettings:
    contact_name: str = "Ishimwe Marcel, Kigali Rent"
    phone: str = "+250 784 806 641"
    email: str = "support@kigalirent.com"
    website: str = "kigalirent.com"
    closing_line: str = "This property is listed through Oakland Estates Ltd."


def validate_listing_code(code: str) -> bool:
    """letter + 1-2 digits + 1-2 letters, max 4 characters total."""
    c = (code or "").strip()
    return bool(c) and len(c) <= 4 and bool(LISTING_CODE_RE.fullmatch(c))


def _normalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if raw.startswith("/"):
        return raw.rstrip("/") or "/"
    parsed = urlparse(raw)
    if not parsed.scheme:
        path = raw if raw.startswith("/") else f"/{raw}"
        return path.rstrip("/") or "/"
    path = parsed.path.rstrip("/") or "/"
    netloc = parsed.netloc.lower()
    return urlunparse((parsed.scheme.lower(), netloc, path, "", "", ""))


def _allowlist_set(urls: Iterable[str]) -> set[str]:
    return {_normalize_url(u) for u in urls if u and _normalize_url(u)}


def _url_allowed(url: str, allowlist: set[str]) -> bool:
    norm = _normalize_url(url)
    if not norm or not allowlist:
        return False
    if norm in allowlist:
        return True
    path = norm if norm.startswith("/") else urlparse(norm).path.rstrip("/") or "/"
    for allowed in allowlist:
        if allowed == path:
            return True
        if allowed.startswith("http"):
            if _normalize_url(allowed) == norm:
                return True
            allowed_path = urlparse(allowed).path.rstrip("/") or "/"
            if path == allowed_path and (
                urlparse(norm).netloc == urlparse(allowed).netloc
                or not urlparse(norm).netloc
            ):
                return True
        elif path == (allowed if allowed.startswith("/") else f"/{allowed}".rstrip("/")):
            return True
    return False


def _mask_urls_and_slugs(text: str, extra_url_safe: Sequence[str] = ()) -> str:
    if not text:
        return ""

    def _link_repl(m: re.Match[str]) -> str:
        return m.group(1)

    out = MARKDOWN_LINK_RE.sub(_link_repl, text)
    out = BARE_URL_RE.sub(" ", out)
    out = _PATH_ONLY_RE.sub(" ", out)
    out = _MD_LIST_MARKER_RE.sub(r"\1 \2", out)
    out = _MD_HR_RE.sub(r"\1", out)
    for u in extra_url_safe:
        if u:
            out = out.replace(u, " ")
    return out


def _find_dash_violations(text: str) -> list[str]:
    found: list[str] = []
    if EM_DASH in text:
        found.append("em dash")
    if EN_DASH in text:
        found.append("en dash")
    if HYPHEN in text:
        found.append("hyphen")
    return found


def _prose_before_rental_details(description: str) -> str:
    match = RENTAL_DETAILS_HEADING_RE.search(description or "")
    if not match:
        return description or ""
    return description[: match.start()]


def _iter_content_paragraphs(description: str) -> list[str]:
    prose = _prose_before_rental_details(description)
    blocks = [b.strip() for b in PARAGRAPH_SPLIT_RE.split(prose) if b.strip()]
    paragraphs: list[str] = []
    for block in blocks:
        if re.match(r"^#{1,6}\s+", block) and "\n" not in block:
            continue
        if re.match(r"(?i)^related\s+searches\b", block):
            continue
        paragraphs.append(block)
    return paragraphs


def _extract_markdown_urls(text: str) -> list[str]:
    urls: list[str] = []
    for m in MARKDOWN_LINK_RE.finditer(text or ""):
        urls.append(m.group(2).strip())
    for m in BARE_URL_RE.finditer(MARKDOWN_LINK_RE.sub(" ", text or "")):
        urls.append(m.group(0).strip().rstrip(".,);"))
    return urls


def _allowed_hype_words(
    facts: Optional[AiWriterFactSheet],
    *,
    admin_title: Optional[str] = None,
    raw_notes: Optional[str] = None,
) -> set[str]:
    """Hype words the admin already used — AI may repeat these, not invent new ones."""
    blobs: list[str] = []
    if admin_title:
        blobs.append(admin_title)
    if raw_notes:
        blobs.append(raw_notes)
    if facts:
        if facts.extras:
            blobs.extend(facts.extras)
        if facts.raw_notes_summary:
            blobs.append(facts.raw_notes_summary)
    joined = "\n".join(blobs)
    return {m.group(1).lower() for m in HYPE_WORDS_RE.finditer(joined)}


def _check_dash_field(
    result: ValidationResult,
    field_name: str,
    value: str,
    *,
    allow_slug_hyphens: bool = False,
) -> None:
    if allow_slug_hyphens:
        if EM_DASH in value or EN_DASH in value:
            result.add_error(
                "dash_forbidden",
                f"{field_name} must not contain em or en dashes.",
                field=field_name,
            )
        return
    kinds = _find_dash_violations(_mask_urls_and_slugs(value))
    if kinds:
        result.add_error(
            "dash_forbidden",
            f"{field_name} contains forbidden dash(es): {', '.join(kinds)}. "
            "Write phrases like '3 bedroom' or 'move in ready' instead.",
            field=field_name,
        )


def _check_excerpt_length(result: ValidationResult, excerpt: str) -> None:
    n = len(excerpt or "")
    if n > EXCERPT_MAX:
        result.add_error(
            "excerpt_too_long",
            f"excerpt is {n} characters; maximum is {EXCERPT_MAX}. "
            f"Rewrite to {EXCERPT_MIN}-{EXCERPT_MAX} characters (current={n}).",
            field="excerpt",
        )
    elif n < EXCERPT_MIN:
        result.add_warning(
            "excerpt_too_short",
            f"excerpt is {n} characters; ideal minimum is {EXCERPT_MIN}. "
            f"Expand toward {EXCERPT_MIN}-{EXCERPT_MAX} characters (current={n}).",
            field="excerpt",
        )


def _check_title_rules(
    result: ValidationResult,
    title: str,
    facts: Optional[AiWriterFactSheet],
) -> None:
    t = (title or "").strip()
    if not t:
        result.add_error("title_empty", "title is required.", field="title")
        return

    if re.match(r"^(Unfurnished|Brand\s+New)\b", t, re.IGNORECASE):
        result.add_error(
            "title_forbidden_start",
            'title must not start with "Unfurnished" or "Brand New".',
            field="title",
        )

    start = TITLE_START_RE.match(t)
    if not start:
        result.add_error(
            "title_start",
            "title must start with a bedroom number, or one adjective then a number "
            '(e.g. "3 Bedroom …" or "Spacious 4 Bedroom …").',
            field="title",
        )

    if not TITLE_FOR_LISTING_RE.search(t):
        result.add_error(
            "title_listing_intent",
            'title must include "for Rent" or "for Sale".',
            field="title",
        )

    if facts and facts.property_type:
        if facts.property_type.lower() not in t.lower():
            result.add_error(
                "title_property_type",
                f'title must include the property type "{facts.property_type}".',
                field="title",
            )

    if facts and facts.neighborhood:
        if facts.neighborhood.lower() not in t.lower():
            result.add_error(
                "title_neighborhood",
                f'title must include the neighborhood "{facts.neighborhood}".',
                field="title",
            )

    if facts and facts.furnished is True and not re.search(r"\bFurnished\b", t, re.I):
        result.add_error(
            "title_furnished",
            'title must include "Furnished" when the listing is furnished.',
            field="title",
        )

    # Price only allowed as Under $X with X round and above rent
    under = TITLE_UNDER_PRICE_RE.search(t)
    other_prices = TITLE_PRICE_RE.findall(t)
    if other_prices and not under:
        result.add_error(
            "title_price",
            'Do not put the price in the title except the "Under $X" format.',
            field="title",
        )
    elif under:
        raw_num = under.group(1).replace(",", "")
        try:
            x = int(raw_num)
        except ValueError:
            result.add_error(
                "title_under_price",
                '"Under $X" must use a clean whole number.',
                field="title",
            )
            return
        if x % 50 != 0 and x % 100 != 0:
            # "round number" — allow multiples of 50
            result.add_warning(
                "title_under_price_round",
                f"Under ${x} should preferably be a round number (e.g. multiple of 50).",
                field="title",
            )
        if facts and facts.price is not None and x <= float(facts.price):
            result.add_error(
                "title_under_price",
                f'"Under ${x}" must be a clean number ABOVE the real rent '
                f"({facts.price}).",
                field="title",
            )
        # Strip the Under $X match; any other $ amounts still fail
        remainder = TITLE_UNDER_PRICE_RE.sub(" ", t)
        if TITLE_PRICE_RE.search(remainder):
            result.add_error(
                "title_price",
                'Only the "Under $X" price form is allowed in titles.',
                field="title",
            )


def _check_slug_rules(
    result: ValidationResult,
    slug: str,
    listing_code: Optional[str],
) -> None:
    s = (slug or "").strip()
    if not s:
        result.add_error("slug_empty", "slug is required.", field="slug")
        return
    if s != s.lower():
        result.add_error("slug_lowercase", "slug must be lowercase.", field="slug")
    if "--" in s:
        result.add_error(
            "slug_double_hyphen",
            "slug must not contain double hyphens.",
            field="slug",
        )
    if len(s) > SLUG_MAX:
        result.add_error(
            "slug_length",
            f"slug is {len(s)} characters; maximum is {SLUG_MAX}.",
            field="slug",
        )
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s.lower()):
        result.add_error(
            "slug_format",
            "slug must be lowercase letters, digits, and single hyphens only.",
            field="slug",
        )
    if listing_code:
        code = listing_code.strip().lower()
        if not s.lower().endswith(f"-{code}") and not s.lower().endswith(code):
            result.add_error(
                "slug_listing_code",
                f'slug must end with the listing code "-{listing_code.strip()}".',
                field="slug",
            )


def _check_settings_block(
    result: ValidationResult,
    description: str,
    settings: AiWriterSiteSettings,
) -> None:
    text = description or ""
    if settings.closing_line and settings.closing_line not in text:
        result.add_error(
            "closing_line_mismatch",
            "description must include the exact closing line from settings.",
            field="description_markdown",
        )
    for label, value in (
        ("contact_name", settings.contact_name),
        ("phone", settings.phone),
        ("email", settings.email),
    ):
        if value and value not in text:
            result.add_error(
                "contact_mismatch",
                f"description must include the exact {label} from settings: {value!r}.",
                field="description_markdown",
            )


def _check_description_structure(result: ValidationResult, description: str) -> None:
    paras = _iter_content_paragraphs(description)
    if len(paras) > MAX_INTRO_PARAGRAPHS:
        result.add_error(
            "too_many_intro_paragraphs",
            f"Found {len(paras)} paragraphs before Rental Details; "
            f"maximum is {MAX_INTRO_PARAGRAPHS}.",
            field="description_markdown",
        )
    bold_count = len(BOLD_MD_RE.findall(description or ""))
    if bold_count < MIN_BOLD_PHRASES:
        result.add_error(
            "bold_phrases",
            f"description needs at least {MIN_BOLD_PHRASES} bold phrases "
            f"(found {bold_count}).",
            field="description_markdown",
        )


def _check_pool_claims(
    result: ValidationResult,
    description: str,
    facts: Optional[AiWriterFactSheet],
) -> None:
    if not facts:
        return
    text = description or ""
    # Explicitly ignore pool table / billiards mentions for the swimming-pool rule.
    text_without_tables = POOL_TABLE_RE.sub(" ", text)
    claims_swimming = bool(SWIMMING_POOL_RE.search(text_without_tables))
    if facts.pool is False and claims_swimming:
        result.add_error(
            "pool_mismatch",
            "Description claims a swimming pool but facts.pool is False. "
            "A pool table is not a swimming pool.",
            field="description_markdown",
        )


def _check_bathroom_whole(
    result: ValidationResult,
    facts: Optional[AiWriterFactSheet],
    texts: Sequence[str],
) -> None:
    if facts and facts.bathrooms is not None and isinstance(facts.bathrooms, float):
        if not float(facts.bathrooms).is_integer():
            result.add_error(
                "bathroom_not_whole",
                "Bathroom count must be a whole number.",
                field="facts.bathrooms",
            )
    for text in texts:
        if FRACTIONAL_BATH_RE.search(text or ""):
            result.add_error(
                "bathroom_not_whole",
                "Bathroom counts in copy must be whole numbers (no 2.5).",
                field="description_markdown",
            )
            break


def _check_hype_and_chatter(
    result: ValidationResult,
    texts: dict[str, str],
    allowed_hype: set[str],
) -> None:
    for field_name, text in texts.items():
        if AI_CHATTER_RE.search(text or ""):
            result.add_error(
                "ai_chatter",
                f"{field_name} contains leftover AI chatter; remove it.",
                field=field_name,
            )
        for m in HYPE_WORDS_RE.finditer(text or ""):
            word = m.group(1).lower()
            if word not in allowed_hype:
                result.add_error(
                    "hype_word",
                    f'{field_name} uses "{m.group(1)}" which was not in the admin title, '
                    "raw notes, or facts.extras.",
                    field=field_name,
                )


def validate_chosen_content(
    chosen: AiWriterChosen | dict,
    *,
    allowlist_urls: Sequence[str],
    facts: Optional[AiWriterFactSheet | dict] = None,
    settings: Optional[AiWriterSiteSettings] = None,
    admin_title: Optional[str] = None,
    raw_notes: Optional[str] = None,
    offered_link_log: Optional[list[str]] = None,
    check_settings_block: bool = True,
) -> ValidationResult:
    """Validate generated chosen fields against hard writing rules.

    Returns structured `errors` and `warnings` as `{code, field, message}`.
    Excerpt over 160 → error; under 150 → warning (retry with current=N feedback).
    """
    result = ValidationResult()

    if isinstance(chosen, dict):
        chosen = AiWriterChosen.model_validate(chosen)
    fact_sheet: Optional[AiWriterFactSheet] = None
    if isinstance(facts, dict):
        fact_sheet = AiWriterFactSheet.model_validate(facts)
    elif isinstance(facts, AiWriterFactSheet):
        fact_sheet = facts

    site = settings or AiWriterSiteSettings()
    listing_code = (fact_sheet.listing_code if fact_sheet else None) or None

    allowlist = _allowlist_set(allowlist_urls)
    if offered_link_log is not None:
        offered_link_log.extend(sorted(allowlist))

    # --- listing code ---
    if listing_code and not validate_listing_code(listing_code):
        result.add_error(
            "listing_code_format",
            "listing_code must match letter + 1-2 digits + 1-2 letters and be ≤4 chars "
            f"(got {listing_code!r}).",
            field="listing_code",
        )

    # --- lengths ---
    _check_excerpt_length(result, chosen.excerpt or "")
    n_seo = len(chosen.seo_title or "")
    if n_seo > META_TITLE_MAX:
        result.add_error(
            "meta_title_length",
            f"seo_title is {n_seo} characters; maximum is {META_TITLE_MAX} (current={n_seo}).",
            field="seo_title",
        )
    if len(chosen.card_title or "") > CARD_TITLE_SOFT_MAX:
        result.add_warning(
            "card_title_length",
            f"card_title is {len(chosen.card_title)} characters; keep about {CARD_TITLE_SOFT_MAX}.",
            field="card_title",
        )
    n_meta = len(chosen.meta_description or "")
    if n_meta > META_DESCRIPTION_MAX:
        result.add_error(
            "meta_description_length",
            f"meta_description is {n_meta} characters; maximum is {META_DESCRIPTION_MAX} "
            f"(current={n_meta}).",
            field="meta_description",
        )

    # --- title / slug ---
    _check_title_rules(result, chosen.title or "", fact_sheet)
    _check_slug_rules(result, chosen.slug or "", listing_code)

    # --- dashes ---
    prose_fields = {
        "title": chosen.title,
        "card_title": chosen.card_title,
        "h1": chosen.h1,
        "seo_title": chosen.seo_title,
        "excerpt": chosen.excerpt,
        "meta_description": chosen.meta_description,
        "description_markdown": chosen.description_markdown,
    }
    for name, value in prose_fields.items():
        _check_dash_field(result, name, value or "")
    _check_dash_field(result, "slug", chosen.slug or "", allow_slug_hyphens=True)

    # --- description structure / settings ---
    _check_description_structure(result, chosen.description_markdown or "")
    _check_pets_prose = _prose_before_rental_details(chosen.description_markdown or "")
    if NO_PETS_PROSE_RE.search(_check_pets_prose):
        result.add_error(
            "pets_prose_forbidden",
            'Do not write pet bans in prose (e.g. "No pets allowed."). '
            'Use "Pets: Not allowed" only under Rental Details.',
            field="description_markdown",
        )
    if check_settings_block:
        _check_settings_block(result, chosen.description_markdown or "", site)

    # --- links ---
    desc_urls = _extract_markdown_urls(chosen.description_markdown or "")
    chosen_urls = list(chosen.internal_links or []) + desc_urls
    for url in chosen_urls:
        if not _url_allowed(url, allowlist):
            result.add_error(
                "url_not_allowlisted",
                f"Link not on the offered allowlist: {url}",
                field="internal_links",
            )

    for i, para in enumerate(
        _iter_content_paragraphs(chosen.description_markdown or ""), start=1
    ):
        links = MARKDOWN_LINK_RE.findall(para)
        if len(links) > 1:
            result.add_error(
                "too_many_links_in_paragraph",
                f"Paragraph {i} has {len(links)} internal links; exactly one is allowed "
                "(Related searches is separate and may have two).",
                field="description_markdown",
            )

    for block in PARAGRAPH_SPLIT_RE.split(chosen.description_markdown or ""):
        if re.match(r"(?i)^\s*related\s+searches\b", block.strip()):
            rel_links = MARKDOWN_LINK_RE.findall(block)
            if len(rel_links) != 2:
                result.add_error(
                    "related_searches_link_count",
                    f"Related searches must have exactly 2 links; found {len(rel_links)}.",
                    field="description_markdown",
                )

    # --- pool / bathrooms / hype ---
    _check_pool_claims(result, chosen.description_markdown or "", fact_sheet)
    _check_bathroom_whole(
        result,
        fact_sheet,
        [chosen.description_markdown or "", chosen.excerpt or "", chosen.title or ""],
    )
    allowed_hype = _allowed_hype_words(
        fact_sheet, admin_title=admin_title, raw_notes=raw_notes
    )
    _check_hype_and_chatter(result, prose_fields, allowed_hype)

    for i, item in enumerate(chosen.faq or []):
        if not isinstance(item, dict):
            continue
        for key in ("question", "answer"):
            val = item.get(key)
            if isinstance(val, str) and val:
                _check_dash_field(result, f"faq[{i}].{key}", val)
                if key == "answer" and NO_PETS_PROSE_RE.search(val):
                    result.add_error(
                        "pets_prose_forbidden",
                        'FAQ answers must not say "No pets allowed."; keep that in Rental Details only.',
                        field=f"faq[{i}].answer",
                    )

    return result


def score_attempt_for_retry(result: ValidationResult) -> tuple[int, int, int]:
    """Lower is better. Used to keep the best attempt after retries.

    Sort key: (error_count, excerpt_distance_from_band, warning_count).
    """
    excerpt_dist = 0
    for issue in result.issues:
        if issue.field == "excerpt" and issue.code.startswith("excerpt_"):
            m = re.search(r"current=(\d+)", issue.message or "")
            if m:
                n = int(m.group(1))
                if n > EXCERPT_MAX:
                    excerpt_dist = n - EXCERPT_MAX
                elif n < EXCERPT_MIN:
                    excerpt_dist = EXCERPT_MIN - n
    return (len(result.errors), excerpt_dist, len(result.warnings))
