from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from rich.console import Console

from launchpy.cli.__main__ import MainShell, SynchronizerCLI
from launchpy.config import config_objects, headers
from launchpy.launchpy import Translator
from launchpy.property import Property
from launchpy.synchronizer import Synchronizer


def component(kind: str, identifier: str, enabled: bool) -> dict:
    data = {
        "id": identifier,
        "type": kind,
        "attributes": {
            "name": "Sample component",
            "enabled": enabled,
            "published": False,
            "revision_number": 2,
        },
        "links": {
            "self": "https://example.invalid/" + identifier,
            "origin": "https://example.invalid/" + identifier,
        },
        "relationships": {
            "rule_components": {"links": {"related": "mock:components"}},
        },
    }
    if kind == "data_elements":
        data["attributes"].update(
            settings="{}",
            delegate_descriptor_id="core::dataElements::custom-code",
            storage_duration="pageview",
            force_lower_case=False,
            default_value="",
            clean_text=False,
        )
        data["relationships"]["extension"] = {
            "data": {"id": "EXbase", "type": "extensions"},
        }
    return data


class SynchronizerTests(unittest.TestCase):
    def make_sync(
        self, kind: str, source_enabled: bool = False, target_enabled: bool = True
    ) -> tuple[Synchronizer, dict, dict]:
        prefix = "RL" if kind == "rules" else "DE"
        source = component(kind, prefix + "base", source_enabled)
        target = component(kind, prefix + "target", target_enabled)
        key = "rules" if kind == "rules" else "dataElements"
        source_api = Mock(spec=Property)
        source_api.connector = Mock()
        target_api = Mock(spec=Property)
        source_api.getRessource.return_value = {"data": []}
        target_api.getRessource.return_value = {"data": []}
        source_api.getRevisions.return_value = [source]
        target_api.getRevisions.return_value = [target]
        source_api.getLatestPublishedVersion.return_value = source
        target_api.getLatestPublishedVersion.return_value = target
        target_api.updateDataElement.side_effect = (
            lambda dataElement_id, attr_dict: self.updated(target, attr_dict)
        )
        target_api.updateRule.side_effect = (
            lambda rule_id, attr_dict: self.updated(target, attr_dict)
        )
        sync = Synchronizer.__new__(Synchronizer)
        sync.base = {
            "name": "Base",
            "api": source_api,
            "rules": [],
            "dataElements": [],
            "extensions": [],
        }
        sync.base[key] = [source]
        sync.targets = {
            "Target": {
                "api": target_api,
                "rules": [],
                "dataElements": [],
                "libraryStack": {"rules": [], "dataElements": [], "extensions": []},
            },
        }
        sync.targets["Target"][key] = [target]
        sync.target_configs = {}
        sync._base_lock = threading.Lock()
        sync._target_locks = {"Target": threading.Lock()}
        sync.translator = Translator()
        sync.translator.setBaseExtensions(
            [{"id": "EXbase", "attributes": {"name": "core"}}], "Base"
        )
        sync.translator.extendExtensions(
            [{"id": "EXtarget", "attributes": {"name": "core"}}], "Target"
        )
        sync.translator.setBaseRules(sync.base["rules"], "Base")
        sync.translator.extendRules(sync.targets["Target"]["rules"], "Target")
        return sync, source, target

    @staticmethod
    def updated(target: dict, attributes: dict) -> dict:
        result = deepcopy(target)
        result["attributes"].update(attributes)
        return result

    def test_created_data_element_update_uses_api_attributes_and_tracks_response(self):
        for source_enabled in (False, True):
            with self.subTest(source_enabled=source_enabled):
                sync, source, created = self.make_sync(
                    "data_elements", source_enabled, not source_enabled
                )
                target = sync.targets["Target"]
                target["dataElements"] = []
                api = target["api"]
                api.createDataElement.return_value = created
                attributes = {
                    "name": source["attributes"]["name"],
                    "enabled": source_enabled,
                    "delegate_descriptor_id": source["attributes"]["delegate_descriptor_id"],
                    "storage_duration": source["attributes"]["storage_duration"],
                    "force_lower_case": source["attributes"]["force_lower_case"],
                    "clean_text": source["attributes"]["clean_text"],
                    "settings": source["attributes"]["settings"],
                    "default_value": source["attributes"]["default_value"],
                }
                updated = self.updated(created, attributes)
                updated["attributes"]["revision_number"] += 1
                api.updateDataElement.side_effect = None
                api.updateDataElement.return_value = updated

                result = sync.syncComponent(componentId=source["id"], forceCreation=True)

                api.updateDataElement.assert_called_once_with(
                    dataElement_id=created["id"], attr_dict=attributes
                )
                self.assertEqual(
                    result,
                    {"Target": 'Data element "Sample component" created in "Target".'},
                )
                self.assertEqual(len(target["dataElements"]), 1)
                self.assertEqual(len(target["libraryStack"]["dataElements"]), 1)
                self.assertIs(target["dataElements"][0], updated)
                self.assertIs(target["libraryStack"]["dataElements"][0], updated)
                self.assertIs(created["attributes"]["enabled"], not source_enabled)
                self.assertEqual(
                    sync.checkComponentSync(componentId=source["id"])["Target"], "Similar"
                )

    def test_created_data_element_needs_no_update_when_enabled_state_matches(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                sync, source, created = self.make_sync("data_elements", enabled, enabled)
                target = sync.targets["Target"]
                target["dataElements"] = []
                api = target["api"]
                api.createDataElement.return_value = created

                sync.syncComponent(componentId=source["id"], forceCreation=True)

                api.updateDataElement.assert_not_called()
                self.assertEqual(target["dataElements"], [created])
                self.assertEqual(target["libraryStack"]["dataElements"], [created])

    def test_created_data_element_update_failure_is_not_cached_as_success(self):
        sync, source, created = self.make_sync("data_elements")
        target = sync.targets["Target"]
        target["dataElements"] = []
        api = target["api"]
        api.createDataElement.return_value = created
        api.updateDataElement.side_effect = RuntimeError("Data element update failed")

        with self.assertRaisesRegex(RuntimeError, "Data element update failed"):
            sync.syncComponent(componentId=source["id"], forceCreation=True)

        self.assertEqual(target["dataElements"], [])
        self.assertEqual(target["libraryStack"]["dataElements"], [])

    def test_enabled_mismatches_are_reported_in_all_comparison_modes(self):
        for kind, label in (("rules", "Rule"), ("data_elements", "Data Element")):
            for enabled in (False, True):
                for published in (False, True):
                    for exclude_similar in (False, True):
                        with self.subTest(
                            kind=kind, enabled=enabled, published=published,
                            exclude_similar=exclude_similar,
                        ):
                            sync, source, target = self.make_sync(
                                kind, enabled, not enabled
                            )
                            result = sync.checkComponentSync(
                                componentId=source["id"],
                                publishedVersion=published,
                                excludeSimilar=exclude_similar,
                            )
                            self.assertEqual(
                                result["Target"], f"{label} enabled status is different"
                            )

    def test_matching_components_preserve_similar_and_exclude_similar_results(self):
        for kind in ("rules", "data_elements"):
            for published in (False, True):
                for exclude_similar in (False, True):
                    with self.subTest(
                        kind=kind, published=published, exclude_similar=exclude_similar,
                    ):
                        sync, source, target = self.make_sync(kind, False, False)
                        result = sync.checkComponentSync(
                            componentId=source["id"],
                            publishedVersion=published,
                            excludeSimilar=exclude_similar,
                        )
                        self.assertEqual(result["Target"], "" if exclude_similar else "Similar")

    def test_data_element_comparison_retains_all_differences(self):
        sync, source, target = self.make_sync("data_elements")
        source["attributes"]["published"] = True
        target["attributes"]["settings"] = '{"different": true}'
        result = sync.checkComponentSync(componentId=source["id"], publishedVersion=True)
        self.assertEqual(
            result["Target"],
            "Data Element enabled status is different,"
            "Data Element published status is different,"
            "Data Element settings are different",
        )

    def test_data_element_published_difference_is_not_overwritten_by_similar_settings(self):
        sync, source, target = self.make_sync("data_elements", False, False)
        source["attributes"]["published"] = True
        result = sync.checkComponentSync(componentId=source["id"], publishedVersion=True)
        self.assertEqual(result["Target"], "Data Element published status is different")

    def test_comparison_reports_enabled_difference_when_target_has_no_published_revision(self):
        for kind, label, suffix in (
            ("rules", "Rule", " (not published)"),
            ("data_elements", "Data Element", " (draft)"),
        ):
            with self.subTest(kind=kind):
                sync, source, target = self.make_sync(kind)
                sync.targets["Target"]["api"].getLatestPublishedVersion.side_effect = (
                    IndexError("No published revision")
                )
                result = sync.checkComponentSync(
                    componentId=source["id"], publishedVersion=True
                )
                self.assertEqual(
                    result["Target"], f"{label} enabled status is different{suffix}"
                )

    def test_library_dry_run_reports_enabled_differences(self):
        for kind, label in (("rules", "Rule"), ("data_elements", "Data Element")):
            for published in (False, True):
                with self.subTest(kind=kind, published=published):
                    sync, source, target = self.make_sync(kind)
                    api = sync.base["api"]
                    api.getLibraries.return_value = [
                        {"id": "LBbase", "attributes": {"name": "Base library"}},
                    ]
                    api.getRule.return_value = source
                    api.getDataElement.return_value = source
                    library = Mock()
                    library.getFullLibrary.return_value = {
                        "rules": [source] if kind == "rules" else [],
                        "data_elements": [source] if kind == "data_elements" else [],
                        "extensions": [],
                    }
                    with patch("launchpy.synchronizer.Library", return_value=library):
                        result = sync.syncFromLibrary(
                            library="LBbase", dryRun=True, publishedVersion=published
                        )
                    self.assertEqual(
                        result[source["attributes"]["name"]]["Target"],
                        f"{label} enabled status is different",
                    )
                    sync.targets["Target"]["api"].updateRule.assert_not_called()
                    sync.targets["Target"]["api"].updateDataElement.assert_not_called()

    def test_bulk_sync_defaults_to_including_disabled_components(self):
        for kind in ("rules", "data_elements"):
            for options in ({}, {"ignoreDisabled": False}):
                with self.subTest(kind=kind, options=options):
                    sync, source, target = self.make_sync(kind)
                    method = sync.syncRules if kind == "rules" else sync.syncDataElements
                    result = method(**options)
                    self.assertIn("Target", result[source["attributes"]["name"]])
                    update = (
                        sync.targets["Target"]["api"].updateRule
                        if kind == "rules"
                        else sync.targets["Target"]["api"].updateDataElement
                    )
                    self.assertIs(update.call_args.kwargs["attr_dict"]["enabled"], False)

    def test_bulk_sync_ignores_disabled_components_without_touching_targets(self):
        for kind in ("rules", "data_elements"):
            for force_creation in (False, True):
                for target_exists in (False, True):
                    with self.subTest(
                        kind=kind, force_creation=force_creation,
                        target_exists=target_exists,
                    ):
                        sync, source, target = self.make_sync(kind)
                        if not target_exists:
                            key = "rules" if kind == "rules" else "dataElements"
                            sync.targets["Target"][key] = []
                        method = sync.syncRules if kind == "rules" else sync.syncDataElements
                        result = method(ignoreDisabled=True, forceCreation=force_creation)
                        self.assertEqual(result, {source["attributes"]["name"]: {}})
                        self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])
                        self.assertEqual(sync.base["api"].mock_calls, [])
                        self.assertEqual(
                            sync.targets["Target"]["libraryStack"],
                            {"rules": [], "dataElements": [], "extensions": []},
                        )

    def test_bulk_sync_only_updates_enabled_components_in_a_mixed_batch(self):
        for kind in ("rules", "data_elements"):
            with self.subTest(kind=kind):
                sync, source, target = self.make_sync(kind)
                key = "rules" if kind == "rules" else "dataElements"
                enabled_source = deepcopy(source)
                enabled_source["id"] += "enabled"
                enabled_source["attributes"].update(name="Enabled component", enabled=True)
                enabled_target = deepcopy(target)
                enabled_target["id"] += "enabled"
                enabled_target["attributes"].update(name="Enabled component", enabled=False)
                sync.base[key].append(enabled_source)
                sync.targets["Target"][key].append(enabled_target)
                api = sync.targets["Target"]["api"]
                update = api.updateRule if kind == "rules" else api.updateDataElement
                update.side_effect = lambda **kwargs: self.updated(
                    enabled_target, kwargs["attr_dict"]
                )
                method = sync.syncRules if kind == "rules" else sync.syncDataElements
                result = method(ignoreDisabled=True)
                self.assertEqual(result[source["attributes"]["name"]], {})
                self.assertIn("Target", result["Enabled component"])
                update.assert_called_once()
                self.assertIs(update.call_args.kwargs["attr_dict"]["enabled"], True)

    def test_bulk_sync_still_syncs_enabled_components_to_disabled_targets(self):
        for kind in ("rules", "data_elements"):
            with self.subTest(kind=kind):
                sync, source, target = self.make_sync(kind, True, False)
                method = sync.syncRules if kind == "rules" else sync.syncDataElements
                result = method(ignoreDisabled=True)
                self.assertIn("Target", result[source["attributes"]["name"]])
                key = "rules" if kind == "rules" else "dataElements"
                self.assertIs(
                    sync.targets["Target"][key][0]["attributes"]["enabled"], True
                )

    def test_bulk_sync_only_updates_disabled_components_in_a_mixed_batch(self):
        for kind in ("rules", "data_elements"):
            with self.subTest(kind=kind):
                sync, source, target = self.make_sync(kind)
                key = "rules" if kind == "rules" else "dataElements"
                enabled_source = deepcopy(source)
                enabled_source["id"] += "enabled"
                enabled_source["attributes"].update(name="Enabled component", enabled=True)
                enabled_target = deepcopy(target)
                enabled_target["id"] += "enabled"
                enabled_target["attributes"].update(name="Enabled component", enabled=False)
                sync.base[key].append(enabled_source)
                sync.targets["Target"][key].append(enabled_target)
                api = sync.targets["Target"]["api"]
                update = api.updateRule if kind == "rules" else api.updateDataElement
                method = sync.syncRules if kind == "rules" else sync.syncDataElements

                result = method(ignoreEnabled=True)

                self.assertIn("Target", result[source["attributes"]["name"]])
                self.assertEqual(result["Enabled component"], {})
                update.assert_called_once()
                self.assertIs(update.call_args.kwargs["attr_dict"]["enabled"], False)
                self.assertEqual(
                    [item["attributes"]["name"] for item in
                     sync.targets["Target"]["libraryStack"][key]],
                    [source["attributes"]["name"]],
                )

    def test_ignore_enabled_filters_selected_revision_in_sync_and_dry_runs(self):
        for kind in ("rules", "data_elements"):
            for published in (False, True):
                for selected_enabled in (False, True):
                    for dry_run in (False, True):
                        with self.subTest(
                            kind=kind, published=published,
                            selected_enabled=selected_enabled, dry_run=dry_run,
                        ):
                            current_enabled = (
                                not selected_enabled if published else selected_enabled
                            )
                            sync, source, _ = self.make_sync(
                                kind, current_enabled, not selected_enabled
                            )
                            revision = deepcopy(source)
                            revision["id"] += "published"
                            revision["attributes"].update(
                                enabled=selected_enabled, published=True
                            )
                            sync.base["api"].getLatestPublishedVersion.return_value = revision
                            method = (
                                sync.syncRules if kind == "rules"
                                else sync.syncDataElements
                            )

                            result = method(
                                ignoreEnabled=True, publishedVersion=published,
                                dryRun=dry_run, forceCreation=True,
                            )[source["attributes"]["name"]]

                            api = sync.targets["Target"]["api"]
                            if selected_enabled:
                                self.assertEqual(api.mock_calls, [])
                                if dry_run:
                                    self.assertIs(result["base-enabled"], True)
                                    self.assertEqual(
                                        result["Target"],
                                        "Component is enabled and will be ignored during synchronization",
                                    )
                                else:
                                    self.assertEqual(result, {})
                            elif dry_run:
                                self.assertIs(result["base-enabled"], False)
                                self.assertIn("enabled status is different", result["Target"])
                            else:
                                update = (
                                    api.updateRule if kind == "rules"
                                    else api.updateDataElement
                                )
                                update.assert_called_once()
                                self.assertIs(
                                    update.call_args.kwargs["attr_dict"]["enabled"], False
                                )
                            if dry_run:
                                api.updateRule.assert_not_called()
                                api.updateDataElement.assert_not_called()
                                api.createRule.assert_not_called()
                                api.createDataElement.assert_not_called()

    def test_bulk_sync_rejects_conflicting_state_filters(self):
        for kind in ("rules", "data_elements"):
            with self.subTest(kind=kind):
                sync, _, _ = self.make_sync(kind)
                method = sync.syncRules if kind == "rules" else sync.syncDataElements
                with self.assertRaisesRegex(ValueError, "ignoreDisabled.*ignoreEnabled"):
                    method(ignoreDisabled=True, ignoreEnabled=True)
                self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])
                self.assertEqual(sync.base["api"].mock_calls, [])

    def test_bulk_sync_filters_the_selected_published_revision(self):
        for kind in ("rules", "data_elements"):
            for published_enabled in (False, True):
                with self.subTest(kind=kind, published_enabled=published_enabled):
                    sync, source, target = self.make_sync(
                        kind, not published_enabled, not published_enabled
                    )
                    revision = deepcopy(source)
                    revision["id"] += "revision"
                    revision["attributes"]["enabled"] = published_enabled
                    revision["attributes"]["published"] = True
                    sync.base["api"].getLatestPublishedVersion.return_value = revision
                    method = sync.syncRules if kind == "rules" else sync.syncDataElements
                    result = method(ignoreDisabled=True, publishedVersion=True)
                    sync.base["api"].getRevisions.assert_called_once_with(source)
                    if published_enabled:
                        self.assertIn("Target", result[source["attributes"]["name"]])
                    else:
                        self.assertEqual(result[source["attributes"]["name"]], {})
                        self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])

    def test_bulk_published_sync_warns_and_skips_unpublished_components(self):
        for kind, label in (("rules", "rule"), ("data_elements", "data element")):
            for ignore_disabled in (False, True):
                for include_published in (False, True):
                    with self.subTest(
                        kind=kind, ignore_disabled=ignore_disabled,
                        include_published=include_published,
                    ):
                        sync, source, target = self.make_sync(kind, True, False)
                        key = "rules" if kind == "rules" else "dataElements"
                        source_api = sync.base["api"]
                        source_api.name = "Base"
                        source_api.getRevisions.side_effect = lambda item: [item]
                        source_api.getLatestPublishedVersion.side_effect = (
                            lambda revisions: Property.getLatestPublishedVersion(
                                source_api, revisions
                            )
                        )
                        target_api = sync.targets["Target"]["api"]
                        expected = {source["attributes"]["name"]: {}}
                        if include_published:
                            published_source = deepcopy(source)
                            published_source["id"] += "published"
                            published_source["attributes"].update(
                                name="Published component", published=True
                            )
                            published_target = deepcopy(target)
                            published_target["id"] += "published"
                            published_target["attributes"]["name"] = "Published component"
                            sync.base[key].append(published_source)
                            sync.targets["Target"][key].append(published_target)
                            update = (
                                target_api.updateRule
                                if kind == "rules"
                                else target_api.updateDataElement
                            )
                            update.side_effect = lambda **kwargs: self.updated(
                                published_target, kwargs["attr_dict"]
                            )
                            expected["Published component"] = {
                                "Target": f'{label.capitalize()} "Published component" '
                                'updated in "Target".'
                            }
                        method = sync.syncRules if kind == "rules" else sync.syncDataElements

                        with patch("builtins.print") as output:
                            result = method(
                                publishedVersion=True, forceCreation=True,
                                ignoreDisabled=ignore_disabled,
                            )

                        self.assertEqual(result, expected)
                        output.assert_called_once()
                        warning = output.call_args.args[0]
                        for detail in (
                            "Warning", label, source["attributes"]["name"], source["id"],
                            "Base", "Target", "no published version",
                        ):
                            self.assertIn(detail, warning)
                        self.assertIs(sync.targets["Target"][key][0], target)
                        self.assertIs(target["attributes"]["enabled"], False)
                        if include_published:
                            update.assert_called_once()
                            id_key = "rule_id" if kind == "rules" else "dataElement_id"
                            self.assertEqual(
                                update.call_args.kwargs[id_key], published_target["id"]
                            )
                        else:
                            self.assertEqual(target_api.mock_calls, [])
                        self.assertEqual(
                            [
                                item["attributes"]["name"]
                                for item in sync.targets["Target"]["libraryStack"][key]
                            ],
                            ["Published component"] if include_published else [],
                        )

    def test_bulk_published_sync_routes_warnings_and_preserves_plain_print(self):
        for kind in ("rules", "data_elements"):
            messages = []
            for use_callback in (False, True):
                with self.subTest(kind=kind, use_callback=use_callback):
                    sync, source, target = self.make_sync(kind)
                    sync.base["api"].getLatestPublishedVersion.side_effect = IndexError(
                        "No published version"
                    )
                    method = sync.syncRules if kind == "rules" else sync.syncDataElements
                    callback = Mock()
                    kwargs = {"warningHandler": callback} if use_callback else {}
                    with patch("builtins.print") as output:
                        result = method(publishedVersion=True, **kwargs)

                    self.assertEqual(result, {source["attributes"]["name"]: {}})
                    self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])
                    handler = callback if use_callback else output
                    handler.assert_called_once()
                    messages.append(handler.call_args.args[0])
                    if use_callback:
                        output.assert_not_called()
                    else:
                        callback.assert_not_called()
            self.assertEqual(messages[0], messages[1])
            self.assertTrue(messages[0].startswith("Warning: "))

    def test_cli_bulk_sync_renders_unpublished_warnings_in_yellow(self):
        for kind, command in (
            ("rules", "do_sync_rules"),
            ("data_elements", "do_sync_data_elements"),
        ):
            for verbose in ("", " -v"):
                with self.subTest(kind=kind, verbose=verbose):
                    sync, source, target = self.make_sync(kind)
                    source["attributes"]["name"] = "[red]Sample component[/red]"
                    sync.base["api"].getLatestPublishedVersion.side_effect = IndexError(
                        "No published version"
                    )
                    shell = SynchronizerCLI(sync)
                    output = StringIO()
                    cli_console = Console(
                        file=output, force_terminal=True, color_system="standard",
                        width=1000,
                    )
                    with (
                        patch("launchpy.cli.__main__.console", cli_console),
                        patch("builtins.print") as plain_print,
                    ):
                        getattr(shell, command)("-p" + verbose)

                    label = "rule" if kind == "rules" else "data element"
                    message = (
                        f'Warning: The {label} "{source["attributes"]["name"]}" '
                        'in base property "Base" has no published version. '
                        'Skipping synchronization to target properties: Target.'
                    )
                    self.assertEqual(output.getvalue(), f"\x1b[33m{message}\x1b[0m\n")
                    plain_print.assert_not_called()
                    self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])

    def test_single_published_sync_still_raises_for_unpublished_components(self):
        for kind in ("rules", "data_elements"):
            with self.subTest(kind=kind):
                sync, source, target = self.make_sync(kind)
                source_api = sync.base["api"]
                source_api.name = "Base"
                source_api.getLatestPublishedVersion.side_effect = (
                    lambda revisions: Property.getLatestPublishedVersion(
                        source_api, revisions
                    )
                )

                with patch("builtins.print") as output:
                    with self.assertRaisesRegex(IndexError, "no published version"):
                        sync.syncComponent(
                            componentId=source["id"], publishedVersion=True
                        )

                output.assert_not_called()
                self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])

    def test_bulk_published_sync_does_not_hide_unrelated_index_errors(self):
        for kind in ("rules", "data_elements"):
            for failure_stage in ("revisions", "target"):
                with self.subTest(kind=kind, failure_stage=failure_stage):
                    sync, source, target = self.make_sync(kind)
                    if failure_stage == "revisions":
                        sync.base["api"].getRevisions.side_effect = IndexError(
                            "Unrelated failure"
                        )
                    else:
                        api = sync.targets["Target"]["api"]
                        update = api.updateRule if kind == "rules" else api.updateDataElement
                        update.side_effect = IndexError("Unrelated failure")
                    method = sync.syncRules if kind == "rules" else sync.syncDataElements

                    with patch("builtins.print") as output:
                        with self.assertRaisesRegex(IndexError, "Unrelated failure"):
                            method(publishedVersion=True)

                    output.assert_not_called()

    def test_bulk_sync_keeps_regex_filtering(self):
        for kind in ("rules", "data_elements"):
            with self.subTest(kind=kind):
                sync, source, target = self.make_sync(kind, True, False)
                method = sync.syncRules if kind == "rules" else sync.syncDataElements
                self.assertEqual(method(regex="Does not match", ignoreDisabled=True), {})
                self.assertEqual(sync.targets["Target"]["api"].mock_calls, [])


