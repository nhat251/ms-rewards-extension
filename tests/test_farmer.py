import contextlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, PropertyMock, patch

from selenium.common.exceptions import NoSuchWindowException, TimeoutException
from selenium.webdriver.common.keys import Keys


repo_dir = Path(__file__).resolve().parents[1]
if str(repo_dir) not in sys.path:
    sys.path.insert(0, str(repo_dir))

script = Path(os.environ.get("REWARDS_SCRIPT", repo_dir / "ms_rewards_farmer.py"))
spec = importlib.util.spec_from_file_location("farmer", script)
farmer = importlib.util.module_from_spec(spec)
sys.modules["ms_rewards_farmer"] = farmer
spec.loader.exec_module(farmer)

import ms_rewards_gui as gui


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
        self.assertFalse(options.experimental_options["prefs"]["signin.allowed"])

    def test_mobile_does_not_attach_without_applying_emulation(self):
        with patch.object(farmer, "check_cdp_available", return_value=True), patch.object(farmer.webdriver, "Edge") as edge:
            with self.assertRaisesRegex(ValueError, "--port 0"):
                farmer.init_driver(port=9222, mobile=True)
        edge.assert_not_called()

    def test_profile_directory_argument_is_forwarded_to_edge(self):
        with patch.object(farmer.webdriver, "Edge") as edge, contextlib.redirect_stdout(io.StringIO()):
            farmer.init_driver(profile_path="/tmp/edge-data", profile_directory="Profile 1")
        options = edge.call_args.kwargs["options"]
        self.assertIn("--user-data-dir=/tmp/edge-data", options.arguments)
        self.assertIn("--profile-directory=Profile 1", options.arguments)

    def test_chrome_mobile_uses_chrome_driver_without_edge_sso_flags(self):
        with patch.object(farmer.webdriver, "Chrome") as chrome, patch.object(farmer.webdriver, "Edge") as edge, contextlib.redirect_stdout(io.StringIO()):
            farmer.init_driver(mobile=True, browser="chrome")
        edge.assert_not_called()
        options = chrome.call_args.kwargs["options"]
        device = options.experimental_options["mobileEmulation"]
        self.assertEqual(device["clientHints"], {"platform": "Android", "mobile": True})
        self.assertIn("EdgA/", device["userAgent"])
        self.assertNotIn("--disable-features=msEdgeSignIn,msImplicitSignIn", options.arguments)


