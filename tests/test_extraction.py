import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, Mock, call, patch
import warnings

import launchpy
from launchpy.cli.__main__ import MainShell


class ExtractPropertiesTests(unittest.TestCase):
    def setUp(self):
        admin_patch = patch("launchpy.Admin", autospec=True)
        self.admin = admin_patch.start().return_value
        self.addCleanup(admin_patch.stop)
        self.admin.getCompanyId.return_value = "COexample"
        self.properties = [
            {
                "id": f"PR{index}",
                "attributes": {"name": f"Export {index}"},
                "relationships": {},
            }
            for index in range(4)
        ]
        self.admin.getProperties.return_value = self.properties

    def test_extracts_filtered_properties_concurrently_with_worker_limit(self):
        self.admin.getProperties.return_value = self.properties + [
            {"id": "PRskip", "attributes": {"name": "Skip"}},
        ]
        barrier = threading.Barrier(2)
        lock = threading.Lock()
        active = 0
        peak = 0
        main_thread = threading.get_ident()

        def extract(prop, publishedVersion=False):
            nonlocal active, peak
            self.assertNotEqual(threading.get_ident(), main_thread)
            with lock:
                active += 1
                peak = max(peak, active)
            try:
                barrier.wait(timeout=5)
            finally:
                with lock:
                    active -= 1

        with patch("launchpy.extractProperty", side_effect=extract) as extract_property:
            result = launchpy.extractProperties(
                filter=r"^Export \d$", publishedVersion=True, max_workers=2
            )

        self.assertIsNone(result)
        self.assertEqual(active, 0)
        self.assertEqual(peak, 2)
        self.admin.getCompanyId.assert_called_once_with()
        self.admin.getProperties.assert_called_once_with("COexample")
        self.assertCountEqual(
            extract_property.call_args_list,
            [call(prop, publishedVersion=True) for prop in self.properties],
        )

    def test_propagates_worker_errors(self):
        self.admin.getProperties.return_value = self.properties[:1]
        with patch("launchpy.extractProperty", side_effect=RuntimeError("export failed")):
            with self.assertRaisesRegex(RuntimeError, "export failed"):
                launchpy.extractProperties()

    def test_empty_or_unmatched_properties_are_not_extracted(self):
        for properties in ([], self.properties):
            with self.subTest(properties=properties):
                self.admin.getProperties.return_value = properties
                with patch("launchpy.extractProperty") as extract_property:
                    self.assertIsNone(launchpy.extractProperties(filter="No match"))
                extract_property.assert_not_called()

    def test_nested_threads_and_async_exports_finish_before_returning(self):
        self.admin.getProperties.return_value = self.properties[:2]
        barrier = threading.Barrier(2)
        loops = []
        apis = {}
        rule = {"id": "RLexample"}
        data_element = {"attributes": {"name": "Data element"}}
        extension = {"attributes": {"name": "Extension"}}

        def fetch_rules():
            barrier.wait(timeout=5)
            return [rule]

        def get_rules():
            with ThreadPoolExecutor(max_workers=1) as executor:
                return executor.submit(fetch_rules).result()

        for prop in self.properties[:2]:
            api = Mock(spec=launchpy.Property)
            api.name = prop["attributes"]["name"]
            api.header = {}
            api.connector = Mock(proxy=None)
            api.getRules.side_effect = get_rules
            api.getDataElements.return_value = [data_element]
            api.getExtensions.return_value = [extension]
            apis[prop["id"]] = api

        async def extract_components(rule, client, folder, header):
            loops.append(asyncio.get_running_loop())
            await asyncio.sleep(0)

        extract_property = launchpy.extractProperty
        with tempfile.TemporaryDirectory() as folder:
            def export(prop, publishedVersion=False):
                extract_property(
                    prop,
                    publishedVersion=publishedVersion,
                    folder=str(Path(folder) / prop["id"]),
                )

            with (
                patch("launchpy.Property", side_effect=lambda prop: apis[prop["id"]]),
                patch("launchpy.extractProperty", side_effect=export),
                patch("launchpy.httpx.AsyncClient"),
                patch("launchpy.__extractRuleComponents__", side_effect=extract_components),
            ):
                launchpy.extractProperties(max_workers=2)

            for prop in self.properties[:2]:
                root = Path(folder) / prop["id"]
                for subfolder, name, expected in (
                    ("data_elements", "data_element.json", data_element),
                    ("extensions", "extension.json", extension),
                ):
                    with (root / subfolder / name).open() as exported:
                        self.assertEqual(json.load(exported), expected)

        self.assertEqual(len(loops), 2)
        self.assertIsNot(loops[0], loops[1])
        self.assertTrue(all(loop.is_closed() for loop in loops))