class SynchronizerCLITests(unittest.TestCase):
    def test_cli_library_dry_run_renders_results_table_without_syncing(self):
        results = {
            "[b]Library rule[/b]": {
                "base-enabled": True,
                "base-published": False,
                "Target": "Similar",
            },
            "Library data element": {
                "base-enabled": False,
                "base-published": True,
                "Target": "Data Element enabled status is different",
            },
            "Library extension": {
                "base-enabled": True,
                "base-published": True,
                "Target": "Extension settings are different",
            },
        }
        for arguments, linked, published in (
            ('-n "Base library" -dr', True, False),
            ("-id LBbase --dry_run True -p True", False, True),
        ):
            for comparison in (results, {}):
                with self.subTest(arguments=arguments, empty=not comparison):
                    sync = Mock(spec=Synchronizer)
                    api = Mock(spec=Property)
                    sync.base = {"name": "Base", "api": api}
                    sync.targets = {"Target": {}}
                    api.getLibraries.return_value = [
                        {"id": "LBbase", "attributes": {"name": "Base library"}},
                    ]
                    library = api.getLibrary.return_value
                    library.id = "LBbase"
                    library.state = "published"
                    sync.__checkLibrarySync__.return_value = comparison
                    output = StringIO()
                    cli_console = Console(file=output, width=200, color_system=None)

                    with patch("launchpy.cli.__main__.console", cli_console):
                        SynchronizerCLI(sync).do_sync_from_library(arguments)

                    rendered = output.getvalue()
                    self.assertIn("Dry Run Results", rendered)
                    for column in (
                        "Component Name", "base-enabled", "base-published", "Target",
                    ):
                        self.assertIn(column, rendered)
                    for name, statuses in comparison.items():
                        self.assertIn(name, rendered)
                        self.assertIn(statuses["Target"], rendered)
                    if comparison:
                        self.assertIn("True", rendered)
                        self.assertIn("False", rendered)
                    self.assertNotIn("(!) Error:", rendered)
                    sync.__checkLibrarySync__.assert_called_once_with(
                        library="LBbase", state="published", excludeSimilar=False,
                        libraryLinked=linked, publishedVersion=published,
                    )
                    self.assertEqual(len(sync.mock_calls), 1)
                    library.getRules.assert_not_called()
                    library.getDataElements.assert_not_called()
                    library.getExtensions.assert_not_called()

    def test_state_filters_accept_optional_boolean_and_bare_flags(self):
        options = (
            ("", False, False),
            ("-i", True, False),
            ("--ignore_disabled", True, False),
            ("-i True", True, False),
            ("--ignore_disabled true", True, False),
            ("-i False", False, False),
            ("--ignore_disabled false", False, False),
            ("--ignore_disabled=False", False, False),
            ("-I", False, True),
            ("--ignore_enabled", False, True),
            ("-I True", False, True),
            ("--ignore_enabled true", False, True),
            ("-I False", False, False),
            ("--ignore_enabled false", False, False),
            ("--ignore_enabled=False", False, False),
        )
        for command, method_name in (
            ("do_sync_rules", "syncRules"),
            ("do_sync_data_elements", "syncDataElements"),
        ):
            for arguments, ignore_disabled, ignore_enabled in options:
                with self.subTest(command=command, arguments=arguments):
                    sync = Mock(spec=Synchronizer)
                    sync.base = {"name": "Base"}
                    method = getattr(sync, method_name)
                    method.return_value = {}
                    shell = SynchronizerCLI(sync)
                    with patch("launchpy.cli.__main__.console") as console:
                        getattr(shell, command)(arguments + " -r Sample -c -p")
                    method.assert_called_once_with(
                        regex="Sample", forceCreation=True, publishedVersion=True,
                        ignoreDisabled=ignore_disabled, ignoreEnabled=ignore_enabled,
                        dryRun=False,
                        warningHandler=shell._print_warning,
                    )
                    console.print.assert_not_called()

    def test_cli_rejects_conflicting_state_filters_without_syncing(self):
        for command, method_name in (
            ("do_sync_rules", "syncRules"),
            ("do_sync_data_elements", "syncDataElements"),
        ):
            for arguments in ("-i -I", "--ignore_enabled --ignore_disabled"):
                with self.subTest(command=command, arguments=arguments):
                    sync = Mock(spec=Synchronizer)
                    sync.base = {"name": "Base"}
                    with patch("sys.stderr", new_callable=StringIO) as stderr:
                        getattr(SynchronizerCLI(sync), command)(arguments)
                    getattr(sync, method_name).assert_not_called()
                    self.assertIn("not allowed with argument", stderr.getvalue())

    def test_bulk_sync_dry_run_checks_without_mutating_targets(self):
        helper = SynchronizerTests()
        for kind, method_name in (
            ("rules", "syncRules"),
            ("data_elements", "syncDataElements"),
        ):
            with self.subTest(kind=kind):
                sync, source, _ = helper.make_sync(kind, False, True)
                method = getattr(sync, method_name)

                result = method(dryRun=True)
                self.assertIn(source["attributes"]["name"], result)
                self.assertIs(result[source["attributes"]["name"]]["base-enabled"], False)
                self.assertIn("enabled status is different", result[source["attributes"]["name"]]["Target"])

                ignored = method(dryRun=True, ignoreDisabled=True)
                self.assertEqual(
                    ignored[source["attributes"]["name"]]["Target"],
                    "Component is disabled and will be ignored during synchronization",
                )
                sync.targets["Target"]["api"].updateRule.assert_not_called()
                sync.targets["Target"]["api"].updateDataElement.assert_not_called()

        sync, _, _ = helper.make_sync("rules", True, True)
        ext_source = {
            "id": "EXbase",
            "type": "extensions",
            "attributes": {
                "name": "core",
                "version": "1.0.0",
                "settings": "{}",
                "delegate_descriptor_id": "core::extensionConfiguration::config",
                "published": True,
                "enabled": True,
            },
            "relationships": {"extension_package": {"data": {"id": "EPcore"}}},
            "meta": {},
        }
        ext_target = deepcopy(ext_source)
        ext_target["id"] = "EXtarget"
        ext_target["attributes"]["settings"] = '{"different": true}'
        sync.base["extensions"] = [ext_source]
        sync.targets["Target"]["extensions"] = [ext_target]
        ext_result = sync.syncExtensions(dryRun=True)
        self.assertEqual(ext_result["core"]["Target"], "Extension settings are different")
        sync.targets["Target"]["api"].updateExtension.assert_not_called()
        sync.targets["Target"]["api"].createExtension.assert_not_called()

    def test_bulk_sync_warning_handler_accepts_positional_argument(self):
        helper = SynchronizerTests()
        for kind, method_name in (
            ("rules", "syncRules"),
            ("data_elements", "syncDataElements"),
        ):
            with self.subTest(kind=kind):
                sync, source, _ = helper.make_sync(kind)
                sync.base["api"].getLatestPublishedVersion.side_effect = IndexError(
                    "No published version"
                )
                callback = Mock()
                result = getattr(sync, method_name)(None, False, True, False, True, callback)
                self.assertEqual(result, {source["attributes"]["name"]: {}})
                callback.assert_called_once()

    def test_cli_dry_run_escapes_rich_markup_in_table(self):
        helper = SynchronizerTests()
        for kind, command in (
            ("rules", "do_sync_rules"),
            ("data_elements", "do_sync_data_elements"),
        ):
            with self.subTest(kind=kind):
                sync, source, _ = helper.make_sync(kind, True, True)
                bracket_name = "[b]Sample[/i]"
                source["attributes"]["name"] = bracket_name
                key = "rules" if kind == "rules" else "dataElements"
                sync.targets["Target"][key] = []
                shell = SynchronizerCLI(sync)
                output = StringIO()
                cli_console = Console(file=output, width=200, color_system=None)
                with patch("launchpy.cli.__main__.console", cli_console):
                    getattr(shell, command)("-dr")
                rendered = output.getvalue()
                self.assertIn("Dry Run Results", rendered)
                self.assertIn(bracket_name, rendered)
                self.assertNotIn("(!) Error:", rendered)

    def test_cli_dry_run_published_skips_unpublished_rows_in_table(self):
        helper = SynchronizerTests()
        for kind, command in (
            ("rules", "do_sync_rules"),
            ("data_elements", "do_sync_data_elements"),
        ):
            with self.subTest(kind=kind):
                sync, source, target = helper.make_sync(kind, True, False)
                key = "rules" if kind == "rules" else "dataElements"
                published_source = deepcopy(source)
                published_source["id"] += "pub"
                published_source["attributes"].update(name="Published item", published=True)
                published_target = deepcopy(target)
                published_target["id"] += "pub"
                published_target["attributes"].update(
                    name="Published item", enabled=True, published=True
                )
                sync.base[key].append(published_source)
                sync.targets["Target"][key].append(published_target)

                def get_latest_published(revisions):
                    if revisions[0]["attributes"].get("published"):
                        return revisions[0]
                    raise IndexError("No published version")

                sync.base["api"].getRevisions.side_effect = lambda item: [item]
                sync.base["api"].getLatestPublishedVersion.side_effect = get_latest_published
                sync.targets["Target"]["api"].getRevisions.side_effect = lambda item: [item]
                sync.targets["Target"]["api"].getLatestPublishedVersion.side_effect = (
                    get_latest_published
                )

                shell = SynchronizerCLI(sync)
                output = StringIO()
                cli_console = Console(file=output, width=200, color_system=None)
                with patch("launchpy.cli.__main__.console", cli_console):
                    getattr(shell, command)("-p -dr")
                rendered = output.getvalue()
                self.assertIn("Warning:", rendered)
                self.assertIn("Published item", rendered)
                self.assertIn("Similar", rendered)
                table_section = rendered.split("Dry Run Results", 1)[1]
                self.assertNotIn(source["attributes"]["name"], table_section)

    def test_state_filters_reject_invalid_boolean_without_syncing(self):
        for command, method_name in (
            ("do_sync_rules", "syncRules"),
            ("do_sync_data_elements", "syncDataElements"),
        ):
            for flag in ("--ignore_disabled", "--ignore_enabled"):
                with self.subTest(command=command, flag=flag):
                    sync = Mock(spec=Synchronizer)
                    sync.base = {"name": "Base"}
                    shell = SynchronizerCLI(sync)
                    with patch("sys.stderr") as stderr:
                        getattr(shell, command)(flag + " invalid")
                    getattr(sync, method_name).assert_not_called()
                    self.assertTrue(stderr.write.called)

    def test_interactive_multi_org_config_sets_headers_for_all_organizations(self):
        configs = [
            {
                "org_id": "orgA@AdobeOrg",
                "client_id": "client-a",
                "secret": "secret-a",
                "scopes": "scope-a",
                "org_name": "org_a",
            },
            {
                "org_id": "orgB@AdobeOrg",
                "api_key": "client-b",
                "secret": "secret-b",
                "scopes": "scope-b",
                "org_name": "org_b",
            },
        ]
        with (
            tempfile.TemporaryDirectory() as tmp_dir,
            patch.dict(config_objects, {}, clear=True),
            patch.dict(headers, {}, clear=True),
            patch("launchpy.cli.__main__.console"),
            patch("launchpy.Admin"),
        ):
            config_path = Path(tmp_dir) / "multi_org.json"
            config_path.write_text(json.dumps(configs), encoding="utf-8")
            shell = MainShell()
            shell.do_config(f'--config_file "{config_path}"')

            self.assertEqual(shell.org_name, "org_a")
            self.assertEqual(headers["org_a"]["x-gw-ims-org-id"], "orgA@AdobeOrg")
            self.assertEqual(headers["org_a"]["x-api-key"], "client-a")
            self.assertEqual(headers["org_b"]["x-gw-ims-org-id"], "orgB@AdobeOrg")
            self.assertEqual(headers["org_b"]["x-api-key"], "client-b")

    def test_sync_log_option_logs_all_messages_and_respects_verbose(self):
        log_name_pattern = re.compile(r"^log_\d{8}_\d{6}(?:_\d+)?\.txt$")

        for verbose, flag_suffix in ((False, "-l"), (True, "-v --log")):
            # 1. sync
            with self.subTest(command="sync", verbose=verbose):
                with tempfile.TemporaryDirectory() as tmp_dir:
                    tmp_path = Path(tmp_dir)
                    sync = Mock(spec=Synchronizer)
                    sync.base = {"name": "Base"}
                    sync.syncComponent.return_value = {
                        "TargetA": 'Rule "Rule A" updated in "TargetA".',
                        "TargetB": 'The rule "Rule A" does not exist in the target property "TargetB".',
                    }
                    output = StringIO()
                    cli_console = Console(file=output, width=200, color_system=None)
                    with (
                        patch("launchpy.cli.__main__.console", cli_console),
                        patch("launchpy.cli.__main__.Path.cwd", return_value=tmp_path),
                    ):
                        SynchronizerCLI(sync).do_sync(f'-n "Rule A" -c {flag_suffix}')

                    log_files = list(tmp_path.glob("log_*.txt"))
                    self.assertEqual(len(log_files), 1)
                    self.assertRegex(log_files[0].name, log_name_pattern)
                    lines = log_files[0].read_text(encoding="utf-8").splitlines()
                    self.assertEqual(
                        lines[0],
                        f"command=sync | name='Rule A', id=None, published=False, create=True, verbose={verbose}, log=True",
                    )
                    self.assertEqual(
                        lines[1:],
                        [
                            '[TargetA] Rule "Rule A" updated in "TargetA".',
                            '[TargetB] The rule "Rule A" does not exist in the target property "TargetB".',
                        ],
                    )
                    rendered = output.getvalue()
                    self.assertIn('does not exist', rendered)
                    self.assertIn(f"Log saved to {log_files[0].name}", rendered)
                    if verbose:
                        self.assertIn('updated in "TargetA"', rendered)
                    else:
                        self.assertNotIn('updated in "TargetA"', rendered)
                    sync.syncComponent.assert_called_once_with(
                        componentName="Rule A", publishedVersion=False, forceCreation=True, verbose=verbose
                    )

            # 2-4. sync_rules, sync_data_elements, sync_extensions
            for cmd_name, method_name, extra_args, expected_param in (
                ("sync_rules", "syncRules", '-r "^Page" -p', "regex='^Page'"),
                ("sync_data_elements", "syncDataElements", '-r "^DE" -i', "ignore_disabled=True"),
                ("sync_extensions", "syncExtensions", '-r "core" -c', "regex='core', create=True"),
            ):
                with self.subTest(command=cmd_name, verbose=verbose):
                    with tempfile.TemporaryDirectory() as tmp_dir:
                        tmp_path = Path(tmp_dir)
                        sync = Mock(spec=Synchronizer)
                        sync.base = {"name": "Base"}
                        getattr(sync, method_name).return_value = {
                            "Comp1": {
                                "TargetA": 'Component "Comp1" updated in "TargetA".',
                                "TargetB": 'Component "Comp1" does not exist in "TargetB".',
                            }
                        }
                        output = StringIO()
                        cli_console = Console(file=output, width=200, color_system=None)
                        with (
                            patch("launchpy.cli.__main__.console", cli_console),
                            patch("launchpy.cli.__main__.Path.cwd", return_value=tmp_path),
                        ):
                            getattr(SynchronizerCLI(sync), f"do_{cmd_name}")(f"{extra_args} {flag_suffix}")

                        log_files = list(tmp_path.glob("log_*.txt"))
                        self.assertEqual(len(log_files), 1)
                        self.assertRegex(log_files[0].name, log_name_pattern)
                        lines = log_files[0].read_text(encoding="utf-8").splitlines()
                        self.assertTrue(lines[0].startswith(f"command={cmd_name} | "))
                        self.assertIn(expected_param, lines[0])
                        self.assertIn(f"verbose={verbose}", lines[0])
                        self.assertIn("log=True", lines[0])
                        self.assertEqual(
                            lines[1:],
                            [
                                'Component "Comp1" updated in "TargetA".',
                                'Component "Comp1" does not exist in "TargetB".',
                            ],
                        )
                        rendered = output.getvalue()
                        self.assertIn("does not exist", rendered)
                        if verbose:
                            self.assertIn('updated in "TargetA"', rendered)
                        else:
                            self.assertNotIn('updated in "TargetA"', rendered)

            # 5. sync_from_library
            with self.subTest(command="sync_from_library", verbose=verbose):
                with tempfile.TemporaryDirectory() as tmp_dir:
                    tmp_path = Path(tmp_dir)
                    sync = Mock(spec=Synchronizer)
                    api = Mock(spec=Property)
                    sync.base = {"name": "Base", "api": api}
                    api.getLibraries.return_value = [{"id": "LB1", "attributes": {"name": "Release 1"}}]
                    library = api.getLibrary.return_value
                    library.id = "LB1"
                    library.name = "Release 1"
                    library.state = "published"
                    library.getExtensions.return_value = [
                        {"id": "EX1", "attributes": {"name": "core", "platform": "web"}}
                    ]
                    library.getRules.return_value = [
                        {"id": "RL1", "attributes": {"name": "Rule 1"}, "links": {"self": "https://x/RL1"}}
                    ]
                    library.getDataElements.return_value = [
                        {"id": "DE1", "attributes": {"name": "DE 1"}, "links": {"self": "https://x/DE1"}}
                    ]
                    sync.upgradeTargetExtension.return_value = {
                        "TargetA": "Extension 'core' upgraded successfully.",
                        "TargetB": "Could not upgrade extension 'core': failure",
                    }
                    sync.syncComponent.side_effect = [
                        {
                            "TargetA": 'Rule "Rule 1" updated in "TargetA".',
                            "TargetB": 'The rule "Rule 1" does not exist in "TargetB".',
                        },
                        {
                            "TargetA": 'Data element "DE 1" updated in "TargetA".',
                        },
                    ]
                    output = StringIO()
                    cli_console = Console(file=output, width=200, color_system=None)
                    with (
                        patch("launchpy.cli.__main__.console", cli_console),
                        patch("launchpy.cli.__main__.Path.cwd", return_value=tmp_path),
                    ):
                        SynchronizerCLI(sync).do_sync_from_library(f'-n "Release 1" -ll False {flag_suffix}')

                    log_files = list(tmp_path.glob("log_*.txt"))
                    self.assertEqual(len(log_files), 1)
                    self.assertRegex(log_files[0].name, log_name_pattern)
                    lines = log_files[0].read_text(encoding="utf-8").splitlines()
                    self.assertTrue(lines[0].startswith("command=sync_from_library | "))
                    self.assertIn("name='Release 1'", lines[0])
                    self.assertIn("library_linked=False", lines[0])
                    self.assertIn(f"verbose={verbose}", lines[0])
                    self.assertIn("log=True", lines[0])
                    self.assertEqual(
                        lines[1:],
                        [
                            "Upgrading 1 extension from library 'Release 1'...",
                            "[TargetA] Extension 'core' upgraded successfully.",
                            "[TargetB] Could not upgrade extension 'core': failure",
                            "Syncing 1 rule from library 'Release 1'...",
                            '[TargetA] Rule "Rule 1" updated in "TargetA".',
                            '[TargetB] The rule "Rule 1" does not exist in "TargetB".',
                            "Syncing 1 data element from library 'Release 1'...",
                            '[TargetA] Data element "DE 1" updated in "TargetA".',
                        ],
                    )
                    rendered = output.getvalue()
                    self.assertIn("Upgrading 1 extension from library 'Release 1'...", rendered)
                    self.assertIn("Could not upgrade extension 'core': failure", rendered)
                    self.assertIn('does not exist in "TargetB"', rendered)
                    if verbose:
                        self.assertIn("Extension 'core' upgraded successfully.", rendered)
                        self.assertIn('Rule "Rule 1" updated in "TargetA".', rendered)
                        self.assertIn('Data element "DE 1" updated in "TargetA".', rendered)
                    else:
                        self.assertNotIn("Extension 'core' upgraded successfully.", rendered)
                        self.assertNotIn('Rule "Rule 1" updated in "TargetA".', rendered)
                        self.assertNotIn('Data element "DE 1" updated in "TargetA".', rendered)

    def test_sync_log_option_handles_warnings_multiline_errors_dry_run_and_disabled_flag(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            sync = Mock(spec=Synchronizer)
            sync.base = {"name": "Base"}
            sync.targets = {"TargetA": {}}

            # Disabled --log should not create any log file
            sync.syncRules.return_value = {"Rule 1": {"TargetA": 'Rule "Rule 1" updated in "TargetA".'}}
            with (
                patch("launchpy.cli.__main__.console"),
                patch("launchpy.cli.__main__.Path.cwd", return_value=tmp_path),
            ):
                SynchronizerCLI(sync).do_sync_rules("-r Rule")
            self.assertEqual(list(tmp_path.glob("log_*.txt")), [])

            # Warnings and multiline errors each occupy a single line in the log
            def warn_and_fail(**kwargs):
                kwargs["warningHandler"]("Warning: unpublished rule skipped.")
                raise RuntimeError("First line\nSecond line")

            sync.syncRules.side_effect = warn_and_fail
            output = StringIO()
            cli_console = Console(file=output, width=200, color_system=None)
            with (
                patch("launchpy.cli.__main__.console", cli_console),
                patch("launchpy.cli.__main__.Path.cwd", return_value=tmp_path),
            ):
                SynchronizerCLI(sync).do_sync_rules("-p -l")

            log_files = list(tmp_path.glob("log_*.txt"))
            self.assertEqual(len(log_files), 1)
            lines = log_files[0].read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 3)
            self.assertIn("command=sync_rules | ", lines[0])
            self.assertEqual(lines[1], "Warning: unpublished rule skipped.")
            self.assertEqual(lines[2], "(!) Error: First line Second line")

        # Dry run with --log writes one line per component row
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            sync = Mock(spec=Synchronizer)
            sync.base = {"name": "Base"}
            sync.targets = {"TargetA": {}}
            sync.syncRules.return_value = {
                "Rule 1": {
                    "base-enabled": True,
                    "base-published": False,
                    "TargetA": "Similar",
                }
            }
            output = StringIO()
            cli_console = Console(file=output, width=200, color_system=None)
            with (
                patch("launchpy.cli.__main__.console", cli_console),
                patch("launchpy.cli.__main__.Path.cwd", return_value=tmp_path),
            ):
                SynchronizerCLI(sync).do_sync_rules("-dr -l")

            log_files = list(tmp_path.glob("log_*.txt"))
            self.assertEqual(len(log_files), 1)
            lines = log_files[0].read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn("dry_run=True", lines[0])
            self.assertEqual(
                lines[1],
                "Rule 1 | base-enabled=True | base-published=False | TargetA=Similar",
            )


if __name__ == "__main__":
    unittest.main()