class SessionTests(unittest.TestCase):
    def run_session(self, points):
        driver = Mock()
        driver.current_window_handle = "search"
        reads = [{"points": value, "limit": 60} for value in points]
        clock = iter(range(1000))
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--mobile", "--searches", "35"]), \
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
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--mobile"]), \
                patch.object(farmer, "init_driver", side_effect=RuntimeError("startup failed")), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(farmer.main(), 1)
        self.assertIn("startup failed", output.getvalue())

    def test_closed_tab_reports_failure_and_quits(self):
        driver = Mock()
        driver.current_window_handle = "search"
        driver.switch_to.new_window.side_effect = NoSuchWindowException("closed")
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--mobile"]), \
                patch.object(farmer, "init_driver", return_value=driver), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(farmer.main(), 1)
        driver.quit.assert_called_once()
        self.assertIn("giữ cả hai tab mở", output.getvalue())

    def test_invalid_cli_arguments_fail_before_starting_browser(self):
        invalid_cases = [
            ["--searches", "0"],
            ["--interval", "nan"],
            ["--interval", "-1"],
            ["--port", "65536"],
            ["--mobile", "--mode", "pc"],
            ["--profiles", "1", "--profile-directory", "Profile 1"],
            ["--mode", "both", "--port", "9222"],
        ]
        for argument in invalid_cases:
            with self.subTest(argument=argument), \
                    patch.object(farmer.sys, "argv", ["farmer", *argument]), \
                    patch.object(farmer, "init_driver") as init, \
                    contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as error:
                farmer.main()
            self.assertEqual(error.exception.code, 2)
            init.assert_not_called()

    def test_both_mode_across_multiple_profiles_runs_pc_then_mobile_each(self):
        drivers = []
        calls = []

        def fake_init_driver(**kwargs):
            drv = Mock()
            drv.current_window_handle = f"tab-{len(calls)}"
            drivers.append(drv)
            calls.append(kwargs)
            return drv

        def fake_wait_for_login(driver, mobile=False, search_tab=None, flyout_tab=None):
            return (60, 60) if mobile else (1000, None)

        clock = iter(range(5000))
        with patch.object(farmer.sys, "argv", ["farmer", "--mode", "both", "--profiles", "1", "2,3", "--searches", "1"]), \
                patch.object(farmer, "init_driver", side_effect=fake_init_driver), \
                patch.object(farmer, "wait_for_user_login", side_effect=fake_wait_for_login), \
                patch.object(farmer, "get_rewards_info", return_value={"points": 1003, "isRewardsUser": True, "source": "id_rc"}), \
                patch.object(farmer, "search_query"), \
                patch.object(farmer.time, "sleep"), \
                patch.object(farmer.time, "time", side_effect=lambda: next(clock)), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = farmer.main()

        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 6)
        self.assertEqual([c["mobile"] for c in calls], [False, True, False, True, False, True])
        expected_suffixes = ["profile_1", "profile_1", "profile_2", "profile_2", "profile_3", "profile_3"]
        for call_kwargs, suffix in zip(calls, expected_suffixes):
            self.assertTrue(call_kwargs["profile_path"].endswith(suffix))
        for drv in drivers:
            drv.quit.assert_called_once()
        self.assertIn("TỔNG KẾT TẤT CẢ PROFILE", output.getvalue())

    def test_default_runs_all_discovered_profiles_in_natural_order(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for name in ["profile_10", "profile_2", "profile_1", ".hidden"]:
                os.makedirs(os.path.join(tmpdir, name))
            Path(os.path.join(tmpdir, "notes.txt")).write_text("ignore", encoding="utf-8")

            calls = []

            def fake_init_driver(**kwargs):
                drv = Mock()
                drv.current_window_handle = f"tab-{len(calls)}"
                calls.append(kwargs)
                return drv

            clock = iter(range(10000))
            with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", tmpdir), \
                    patch.object(farmer.sys, "argv", ["farmer"]), \
                    patch.object(farmer, "init_driver", side_effect=fake_init_driver), \
                    patch.object(farmer, "wait_for_user_login", side_effect=lambda d, mobile=False, **kw: (60, 60) if mobile else (1000, None)), \
                    patch.object(farmer, "get_rewards_info", return_value={"points": 1003, "isRewardsUser": True, "source": "id_rc"}), \
                    patch.object(farmer, "search_query"), \
                    patch.object(farmer.time, "sleep"), \
                    patch.object(farmer.time, "time", side_effect=lambda: next(clock)), \
                    contextlib.redirect_stdout(io.StringIO()):
                result = farmer.main()

        self.assertEqual(result, 0)
        self.assertEqual([os.path.basename(c["profile_path"]) for c in calls], [
            "profile_1", "profile_1",
            "profile_2", "profile_2",
            "profile_10", "profile_10",
        ])

    def test_explicit_profile_flag_overrides_auto_discovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for name in ["profile_1", "profile_2", "profile_3"]:
                os.makedirs(os.path.join(tmpdir, name))

            calls = []

            def fake_init_driver(**kwargs):
                drv = Mock()
                drv.current_window_handle = f"tab-{len(calls)}"
                calls.append(kwargs)
                return drv

            with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", tmpdir), \
                    patch.object(farmer.sys, "argv", ["farmer", "--mode", "mobile", "--profiles", "2"]), \
                    patch.object(farmer, "init_driver", side_effect=fake_init_driver), \
                    patch.object(farmer, "wait_for_user_login", return_value=(60, 60)), \
                    contextlib.redirect_stdout(io.StringIO()):
                result = farmer.main()

        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["profile_path"].endswith("profile_2"))

    def test_login_only_waits_for_window_close_without_searching(self):
        driver = Mock()
        driver.current_window_handle = "tab-1"
        type(driver).window_handles = PropertyMock(side_effect=[["tab-1"], []])
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--login-only"]), \
                patch.object(farmer, "init_driver", return_value=driver) as init, \
                patch.object(farmer, "wait_for_user_login") as wait_login, \
                patch.object(farmer, "search_query") as search, \
                patch.object(farmer.time, "sleep"), \
                contextlib.redirect_stdout(io.StringIO()):
            result = farmer.main()
        self.assertEqual(result, 0)
        init.assert_called_once()
        self.assertFalse(init.call_args.kwargs["mobile"])
        driver.get.assert_called_once_with("https://www.bing.com")
        wait_login.assert_not_called()
        search.assert_not_called()
        driver.quit.assert_called_once()


