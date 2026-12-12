import unittest
from unittest.mock import Mock, patch

from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

from helpers.scraper import Scraper


class ChromeDriverSetupTests(unittest.TestCase):
    def test_setup_driver_uses_selenium_chrome_driver(self) -> None:
        scraper = Scraper.__new__(Scraper)
        scraper.url = "https://example.invalid"
        scraper.driver_options = Options()
        driver = Mock()

        with patch("helpers.scraper.webdriver.Chrome", return_value=driver) as chrome:
            scraper.setup_driver()

        chrome.assert_called_once()
        _, kwargs = chrome.call_args
        self.assertIsInstance(kwargs["service"], Service)
        self.assertIs(kwargs["options"], scraper.driver_options)
        driver.get.assert_called_once_with(scraper.url)
        driver.maximize_window.assert_called_once_with()

    def test_setup_driver_options_configures_chrome_notifications(self) -> None:
        scraper = Scraper.__new__(Scraper)
        scraper.driver = Mock()

        scraper.setup_driver_options()

        self.assertEqual(
            scraper.driver_options.experimental_options["prefs"],
            {"profile.default_content_setting_values.notifications": 2},
        )


if __name__ == "__main__":
    unittest.main()
