import contextlib
import importlib.util
import io
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from selenium.common.exceptions import NoSuchWindowException, TimeoutException
from selenium.webdriver.common.keys import Keys


script = Path(os.environ.get("REWARDS_SCRIPT", Path(__file__).resolve().parents[1] / "ms_rewards_farmer.py"))
spec = importlib.util.spec_from_file_location("farmer", script)
farmer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(farmer)


class SearchTests(unittest.TestCase):
    def test_closed_search_tab_is_not_retried_as_url_navigation(self):
        driver = Mock()
        with patch.object(farmer, "WebDriverWait") as wait:
            wait.return_value.until.side_effect = NoSuchWindowException("closed")
            with self.assertRaises(NoSuchWindowException):
                farmer.search_query(driver, "space exploration")
        driver.get.assert_not_called()

    def test_missing_input_uses_encoded_url_fallback(self):
        driver = Mock()
        with patch.object(farmer, "WebDriverWait") as wait, contextlib.redirect_stdout(io.StringIO()):
            wait.return_value.until.side_effect = TimeoutException("missing input")
            farmer.search_query(driver, "thời tiết")
        driver.get.assert_called_once_with("https://www.bing.com/search?q=th%E1%BB%9Di%20ti%E1%BA%BFt")

    def test_search_types_characters_and_presses_enter(self):
        driver, search_box = Mock(), Mock()
        with patch.object(farmer, "WebDriverWait") as wait, patch.object(farmer.time, "sleep"):
            wait.return_value.until.return_value = search_box
            farmer.search_query(driver, "phở")
        self.assertEqual([call.args[0] for call in search_box.send_keys.call_args_list], ["p", "h", "ở", Keys.RETURN])
        driver.get.assert_not_called()


class FlyoutTests(unittest.TestCase):
    def test_closed_search_tab_is_not_hidden_by_flyout_cleanup(self):
        driver = Mock()
        driver.execute_script.return_value = "EARNINGS\n90/90\n3/60"
        driver.switch_to.window.side_effect = [None, NoSuchWindowException("closed search tab")]
        with patch.object(farmer.time, "sleep"), self.assertRaises(NoSuchWindowException):
            farmer.get_mobile_flyout_points(driver, "search", "flyout")

    def test_reads_mobile_counter_and_restores_search_tab(self):
        driver = Mock()
        driver.execute_script.return_value = "EARNINGS\n90/90\n6/60"
        with patch.object(farmer.time, "sleep"):
            info = farmer.get_mobile_flyout_points(driver, "search", "flyout")
        self.assertEqual(info["points"], 6)
        self.assertEqual(info["limit"], 60)
        self.assertEqual([call.args[0] for call in driver.switch_to.window.call_args_list], ["flyout", "search"])

    def test_parser_accepts_zero_full_quota_and_spacing(self):
        for text, expected in [("EARNINGS 90/90 0/60", 0), ("earnings 90 / 90 3 / 60", 3), ("EARNINGS 90/90 60/60", 60)]:
            with self.subTest(text=text):
                self.assertEqual(farmer.parse_mobile_flyout_points(text)["points"], expected)

    def test_parser_rejects_missing_or_invalid_counters(self):
        for text in ["Sign in", "EARNINGS 90/90", "EARNINGS 90/90 61/60", "EARNINGS 90/90 0/0"]:
            with self.subTest(text=text):
                self.assertIsNone(farmer.parse_mobile_flyout_points(text))


class DriverTests(unittest.TestCase):
    def test_standalone_mobile_uses_verified_device_configuration(self):
        with patch.object(farmer.webdriver, "Edge") as edge, patch.object(farmer, "check_cdp_available") as cdp, contextlib.redirect_stdout(io.StringIO()):
            farmer.init_driver(mobile=True)
        cdp.assert_not_called()
        options = edge.call_args.kwargs["options"]
        device = options.experimental_options["mobileEmulation"]
        self.assertEqual(device["deviceMetrics"], {"width": 412, "height": 915, "pixelRatio": 2.625, "touch": True})
        self.assertEqual(device["clientHints"], {"platform": "Android", "mobile": True})
        self.assertIn("EdgA/", device["userAgent"])

    def test_mobile_does_not_attach_without_applying_emulation(self):
        with patch.object(farmer, "check_cdp_available", return_value=True), patch.object(farmer.webdriver, "Edge") as edge:
            with self.assertRaisesRegex(ValueError, "--port 0"):
                farmer.init_driver(port=9222, mobile=True)
        edge.assert_not_called()


class SessionTests(unittest.TestCase):
    def run_session(self, points):
        driver = Mock()
        driver.current_window_handle = "search"
        reads = [{"points": value, "limit": 60} for value in points]
        clock = iter(range(1000))
        with patch.object(farmer.sys, "argv", ["farmer", "--mobile", "--searches", "35"]), \
                patch.object(farmer, "init_driver", return_value=driver), \
                patch.object(farmer, "wait_for_user_login", return_value=(points[0], 60)), \
                patch.object(farmer, "get_mobile_flyout_points", side_effect=reads), \
                patch.object(farmer, "search_query") as search, \
                patch.object(farmer.time, "sleep"), \
                patch.object(farmer.time, "time", side_effect=lambda: next(clock)), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = farmer.main()
        driver.quit.assert_called_once()
        return result, search.call_count, output.getvalue()

    def test_mobile_progress_reaches_quota_and_stops(self):
        result, searches, output = self.run_session([54, 57, 60])
        self.assertEqual(result, 0)
        self.assertEqual(searches, 2)
        self.assertIn("54 -> 57", output)
        self.assertIn("57 -> 60", output)

    def test_already_at_quota_does_not_search(self):
        result, searches, _ = self.run_session([60])
        self.assertEqual(result, 0)
        self.assertEqual(searches, 0)

    def test_no_progress_stops_after_three_searches(self):
        result, searches, output = self.run_session([0] * 100)
        self.assertEqual(result, 0)
        self.assertEqual(searches, 3)
        self.assertIn("3 lần liên tiếp", output)

    def test_driver_startup_failure_is_reported(self):
        with patch.object(farmer.sys, "argv", ["farmer", "--mobile"]), \
                patch.object(farmer, "init_driver", side_effect=RuntimeError("startup failed")), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(farmer.main(), 1)
        self.assertIn("startup failed", output.getvalue())

    def test_closed_tab_reports_failure_and_quits(self):
        driver = Mock()
        driver.current_window_handle = "search"
        driver.switch_to.new_window.side_effect = NoSuchWindowException("closed")
        with patch.object(farmer.sys, "argv", ["farmer", "--mobile"]), \
                patch.object(farmer, "init_driver", return_value=driver), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(farmer.main(), 1)
        driver.quit.assert_called_once()
        self.assertIn("giữ cả hai tab mở", output.getvalue())

    def test_invalid_cli_arguments_fail_before_starting_browser(self):
        for argument in [["--searches", "0"], ["--interval", "nan"], ["--interval", "-1"], ["--port", "65536"]]:
            with self.subTest(argument=argument), \
                    patch.object(farmer.sys, "argv", ["farmer", *argument]), \
                    patch.object(farmer, "init_driver") as init, \
                    contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as error:
                farmer.main()
            self.assertEqual(error.exception.code, 2)
            init.assert_not_called()


if __name__ == "__main__":
    unittest.main()
