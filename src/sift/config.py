"""Load and validate config.toml."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from sift.urls import is_http_url

DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_MAX_ITEMS = 10
DEFAULT_MIN_SCORE = 1
DEFAULT_SMTP_PORT = 587
DEFAULT_THINKING = "off"
DEFAULT_SITE_URL = "https://abhijitbansal.github.io/sift/"
THINKING_MODES = ("off", "adaptive")
FEED_FORMATS = ("rss", "hf_papers")
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    category_hint: str | None = None
    weight: float = 1.0
    max_items: int | None = None
    # Keep only items whose title or summary has one of these, as whole words.
    include: tuple[str, ...] = ()
    # How many pages to read, for feeds holding only a day: WordPress-style
    # (?paged=N), or one per day for papers (?date=...).
    pages: int = 1
    # "hf_papers" reads Hugging Face's daily papers JSON, most upvoted first.
    format: str = "rss"


@dataclass(frozen=True)
class EmailConfig:
    enabled: bool
    host: str
    sender: str
    recipient: str
    port: int = DEFAULT_SMTP_PORT
    use_tls: bool = True


@dataclass(frozen=True)
class Config:
    feeds: tuple[Feed, ...]
    model: str
    max_items_per_digest: int
    interest_profile: str
    mute: tuple[str, ...] = ()
    boost: tuple[str, ...] = ()
    min_score: int = DEFAULT_MIN_SCORE
    thinking: str = DEFAULT_THINKING
    effort: str | None = None
    site_url: str = DEFAULT_SITE_URL
    email: EmailConfig | None = None
    # Asked once if the main model refuses the ranking request.
    fallback_model: str | None = None


def _parse_feeds(feeds_raw: list[dict]) -> tuple[Feed, ...]:
    if not feeds_raw:
        raise ValueError("config.toml must define at least one [[feeds]] entry")
    return tuple(_parse_feed(entry) for entry in feeds_raw)


def _parse_feed(entry: dict) -> Feed:
    if "name" not in entry or "url" not in entry:
        raise ValueError(f"Feed entry missing 'name' or 'url': {entry}")
    name = entry["name"]
    weight = float(entry.get("weight", 1.0))
    if weight <= 0:
        raise ValueError(f"Feed '{name}' weight must be > 0, got {weight}")
    max_items = entry.get("max_items")
    if max_items is not None and (type(max_items) is not int or max_items < 1):
        raise ValueError(f"Feed '{name}' max_items must be a whole number >= 1, got {max_items!r}")
    include = entry.get("include", [])
    if not isinstance(include, list) or not all(isinstance(t, str) and t.strip() for t in include):
        raise ValueError(f"Feed '{name}' include must be a list of non-empty strings")
    pages = entry.get("pages", 1)
    if type(pages) is not int or pages < 1:
        raise ValueError(f"Feed '{name}' pages must be a whole number >= 1, got {pages!r}")
    feed_format = entry.get("format", "rss")
    if feed_format not in FEED_FORMATS:
        raise ValueError(f"Feed '{name}' format must be one of {FEED_FORMATS}")
    return Feed(
        name=name,
        url=entry["url"],
        category_hint=entry.get("category_hint"),
        weight=weight,
        max_items=max_items,
        include=tuple(term.strip() for term in include),
        pages=pages,
        format=feed_format,
    )


def _parse_email(raw: dict | None) -> EmailConfig | None:
    if not raw:
        return None
    enabled = bool(raw.get("enabled", False))
    if not enabled:
        return EmailConfig(enabled=False, host="", sender="", recipient="")
    for required in ("host", "from", "to"):
        if not raw.get(required):
            raise ValueError(f"[email] is enabled but missing '{required}'")
    return EmailConfig(
        enabled=True,
        host=str(raw["host"]),
        sender=str(raw["from"]),
        recipient=str(raw["to"]),
        port=int(raw.get("port", DEFAULT_SMTP_PORT)),
        use_tls=bool(raw.get("use_tls", True)),
    )


def load_config(path: Path) -> Config:
    if not path.exists():
        raise FileNotFoundError(f"Config not found: {path}")
    with path.open("rb") as fh:
        raw = tomllib.load(fh)

    feeds = _parse_feeds(raw.get("feeds", []))

    sift_cfg = raw.get("sift", {})
    profile = str(sift_cfg.get("interest_profile", "")).strip()
    if not profile:
        raise ValueError("config.toml must set sift.interest_profile")

    max_items = int(sift_cfg.get("max_items_per_digest", DEFAULT_MAX_ITEMS))
    if max_items < 1:
        raise ValueError("sift.max_items_per_digest must be >= 1")

    min_score = int(sift_cfg.get("min_score", DEFAULT_MIN_SCORE))
    if not 1 <= min_score <= 10:
        raise ValueError("sift.min_score must be between 1 and 10")

    mute = tuple(str(topic).strip() for topic in sift_cfg.get("mute", []) if str(topic).strip())
    boost = tuple(str(item).strip() for item in sift_cfg.get("boost", []) if str(item).strip())
    site_url = str(sift_cfg.get("site_url", DEFAULT_SITE_URL)).strip()
    if not is_http_url(site_url):
        raise ValueError("sift.site_url must be an absolute http(s) URL")
    if not site_url.endswith("/"):
        # urljoin drops the last path segment without a trailing slash, which
        # would silently break every absolute og:url / og:image.
        site_url += "/"

    thinking = str(sift_cfg.get("thinking", DEFAULT_THINKING)).lower()
    if thinking not in THINKING_MODES:
        raise ValueError(f"sift.thinking must be one of {THINKING_MODES}")

    effort = sift_cfg.get("effort")
    if effort is not None:
        effort = str(effort).lower()
        if effort not in EFFORT_LEVELS:
            raise ValueError(f"sift.effort must be one of {EFFORT_LEVELS}")

    return Config(
        feeds=feeds,
        model=str(sift_cfg.get("model", DEFAULT_MODEL)),
        max_items_per_digest=max_items,
        interest_profile=profile,
        mute=mute,
        boost=boost,
        min_score=min_score,
        thinking=thinking,
        effort=effort,
        site_url=site_url,
        email=_parse_email(raw.get("email")),
        fallback_model=str(sift_cfg.get("fallback_model", "")).strip() or None,
    )


# Control chars + the two chars that have meaning inside a TOML basic string.
_TOML_BASIC_ESCAPES = {
    "\\": "\\\\",
    '"': '\\"',
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
    "\b": "\\b",
    "\f": "\\f",
}


def _toml_basic_string(value: str) -> str:
    """Escape ``value`` for safe interpolation inside a TOML basic ("...") string."""
    out = []
    for ch in value:
        if ch in _TOML_BASIC_ESCAPES:
            out.append(_TOML_BASIC_ESCAPES[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return "".join(out)


def append_feed(path: Path, name: str, url: str) -> None:
    """Append a [[feeds]] entry to config.toml, treating name/url as untrusted.

    The feed name often comes from a remote feed's <title>; both fields are
    escaped per the TOML basic-string spec (not just a quote swap), the url must
    be http(s), and the file is re-parsed after the write — rolling back on
    failure so a hostile feed can never corrupt or inject into config.toml.
    """
    if not is_http_url(url):
        raise ValueError(f"Refusing to add non-http(s) feed url: {url!r}")
    name = " ".join(name.split())  # collapse newlines/tabs in remote titles
    block = (
        f'\n[[feeds]]\nname = "{_toml_basic_string(name)}"\n'
        f'url = "{_toml_basic_string(url)}"\n'
    )
    original = path.read_text(encoding="utf-8") if path.exists() else None
    try:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(block)
        with path.open("rb") as fh:
            tomllib.load(fh)
    except (tomllib.TOMLDecodeError, UnicodeError) as exc:
        if original is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(original, encoding="utf-8")
        raise ValueError(f"Adding feed would corrupt config.toml; rolled back ({exc})") from exc
