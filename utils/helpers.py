"""
helpers.py
==========
Utility / helper functions shared across the application.

Covers:
  - URL validation and normalisation
  - Text cleaning
  - Safe JSON read / write helpers
"""

import re
import json
import os
from urllib.parse import urlparse, urljoin


# ---------------------------------------------------------------------------
# URL utilities
# ---------------------------------------------------------------------------

def is_valid_url(url: str) -> bool:
    """
    Return True if *url* has a valid HTTP / HTTPS scheme and a network location.

    Uses urllib.parse so no additional library is required.
    """
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def get_domain(url: str) -> str:
    """
    Extract and return the base domain from a URL (e.g. 'google.com').
    """
    try:
        parsed = urlparse(url)
        netloc = parsed.netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        return netloc
    except Exception:
        return ""


def should_filter_url(url: str, patterns: list) -> bool:
    """
    Return True if the URL contains any irrelevant keywords from the *patterns* list.
    """
    if not url or not patterns:
        return False
    url_lower = url.lower()
    return any(p.lower() in url_lower for p in patterns)


def normalise_url(base_url: str, href: str) -> str:
    """
    Convert a potentially relative *href* to an absolute URL using *base_url*.

    Returns an empty string if the result is not a valid HTTP/HTTPS URL.
    """
    try:
        absolute = urljoin(base_url, href)
        # Strip fragments (anchors) to avoid re-crawling the same page
        absolute = absolute.split("#")[0]
        if is_valid_url(absolute):
            return absolute
        return ""
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Text utilities
# ---------------------------------------------------------------------------

def clean_text(raw_text: str) -> str:
    """
    Remove excess whitespace and non-printable characters from *raw_text*.

    Returns a single-line normalised string.
    """
    if not raw_text:
        return ""
    # Collapse all whitespace (newlines, tabs, multiple spaces) to single space
    cleaned = re.sub(r"\s+", " ", raw_text).strip()
    return cleaned


def tokenise(text: str) -> list:
    """
    Convert *text* to a list of lowercase alphabetic tokens (words).

    Steps:
      1. Lowercase
      2. Remove all non-alphabetic characters (punctuation, digits)
      3. Split on whitespace
      4. Discard empty tokens and very-short tokens (len < 3)
    """
    lowered = text.lower()
    letters_only = re.sub(r"[^a-z\s]", " ", lowered)
    tokens = [tok for tok in letters_only.split() if len(tok) >= 3]
    return tokens


# ---------------------------------------------------------------------------
# JSON persistence helpers
# ---------------------------------------------------------------------------

def load_json(filepath: str) -> dict:
    """
    Load and return JSON data from *filepath*.

    Returns an empty dict if the file does not exist or is corrupt.
    """
    if not os.path.isfile(filepath):
        return {}
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def save_json(data: dict, filepath: str) -> None:
    """
    Serialise *data* and write it to *filepath*.

    Creates parent directories if they do not exist.
    Lists are used for JSON (sets are not serialisable).
    """
    try:
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        # Convert any sets inside values to sorted lists for JSON serialisation
        serialisable = {k: sorted(list(v)) if isinstance(v, set) else v
                        for k, v in data.items()}
        with open(filepath, "w", encoding="utf-8") as fh:
            json.dump(serialisable, fh, indent=2, ensure_ascii=False)
    except OSError as exc:
        print(f"[helpers] Failed to save JSON to {filepath}: {exc}")
