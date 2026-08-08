"""
selenium_fetcher.py
===================
Optional helper to fetch dynamic content using Selenium + headless Chrome.

Only used if enabled in config and necessary for the domain (e.g. YouTube).
Requires 'selenium' and 'webdriver-manager' to be installed.
"""

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False


class SeleniumFetcher:
    """
    Fetches dynamic web pages by rendering JavaScript in a headless browser.
    """

    def __init__(self, timeout: int = 10) -> None:
        self._timeout = timeout
        self._driver = None

    def _init_driver(self) -> None:
        """Initialise the headless Chrome driver."""
        if not SELENIUM_AVAILABLE:
            raise RuntimeError("Selenium or webdriver-manager is not installed.")

        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--log-level=3")
        chrome_options.add_argument("--window-size=1920,1080")

        service = Service(ChromeDriverManager().install())
        self._driver = webdriver.Chrome(service=service, options=chrome_options)
        self._driver.set_page_load_timeout(self._timeout)

    def fetch(self, url: str) -> str | None:
        """
        Fetch the URL and return the rendered HTML content.
        """
        if not SELENIUM_AVAILABLE:
            return None

        try:
            if not self._driver:
                self._init_driver()

            self._driver.get(url)
            # Basic wait for body load (can be improved with WebDriverWait)
            import time
            time.sleep(2)  # Give JS a moment to render
            return self._driver.page_source

        except Exception as exc:
            print(f"[SeleniumFetcher] Error fetching {url}: {exc}")
            return None

    def close(self) -> None:
        """Quit the browser session."""
        if self._driver:
            try:
                self._driver.quit()
            except Exception:
                pass
            finally:
                self._driver = None