class GuiHelperTests(unittest.TestCase):
    def test_create_list_and_delete_profiles(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            created = gui.create_profile("2", base_dir=tmpdir)
            self.assertTrue(created["created"])
            self.assertEqual(created["name"], "2")
            self.assertTrue(os.path.isdir(created["profile_path"]))

            duplicate = gui.create_profile("2", base_dir=tmpdir)
            self.assertFalse(duplicate["created"])

            gui.create_profile("default", base_dir=tmpdir)
            listed = gui.list_available_profiles(base_dir=tmpdir)
            self.assertEqual([item["name"] for item in listed], ["2", "default"])

            self.assertTrue(gui.delete_profile("2", base_dir=tmpdir))
            self.assertFalse(gui.delete_profile("2", base_dir=tmpdir))
            self.assertEqual([item["name"] for item in gui.list_available_profiles(base_dir=tmpdir)], ["default"])

    def test_rename_profile_validation_and_success(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            gui.create_profile("du", base_dir=tmpdir)
            gui.create_profile("2", base_dir=tmpdir)

            renamed = gui.rename_profile("du", "nick_chinh", base_dir=tmpdir)
            self.assertEqual(renamed["name"], "nick_chinh")
            self.assertEqual([item["name"] for item in gui.list_available_profiles(base_dir=tmpdir)], ["2", "nick_chinh"])

            with self.assertRaises(ValueError):
                gui.rename_profile("nick_chinh", "2", base_dir=tmpdir)
            with self.assertRaises(ValueError):
                gui.rename_profile("khong_ton_tai", "3", base_dir=tmpdir)
            with self.assertRaises(ValueError):
                gui.rename_profile("nick_chinh", "   ", base_dir=tmpdir)

    def test_build_farmer_command_and_validation(self):
        cmd = gui.build_farmer_command(
            python_executable="python",
            script_path="ms_rewards_farmer.py",
            selected_profiles=["1", "2"],
            mode="both",
            searches=40,
            interval=3.0,
            headless=True,
        )
        self.assertEqual(
            cmd,
            [
                "python", "-u", "ms_rewards_farmer.py",
                "--profiles", "1", "2",
                "--browser", "chrome",
                "--mode", "both",
                "--searches", "40",
                "--interval", "3.0",
                "--headless",
            ],
        )

        login_cmd = gui.build_farmer_command(
            python_executable="python",
            script_path="ms_rewards_farmer.py",
            selected_profiles=["2"],
            login_only=True,
            browser="edge",
        )
        self.assertEqual(login_cmd, ["python", "-u", "ms_rewards_farmer.py", "--profiles", "2", "--login-only"])

        frozen_cmd = gui.build_farmer_command(
            python_executable=r"C:\Apps\MS Rewards Farmer.exe",
            script_path="ms_rewards_farmer.py",
            selected_profiles=["1", "2"],
            mode="mobile",
            searches=25,
            interval=3.0,
            frozen=True,
        )
        self.assertEqual(
            frozen_cmd,
            [
                r"C:\Apps\MS Rewards Farmer.exe",
                "--farmer-worker",
                "--profiles", "1", "2",
                "--browser", "chrome",
                "--mode", "mobile",
                "--searches", "25",
                "--interval", "3.0",
            ],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            pythonw = Path(tmpdir) / "pythonw.exe"
            python_exe = Path(tmpdir) / "python.exe"
            pythonw.write_text("", encoding="utf-8")
            python_exe.write_text("", encoding="utf-8")
            self.assertEqual(gui.resolve_worker_python(pythonw, frozen=False), str(python_exe))
            self.assertEqual(gui.resolve_worker_python(pythonw, frozen=True), str(pythonw))

        stop_cmd = gui.build_farmer_command(
            python_executable="python",
            script_path="ms_rewards_farmer.py",
            selected_profiles=["1"],
            stop_file="/tmp/stop.flag",
            browser="chrome",
        )
        self.assertEqual(stop_cmd, ["python", "-u", "ms_rewards_farmer.py", "--profiles", "1", "--browser", "chrome", "--mode", "both", "--searches", "40", "--interval", "3.0", "--stop-file", "/tmp/stop.flag"])

    def test_stop_file_gracefully_aborts_farmer_and_quits_driver(self):
        driver = Mock()
        driver.current_window_handle = "tab-1"
        type(driver).window_handles = PropertyMock(return_value=["tab-1"])
        with tempfile.TemporaryDirectory() as tmpdir:
            stop_file = Path(tmpdir) / "stop.flag"

            def create_stop_file(_seconds):
                stop_file.write_text("stop", encoding="utf-8")

            with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                    patch.object(farmer.sys, "argv", ["farmer", "--login-only", "--stop-file", str(stop_file)]), \
                    patch.object(farmer, "init_driver", return_value=driver), \
                    patch.object(farmer.time, "sleep", side_effect=create_stop_file), \
                    contextlib.redirect_stdout(io.StringIO()):
                result = farmer.main()
        self.assertEqual(result, 130)
        driver.quit.assert_called_once()

    def test_terminate_process_tree_uses_taskkill_on_windows(self):
        with patch.object(gui.sys, "platform", "win32"), \
                patch.object(gui.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True), \
                patch.object(gui.subprocess, "run") as run_mock:
            gui.terminate_process_tree(4321)
        run_mock.assert_called_once()
        self.assertEqual(run_mock.call_args.args[0], ["taskkill", "/PID", "4321", "/T", "/F"])

        for kwargs in [
            {"selected_profiles": []},
            {"selected_profiles": ["1"], "mode": "invalid"},
            {"selected_profiles": ["1"], "searches": 0},
            {"selected_profiles": ["1"], "interval": 0},
        ]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                gui.build_farmer_command(python_executable="python", script_path="ms_rewards_farmer.py", **kwargs)

        quota_cmd = gui.build_farmer_command(
            python_executable="python",
            script_path="ms_rewards_farmer.py",
            selected_profiles=["1", "2"],
            headless=True,
            check_quota=True,
        )
        self.assertEqual(
            quota_cmd,
            ["python", "-u", "ms_rewards_farmer.py", "--profiles", "1", "2", "--browser", "chrome", "--check-quota", "--headless"],
        )
        self.assertEqual(
            gui.parse_quota_log_line("📊 [1] Hạn mức hôm nay: PC 90/90 | Mobile 60/60 | Tổng: 12,535 pts"),
            ("1", "PC 90/90 | MB 60/60"),
        )


class QuotaTests(unittest.TestCase):
    def test_parse_dashboard_userinfo_ignores_edge_bonus_and_validates(self):
        payload = {
            "dashboard": {
                "userStatus": {
                    "availablePoints": 12535,
                    "counters": {
                        "pcSearch": [
                            {"title": "PC search", "pointProgress": 90, "pointProgressMax": 90},
                            {"title": "Microsoft Edge bonus", "pointProgress": 0, "pointProgressMax": 12},
                        ],
                        "mobileSearch": [
                            {"title": "Mobile search", "pointProgress": 45, "pointProgressMax": 60},
                        ],
                    },
                },
                "userInfo": {"isRewardsUser": True},
            }
        }
        parsed = farmer.parse_dashboard_userinfo(payload)
        self.assertEqual(parsed["pc_points"], 90)
        self.assertEqual(parsed["pc_limit"], 90)
        self.assertEqual(parsed["mobile_points"], 45)
        self.assertEqual(parsed["mobile_limit"], 60)
        self.assertEqual(parsed["balance"], 12535)

        self.assertIsNone(farmer.parse_dashboard_userinfo({"userInfo": {"isRewardsUser": False}, "userStatus": {"counters": {"pcSearch": [{"pointProgress": 0, "pointProgressMax": 90}]}}}))
        self.assertIsNone(farmer.parse_dashboard_userinfo({}))

    def test_parse_earn_breakdown_text_english_and_vietnamese(self):
        en = "Points breakdown\nToday's points\n150\nDesktop Bing search\n90/90\nMobile Bing search\n60/60\nOffers\n0"
        parsed_en = farmer.parse_earn_breakdown_text(en)
        self.assertEqual(parsed_en["pc_points"], 90)
        self.assertEqual(parsed_en["pc_limit"], 90)
        self.assertEqual(parsed_en["mobile_points"], 60)
        self.assertEqual(parsed_en["mobile_limit"], 60)

        vi = "Tìm kiếm trên PC 45/90\nTìm kiếm trên thiết bị di động 15/60"
        parsed_vi = farmer.parse_earn_breakdown_text(vi)
        self.assertEqual(parsed_vi["pc_points"], 45)
        self.assertEqual(parsed_vi["mobile_points"], 15)
        self.assertIsNone(farmer.parse_earn_breakdown_text("No counters here"))

    def test_parse_flyout_counters_reads_both_pc_and_mobile(self):
        parsed = farmer.parse_flyout_counters("EARNINGS\n90 / 90\n30 / 60")
        self.assertEqual(parsed["pc_points"], 90)
        self.assertEqual(parsed["pc_limit"], 90)
        self.assertEqual(parsed["mobile_points"], 30)
        self.assertEqual(parsed["mobile_limit"], 60)

    def test_pc_already_at_quota_skips_pc_and_skips_mobile_when_both_full(self):
        driver = Mock()
        driver.current_window_handle = "tab-1"
        quota = {"pc_points": 90, "pc_limit": 90, "mobile_points": 60, "mobile_limit": 60, "balance": 12535, "source": "rewards_api"}
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--mode", "both"]), \
                patch.object(farmer, "init_driver", return_value=driver) as init, \
                patch.object(farmer, "wait_for_user_login", return_value=(12535, None)), \
                patch.object(farmer, "get_rewards_quota", return_value=quota), \
                patch.object(farmer, "search_query") as search, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = farmer.main()
        self.assertEqual(result, 0)
        init.assert_called_once()
        self.assertFalse(init.call_args.kwargs["mobile"])
        search.assert_not_called()
        driver.quit.assert_called_once()
        self.assertIn("Bỏ qua pha PC", output.getvalue())
        self.assertIn("bỏ qua pha Mobile", output.getvalue())

    def test_pc_stops_immediately_upon_reaching_pc_limit(self):
        driver = Mock()
        driver.current_window_handle = "tab-1"
        quotas = [
            {"pc_points": 87, "pc_limit": 90, "mobile_points": 0, "mobile_limit": 60, "balance": 1000, "source": "rewards_api"},
            {"pc_points": 90, "pc_limit": 90, "mobile_points": 0, "mobile_limit": 60, "balance": 1003, "source": "rewards_api"},
        ]
        clock = iter(range(1000))
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--mode", "pc", "--searches", "40"]), \
                patch.object(farmer, "init_driver", return_value=driver), \
                patch.object(farmer, "wait_for_user_login", return_value=(1000, None)), \
                patch.object(farmer, "get_rewards_quota", side_effect=quotas), \
                patch.object(farmer, "get_rewards_info", return_value={"points": 1003, "isRewardsUser": True, "source": "id_rc"}), \
                patch.object(farmer, "search_query") as search, \
                patch.object(farmer.time, "sleep"), \
                patch.object(farmer.time, "time", side_effect=lambda: next(clock)), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = farmer.main()
        self.assertEqual(result, 0)
        self.assertEqual(search.call_count, 1)
        self.assertIn("90/90", output.getvalue())
        driver.quit.assert_called_once()

    def test_check_quota_mode_prints_summary_without_searching(self):
        driver = Mock()
        driver.current_window_handle = "tab-1"
        quota = {"pc_points": 45, "pc_limit": 90, "mobile_points": 30, "mobile_limit": 60, "balance": 5000, "source": "rewards_api"}
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--check-quota"]), \
                patch.object(farmer, "init_driver", return_value=driver), \
                patch.object(farmer, "get_rewards_quota", return_value=quota), \
                patch.object(farmer, "search_query") as search, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = farmer.main()
        self.assertEqual(result, 0)
        search.assert_not_called()
        driver.quit.assert_called_once()
        self.assertIn("PC 45/90 | Mobile 30/60", output.getvalue())

    def test_get_rewards_quota_prefers_flyout_before_earn_page(self):
        driver = Mock()
        driver.execute_script.return_value = "EARNINGS\n84 / 90\n12 / 60"
        with patch.object(farmer.time, "sleep"):
            quota = farmer.get_rewards_quota(driver, rewards_tab="fly", return_tab="search")
        driver.get.assert_called_once_with("https://www.bing.com/rewardsapp/flyout")
        self.assertEqual(quota["pc_points"], 84)
        self.assertEqual(quota["pc_limit"], 90)
        self.assertEqual(quota["mobile_points"], 12)
        self.assertEqual(quota["source"], "flyout")

    def test_pc_uses_flyout_counter_to_track_and_stop_at_90(self):
        driver = Mock()
        driver.current_window_handle = "tab-1"
        initial_quota = {"pc_points": 87, "pc_limit": 90, "mobile_points": 0, "mobile_limit": 60, "balance": None, "source": "flyout"}
        clock = iter(range(1000))
        with patch.object(farmer, "DEFAULT_CHROME_PROFILES_DIR", "/nonexistent_profiles_dir"), \
                patch.object(farmer.sys, "argv", ["farmer", "--mode", "pc", "--searches", "40"]), \
                patch.object(farmer, "init_driver", return_value=driver), \
                patch.object(farmer, "wait_for_user_login", return_value=(1000, None)), \
                patch.object(farmer, "get_rewards_quota", return_value=initial_quota), \
                patch.object(farmer, "get_pc_flyout_points", return_value={"points": 90, "limit": 90, "isRewardsUser": True, "source": "flyout"}), \
                patch.object(farmer, "get_rewards_info") as fallback_info, \
                patch.object(farmer, "search_query") as search, \
                patch.object(farmer.time, "sleep"), \
                patch.object(farmer.time, "time", side_effect=lambda: next(clock)), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = farmer.main()
        self.assertEqual(result, 0)
        self.assertEqual(search.call_count, 1)
        fallback_info.assert_not_called()
        self.assertIn("87/90 -> 90/90", output.getvalue())
        driver.quit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
