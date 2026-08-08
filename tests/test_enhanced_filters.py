"""
test_enhanced_filters.py
========================
Unit tests for the new filtering and domain restriction logic.
"""

import sys
import os

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from utils.helpers import get_domain, should_filter_url
from utils.config import IRRELEVANT_PATTERNS

def test_get_domain():
    print("Testing get_domain()...")
    assert get_domain("https://www.youtube.com/watch?v=123") == "youtube.com"
    assert get_domain("http://en.wikipedia.org/wiki/Python") == "en.wikipedia.org"
    assert get_domain("https://github.com/Sr-2006/Crawler") == "github.com"
    print("  ✔ get_domain() passed.")

def test_should_filter_url():
    print("Testing should_filter_url()...")
    # Positive cases (should filter)
    assert should_filter_url("https://example.com/privacy-policy", IRRELEVANT_PATTERNS) is True
    assert should_filter_url("https://example.com/terms-of-service", IRRELEVANT_PATTERNS) is True
    assert should_filter_url("https://example.com/login?next=/", IRRELEVANT_PATTERNS) is True
    assert should_filter_url("https://example.com/help/faq", IRRELEVANT_PATTERNS) is True
    
    # Negative cases (should NOT filter)
    assert should_filter_url("https://example.com/blog/how-to-crawl", IRRELEVANT_PATTERNS) is False
    assert should_filter_url("https://example.com/products/search-engine", IRRELEVANT_PATTERNS) is False
    print("  ✔ should_filter_url() passed.")

if __name__ == "__main__":
    try:
        test_get_domain()
        test_should_filter_url()
        print("\nAll automated enhancement tests PASSED! 🚀")
    except AssertionError as e:
        print(f"\n❌ Test FAILED: {e}")
        sys.exit(1)