class ExtractPropertyShortenedPathTests(unittest.TestCase):
    def _mock_property(self, name, rules, data_elements=None, extensions=None):
        api = Mock(spec=launchpy.Property)
        api.id = "PRexample"
        api.name = name
        api.header = {}
        api.connector = Mock(proxy=None)
        api.getRules.return_value = rules
        api.getDataElements.return_value = data_elements or []
        api.getExtensions.return_value = extensions or []
        return api

    def _mock_async_client(self, components_by_url):
        async def fake_get(url, headers=None, timeout=None):
            response = Mock()
            response.status_code = 200
            response.json.return_value = {"data": components_by_url.get(url, [])}
            return response

        client = AsyncMock()
        client.get.side_effect = fake_get
        client_cm = AsyncMock()
        client_cm.__aenter__.return_value = client
        client_cm.__aexit__.return_value = False
        return client_cm

    def test_truncate_segment_prefers_underscore_boundaries(self):
        shortened = launchpy._truncate_segment(
            "alpha_beta_gamma_delta_epsilon",
            max_length=25,
            extension=".json",
            unique_source="alpha_beta_gamma_delta_epsilon",
        )
        self.assertTrue(shortened.endswith(".json"))
        self.assertLessEqual(len(shortened), 25)
        # Prefix should break cleanly after "alpha_beta" rather than mid-word in "gamma".
        self.assertTrue(shortened.startswith("alpha_beta_"))
        self.assertNotIn("gam", shortened)

        no_underscore = launchpy._truncate_segment(
            "superlongsinglewordwithoutunderscores",
            max_length=20,
            extension=".json",
            unique_source="superlongsinglewordwithoutunderscores",
        )
        self.assertTrue(no_underscore.endswith(".json"))
        self.assertLessEqual(len(no_underscore), 20)

    def test_safe_name_replaces_newlines_and_strips_trailing_dots(self):
        self.assertEqual(launchpy.__safe_name__("Line 1\nLine 2..."), "line_1_line_2")

    def test_long_rule_name_is_shortened_preserving_component_filenames_and_logging_report(self):
        long_rule_name = (
            "DECP | Window Loaded | Meta (1897200020309657) | Meta (894185191277262) | "
            "Meta (956120285572440) | LinkedIn (4187625_21817009) | LinkedIn (4187625_22385289) | "
            "Google Ads (AW-10904941245) | AW (AW-482580825) | AW (82580825) | Bing (17509095) | "
            "support_request_a_consultation.html_form"
        )
        rule_url = "https://reactor.adobe.io/rules/RL1/rule_components"
        rule = {
            "id": "RL1",
            "attributes": {"name": long_rule_name},
            "relationships": {"rule_components": {"links": {"related": rule_url}}},
        }
        components = [
            {
                "id": "RC1",
                "attributes": {
                    "name": "Adobe Experience Platform Web SDK - Send event - ecommerce_events"
                },
            },
            {
                "id": "RC2",
                "attributes": {
                    "name": "Adobe Experience Platform Web SDK - Send event - aepxdm_formfieldclick"
                },
            },
        ]
        api = self._mock_property("henkelag_hat_b2b_web_property", [rule])
        client_cm = self._mock_async_client({rule_url: components})

        with tempfile.TemporaryDirectory() as tmp:
            export_root = Path(tmp) / "henkelag_hat_b2b_web_property"
            with (
                patch("launchpy.httpx.AsyncClient", return_value=client_cm),
                warnings.catch_warnings(record=True) as caught,
            ):
                warnings.simplefilter("always")
                launchpy.extractProperty(api, folder=str(export_root))

            report_path = export_root / "__launchpy_shortened_paths__.txt"
            self.assertEqual(len(caught), 1)
            self.assertIs(caught[0].category, launchpy.ShortenedPathWarning)
            self.assertIn("1 path was shortened", str(caught[0].message))
            self.assertIn(str(report_path), str(caught[0].message))

            rule_dirs = [
                p for p in export_root.iterdir()
                if p.is_dir() and p.name not in {"data_elements", "extensions"}
            ]
            self.assertEqual(len(rule_dirs), 1)
            rule_dir = rule_dirs[0]
            self.assertLess(len(rule_dir.name), len(launchpy.__safe_name__(long_rule_name)))

            # Both long component JSON filenames should fit unshortened inside the rule folder.
            expected_files = [
                "adobe_experience_platform_web_sdk___send_event___ecommerce_events.json",
                "adobe_experience_platform_web_sdk___send_event___aepxdm_formfieldclick.json",
            ]
            for filename in expected_files:
                file_path = rule_dir / filename
                self.assertTrue(file_path.exists(), f"Missing {file_path}")
                self.assertLess(len(str(file_path.resolve())), launchpy._WINDOWS_MAX_PATH)

            self.assertTrue(report_path.exists())
            report_text = report_path.read_text(encoding="utf-8")
            self.assertIn("[rule]", report_text)
            self.assertIn(long_rule_name, report_text)
            self.assertIn(str(export_root / launchpy.__safe_name__(long_rule_name)), report_text)
            self.assertIn(str(rule_dir), report_text)

    def test_two_long_rules_with_shared_prefix_do_not_collide(self):
        shared_prefix = (
            "decp___window_loaded___meta__1897200020309657___meta__894185191277262___"
            "meta__956120285572440___linkedin__4187625_21817009___linkedin__4187625_22385289___"
            "google_ads__aw_10904941245___aw_aw_482580825___aw_82580825___bing__17509095___"
        )
        rules = [
            {
                "id": "RL1",
                "attributes": {"name": shared_prefix + "support_request_a_consultation.html_form"},
                "relationships": {"rule_components": {"links": {"related": "https://example/rc1"}}},
            },
            {
                "id": "RL2",
                "attributes": {"name": shared_prefix + "support_contact_us.html_form"},
                "relationships": {"rule_components": {"links": {"related": "https://example/rc2"}}},
            },
        ]
        components_by_url = {
            "https://example/rc1": [{"id": "RC1", "attributes": {"name": "action"}}],
            "https://example/rc2": [{"id": "RC2", "attributes": {"name": "action"}}],
        }
        api = self._mock_property("prop", rules)
        client_cm = self._mock_async_client(components_by_url)

        with tempfile.TemporaryDirectory() as tmp:
            export_root = Path(tmp) / "prop"
            with (
                patch("launchpy.httpx.AsyncClient", return_value=client_cm),
                warnings.catch_warnings(record=True),
            ):
                warnings.simplefilter("always")
                launchpy.extractProperty(api, folder=str(export_root))

            rule_dirs = [
                p for p in export_root.iterdir()
                if p.is_dir() and p.name not in {"data_elements", "extensions"}
            ]
            self.assertEqual(len(rule_dirs), 2)
            saved_ids = {
                json.loads((rule_dir / "action.json").read_text(encoding="utf-8"))["id"]
                for rule_dir in rule_dirs
            }
            self.assertEqual(saved_ids, {"RC1", "RC2"})

    def test_normal_paths_emit_no_warning_and_no_report_file(self):
        rule_url = "https://reactor.adobe.io/rules/RLshort/rule_components"
        rule = {
            "id": "RLshort",
            "attributes": {"name": "Page Load"},
            "relationships": {"rule_components": {"links": {"related": rule_url}}},
        }
        api = self._mock_property(
            "short_prop",
            [rule],
            data_elements=[{"id": "DE1", "attributes": {"name": "Page Name"}}],
            extensions=[{"id": "EX1", "attributes": {"name": "Core"}}],
        )
        client_cm = self._mock_async_client(
            {rule_url: [{"id": "RC1", "attributes": {"name": "Send Beacon"}}]}
        )

        with tempfile.TemporaryDirectory() as tmp:
            export_root = Path(tmp) / "short_prop"
            with (
                patch("launchpy.httpx.AsyncClient", return_value=client_cm),
                warnings.catch_warnings(record=True) as caught,
            ):
                warnings.simplefilter("always")
                launchpy.extractProperty(api, folder=str(export_root))

            self.assertEqual(caught, [])
            self.assertFalse((export_root / "__launchpy_shortened_paths__.txt").exists())
            self.assertTrue((export_root / "page_load" / "send_beacon.json").exists())

    def test_long_data_element_and_extension_filenames_are_shortened(self):
        long_de = "de_" + "_".join([f"segment{i:02d}" for i in range(40)])
        long_ext = "ext_" + "_".join([f"module{i:02d}" for i in range(40)])
        api = self._mock_property(
            "prop",
            [],
            data_elements=[{"id": "DE1", "attributes": {"name": long_de}}],
            extensions=[{"id": "EX1", "attributes": {"name": long_ext}}],
        )

        with tempfile.TemporaryDirectory() as tmp:
            export_root = Path(tmp) / "prop"
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                launchpy.extractProperty(api, folder=str(export_root))

            report_path = export_root / "__launchpy_shortened_paths__.txt"
            self.assertEqual(len(caught), 1)
            self.assertIs(caught[0].category, launchpy.ShortenedPathWarning)
            self.assertIn("2 paths were shortened", str(caught[0].message))
            self.assertIn(str(report_path), str(caught[0].message))
            de_files = list((export_root / "data_elements").glob("*.json"))
            ext_files = list((export_root / "extensions").glob("*.json"))
            self.assertEqual(len(de_files), 1)
            self.assertEqual(len(ext_files), 1)
            self.assertLess(len(str(de_files[0].resolve())), launchpy._WINDOWS_MAX_PATH)
            self.assertLess(len(str(ext_files[0].resolve())), launchpy._WINDOWS_MAX_PATH)
            report_text = report_path.read_text(encoding="utf-8")
            self.assertIn("[data_element]", report_text)
            self.assertIn("[extension]", report_text)

    def test_cli_extract_property_prints_aggregated_warning_in_yellow(self):
        long_de = "de_" + "_".join([f"segment{i:02d}" for i in range(40)])
        long_ext = "ext_" + "_".join([f"module{i:02d}" for i in range(40)])
        api = self._mock_property(
            "My Property",
            [],
            data_elements=[{"id": "DE1", "attributes": {"name": long_de}}],
            extensions=[{"id": "EX1", "attributes": {"name": long_ext}}],
        )
        shell = MainShell()
        shell.cid = "COexample"
        shell.org_name = "default"
        shell.properties = [{"id": "PRexample", "attributes": {"name": "My Property"}}]

        with tempfile.TemporaryDirectory() as tmp:
            export_root = Path(tmp) / "prop"
            with (
                patch("launchpy.Property", return_value=api),
                patch("launchpy.cli.__main__.console") as mock_console,
                warnings.catch_warnings(record=True) as leaked,
            ):
                warnings.simplefilter("always")
                shell.do_extract_property(f'"My Property" -f "{export_root}"')

            self.assertEqual(leaked, [])
            yellow_calls = [
                c for c in mock_console.print.call_args_list
                if c.kwargs.get("style") == "yellow"
            ]
            self.assertEqual(len(yellow_calls), 1)
            message = yellow_calls[0].args[0]
            self.assertIn("2 paths were shortened", message)
            self.assertIn(str(export_root / "__launchpy_shortened_paths__.txt"), message)
            self.assertIs(yellow_calls[0].kwargs.get("markup"), False)

    def test_cli_extract_properties_prints_aggregated_warning_in_yellow(self):
        shell = MainShell()
        shell.cid = "COexample"

        def fake_extract_properties(filter=None, publishedVersion=False):
            warnings.warn(
                "3 paths were shortened to respect Windows length limits. "
                "See 'prop_a\\__launchpy_shortened_paths__.txt' for details.",
                launchpy.ShortenedPathWarning,
            )

        with (
            patch("launchpy.extractProperties", side_effect=fake_extract_properties),
            patch("launchpy.cli.__main__.console") as mock_console,
            warnings.catch_warnings(record=True) as leaked,
        ):
            warnings.simplefilter("always")
            shell.do_extract_properties("")

        self.assertEqual(leaked, [])
        yellow_calls = [
            c for c in mock_console.print.call_args_list
            if c.kwargs.get("style") == "yellow"
        ]
        self.assertEqual(len(yellow_calls), 1)
        self.assertIn("3 paths were shortened", yellow_calls[0].args[0])
        self.assertIn("prop_a\\__launchpy_shortened_paths__.txt", yellow_calls[0].args[0])
        self.assertIs(yellow_calls[0].kwargs.get("markup"), False)

    def test_leading_slash_folder_is_prefixed_with_dot_on_windows(self):
        if os.name != "nt":
            self.skipTest("Leading-slash drive-relative path normalization applies on Windows")
        self.assertEqual(launchpy._normalize_export_folder("/repor/folder"), "./repor/folder")
        self.assertEqual(launchpy._normalize_export_folder("\\repor\\folder"), ".\\repor\\folder")
        self.assertEqual(launchpy._normalize_export_folder("./repor/folder"), "./repor/folder")
        self.assertEqual(launchpy._normalize_export_folder("C:/repor/folder"), "C:/repor/folder")
        self.assertEqual(
            launchpy._normalize_export_folder("//server/share/folder"),
            "//server/share/folder",
        )

        api = self._mock_property(
            "My Property",
            [],
            data_elements=[{"id": "DE1", "attributes": {"name": "Page Name"}}],
        )
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                launchpy.extractProperty(api, folder="/repor/folder")
            finally:
                os.chdir(original_cwd)
            expected_file = Path(tmp) / "repor" / "folder" / "data_elements" / "page_name.json"
            self.assertTrue(expected_file.exists())

    def test_cli_extract_property_normalizes_leading_slash_folder(self):
        if os.name != "nt":
            self.skipTest("Leading-slash drive-relative path normalization applies on Windows")
        api = self._mock_property("My Property", [])
        shell = MainShell()
        shell.cid = "COexample"
        shell.org_name = "default"
        shell.properties = [{"id": "PRexample", "attributes": {"name": "My Property"}}]

        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                with (
                    patch("launchpy.Property", return_value=api),
                    patch("launchpy.cli.__main__.console") as mock_console,
                ):
                    shell.do_extract_property('"My Property" -f /repor/folder')
            finally:
                os.chdir(original_cwd)
            self.assertTrue((Path(tmp) / "repor" / "folder" / "data_elements").is_dir())
            green_calls = [
                c for c in mock_console.print.call_args_list
                if c.kwargs.get("style") == "green"
            ]
            self.assertEqual(len(green_calls), 1)
            self.assertIn("./repor/folder", green_calls[0].args[0])

    def test_rule_is_not_shortened_when_actual_component_paths_fit_max_path(self):
        rule_name = "acdl_bmw___all___forms___dlp___0050___forms_workaround_hardcode_g60e_wl1"
        rule_url = "https://reactor.adobe.io/rules/RLbmw/rule_components"
        rule = {
            "id": "RLbmw",
            "attributes": {"name": rule_name},
            "relationships": {"rule_components": {"links": {"related": rule_url}}},
        }
        components = [
            {
                "id": "RC1",
                "attributes": {
                    "name": "Adobe Experience Platform Web SDK - Send event - aepxdm_formfieldclick"
                },
            }
        ]
        api = self._mock_property("acdl_base", [rule])
        client_cm = self._mock_async_client({rule_url: components})

        with tempfile.TemporaryDirectory() as tmp:
            # Pad the parent path to ~80 chars so the old preemptive 110-char reservation
            # would have shortened the 72-char rule name, while actual paths (~228 chars) fit.
            pad_len = max(0, 80 - len(str(Path(tmp).resolve())) - len("\\Repo\\acdl_base") - 1)
            base_dir = Path(tmp) / ("p" * pad_len) if pad_len > 0 else Path(tmp)
            export_root = base_dir / "Repo" / "acdl_base"
            with (
                patch("launchpy.httpx.AsyncClient", return_value=client_cm),
                warnings.catch_warnings(record=True) as caught,
            ):
                warnings.simplefilter("always")
                launchpy.extractProperty(api, folder=str(export_root))

            self.assertEqual(caught, [])
            self.assertFalse((export_root / "__launchpy_shortened_paths__.txt").exists())
            expected_file = (
                export_root
                / rule_name
                / "adobe_experience_platform_web_sdk___send_event___aepxdm_formfieldclick.json"
            )
            self.assertTrue(expected_file.exists())
            self.assertLess(len(str(expected_file.resolve())), launchpy._WINDOWS_MAX_PATH)

    def test_oversized_component_shortens_only_component_when_rule_folder_fits(self):
        rule_name = "acdl_bmw___all___forms___dlp___0050___forms_workaround_hardcode_g60e_wl1"
        rule_url = "https://reactor.adobe.io/rules/RLmix/rule_components"
        rule = {
            "id": "RLmix",
            "attributes": {"name": rule_name},
            "relationships": {"rule_components": {"links": {"related": rule_url}}},
        }
        huge_component_name = "custom_code_" + "_".join([f"token{i:02d}" for i in range(30)])
        components = [
            {"id": "RCnormal", "attributes": {"name": "Core - Custom Code"}},
            {"id": "RChuge", "attributes": {"name": huge_component_name}},
        ]
        api = self._mock_property("acdl_base", [rule])
        client_cm = self._mock_async_client({rule_url: components})

        with tempfile.TemporaryDirectory() as tmp:
            export_root = Path(tmp) / "Repo" / "acdl_base"
            with (
                patch("launchpy.httpx.AsyncClient", return_value=client_cm),
                warnings.catch_warnings(record=True) as caught,
            ):
                warnings.simplefilter("always")
                launchpy.extractProperty(api, folder=str(export_root))

            self.assertEqual(len(caught), 1)
            self.assertIn("1 path was shortened", str(caught[0].message))
            rule_dir = export_root / rule_name
            self.assertTrue(rule_dir.is_dir())
            self.assertTrue((rule_dir / "core___custom_code.json").exists())
            json_files = list(rule_dir.glob("*.json"))
            self.assertEqual(len(json_files), 2)
            for f in json_files:
                self.assertLess(len(str(f.resolve())), launchpy._WINDOWS_MAX_PATH)
            report_text = (export_root / "__launchpy_shortened_paths__.txt").read_text(
                encoding="utf-8"
            )
            self.assertIn("[rule_component]", report_text)
            self.assertNotIn("[rule]", report_text)


if __name__ == "__main__":
    unittest.main()
