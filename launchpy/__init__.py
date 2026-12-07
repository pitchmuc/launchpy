# -*- coding: utf-8 -*-
"""
May  15 12:04:49 2019
@author: Julien Piccini
"""
from launchpy.__version__ import __version__
from launchpy.configs import *
from launchpy.configs import _validate_proxy
from launchpy.library import Library
from launchpy.admin import Admin
from launchpy.property import Property
from launchpy.synchronizer import Synchronizer
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
import hashlib
import os
import re,json
from pathlib import Path
import warnings
import httpx, asyncio


_WINDOWS_MAX_PATH = 260
_WINDOWS_MAX_DIR_PATH = 248
_MAX_PATH_COMPONENT_LENGTH = 255
# Reserve room inside rule folders for typical component JSON filenames
# (e.g. adobe_experience_platform_web_sdk___send_event___aepxdm_formfieldclick.json).
_RESERVED_COMPONENT_FILENAME_LENGTH = 110
_RESERVED_PROPERTY_CHILD_LENGTH = 100
_SHORT_HASH_LENGTH = 5
_MIN_SHORTENED_SEGMENT_LENGTH = 16
_SHORTENED_PATHS_FILENAME = "__launchpy_shortened_paths__.txt"
_shortened_paths_var: ContextVar[list[dict[str, str]] | None] = ContextVar(
    "_shortened_paths", default=None
)


class ShortenedPathWarning(UserWarning):
    """Warning emitted when one or more exported paths are shortened for Windows limits."""


def __safe_name__(name: str) -> str:
    if name is None:
        raise ValueError("Name is None")
    elif type(name) is not str:
        raise ValueError("Name is not of type str")
    valid_chars = r"[^a-zA-Z0-9_.]"
    text = re.sub(valid_chars, "_", name)
    cleaned = text.strip().rstrip(".").lower()
    return cleaned or "_"


def _normalize_export_folder(folder: str | Path) -> str:
    """Prefix leading-slash non-absolute paths (e.g. '/repor/folder' on Windows) with '.'."""
    folder_str = str(folder)
    if folder_str.startswith("/") and not Path(folder_str).is_absolute():
        return f".{folder_str}"
    if os.name == "nt" and folder_str.startswith("\\") and not Path(folder_str).is_absolute():
        return f".{folder_str}"
    return folder_str


def _truncate_segment(
    stem: str,
    max_length: int,
    extension: str = "",
    unique_source: str | None = None,
) -> str:
    """Truncate a sanitized path segment to fit max_length, breaking at '_' when possible."""
    if len(stem) + len(extension) <= max_length:
        return f"{stem}{extension}"
    hash_input = unique_source if unique_source is not None else stem
    short_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()[:_SHORT_HASH_LENGTH]
    available_for_stem = max_length - len(extension)
    if available_for_stem <= 0:
        return f"{short_hash}{extension}"
    suffix = f"_{short_hash}"
    if available_for_stem <= len(suffix):
        return f"{short_hash[:available_for_stem]}{extension}"
    max_prefix_len = available_for_stem - len(suffix)
    prefix = stem[:max_prefix_len]
    # Avoid cutting in the middle of a word by backtracking to the last '_' boundary.
    if len(stem) > max_prefix_len and stem[max_prefix_len] != "_":
        underscore_idx = prefix.rfind("_")
        if underscore_idx > 0:
            word_prefix = prefix[:underscore_idx].rstrip("._")
            if word_prefix:
                prefix = word_prefix
    prefix = prefix.rstrip("._")
    if not prefix:
        prefix = stem[:max_prefix_len].rstrip("._")
    if not prefix:
        return f"{short_hash[:available_for_stem]}{extension}"
    return f"{prefix}{suffix}{extension}"


def _build_safe_path(
    parent: Path | str,
    raw_name: str,
    *,
    item_type: str,
    extension: str = "",
    is_dir: bool = False,
    reserved_child_length: int = 0,
    resource_id: str | None = None,
    intended_parent: Path | str | None = None,
) -> Path:
    """Build a Windows-safe path under parent, warning and recording any shortening."""
    parent_path = Path(parent)
    safe_stem = __safe_name__(raw_name)
    intended_name = f"{safe_stem}{extension}"
    intended_base = Path(intended_parent) if intended_parent is not None else parent_path
    intended_path = intended_base / intended_name

    resolved_parent_len = len(str(parent_path.resolve()))
    max_total_path = _WINDOWS_MAX_DIR_PATH if is_dir else (_WINDOWS_MAX_PATH - 1)
    available_for_segment = max_total_path - resolved_parent_len - 1

    if is_dir and reserved_child_length > 0:
        available_with_child = (
            (_WINDOWS_MAX_PATH - 1) - resolved_parent_len - 1 - (1 + reserved_child_length)
        )
        if available_with_child >= _MIN_SHORTENED_SEGMENT_LENGTH:
            available_for_segment = min(available_for_segment, available_with_child)
        elif available_for_segment > _MIN_SHORTENED_SEGMENT_LENGTH:
            remaining_pair = (_WINDOWS_MAX_PATH - 1) - resolved_parent_len - 2
            available_for_segment = min(
                available_for_segment,
                max(_MIN_SHORTENED_SEGMENT_LENGTH, remaining_pair // 2),
            )

    min_allowed = len(extension) + _SHORT_HASH_LENGTH
    max_name_length = min(_MAX_PATH_COMPONENT_LENGTH, max(min_allowed, available_for_segment))
    unique_source = f"{raw_name}:{resource_id}" if resource_id else raw_name
    final_name = _truncate_segment(
        safe_stem,
        max_name_length,
        extension=extension,
        unique_source=unique_source,
    )
    final_path = parent_path / final_name

    if final_name != intended_name:
        records = _shortened_paths_var.get()
        if records is not None:
            records.append(
                {
                    "type": item_type,
                    "original_name": raw_name,
                    "full_path": str(intended_path),
                    "new_path": str(final_path),
                }
            )
        else:
            warnings.warn(
                f"Shortened {item_type} path to respect Windows length limits: "
                f"'{intended_path}' -> '{final_path}'",
                ShortenedPathWarning,
                stacklevel=2,
            )
    return final_path


def _write_shortened_paths_report(
    folder: Path | str, records: list[dict[str, str]]
) -> Path | None:
    """Write a report of shortened paths into the property export folder when needed."""
    if not records:
        return None
    report_path = Path(folder) / _SHORTENED_PATHS_FILENAME
    lines = [
        "launchpy shortened the following path(s) during property extraction "
        "to stay within Windows path length limits:",
        "",
    ]
    for record in records:
        lines.extend(
            [
                f"[{record['type']}]",
                f"Original name: {record['original_name']}",
                f"Full path: {record['full_path']}",
                f"New path: {record['new_path']}",
                "",
            ]
        )
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return report_path

def _compute_rule_reserved_child_length(components: list[dict]) -> int:
    """Compute how much space a rule folder needs for its actual component filenames."""
    if not components:
        return 0
    component_lengths = [
        len(__safe_name__(component['attributes']['name'])) + len(".json")
        for component in components
    ]
    fitting_lengths = [
        length for length in component_lengths
        if length <= _RESERVED_COMPONENT_FILENAME_LENGTH
    ]
    has_oversized = len(fitting_lengths) < len(component_lengths)
    if fitting_lengths:
        reserved = max(fitting_lengths)
        if has_oversized:
            reserved = max(reserved, _MIN_SHORTENED_SEGMENT_LENGTH + len(".json"))
        return reserved
    return min(max(component_lengths), 50)


# 1. Make the function 'async'
async def __extractRuleComponents__(rule: dict, client: httpx.AsyncClient, folder: str, header: dict):
    rule_url = rule['relationships']['rule_components']['links']['related']
    raw_rule_name = rule['attributes']['name']
    intended_rule_folder = Path(folder) / __safe_name__(raw_rule_name)
    # 2. Fetch components first so path lengths are evaluated against actual filenames
    response = await client.get(rule_url, headers=header, timeout=httpx.Timeout(60.0, pool=None))
    components = response.json().get('data', []) if response.status_code == 200 else []
    reserved_child_length = _compute_rule_reserved_child_length(components)
    rule_folder = _build_safe_path(
        folder,
        raw_rule_name,
        item_type="rule",
        is_dir=True,
        reserved_child_length=reserved_child_length,
        resource_id=rule.get('id'),
    )
    rule_folder.mkdir(parents=True, exist_ok=True)
    for component in components:
        file_path = _build_safe_path(
            rule_folder,
            component['attributes']['name'],
            item_type="rule_component",
            extension=".json",
            resource_id=component.get('id'),
            intended_parent=intended_rule_folder,
        )
        # Note: For massive scale, look into 'aiofiles' for async writing,
        # but standard open() is usually fine for small JSON files.
        with open(file_path, "w") as f:
            json.dump(component, f, indent=4)

# 3. Use an orchestrator instead of ThreadPoolExecutor
async def process_all_rules(rules_list, folder, header,
                           proxy: str | None = None):
    proxy = _validate_proxy(proxy)
    timeout = httpx.Timeout(10.0, read=120.0)
    limits = httpx.Limits(max_connections=100, max_keepalive_connections=50)
    proxy_kwargs = {"proxy": proxy} if proxy is not None else {}
    async with httpx.AsyncClient(timeout=timeout, limits=limits, **proxy_kwargs) as client:
        # Create a list of "tasks" to run
        tasks = [__extractRuleComponents__(rule, client, folder, header) for rule in rules_list]
        # 'gather' runs them all concurrently
        await asyncio.gather(*tasks)


async def write_all_data_elements(data_elements_list, folder, header):
    for data_element in data_elements_list:
        file_path = _build_safe_path(
            folder,
            data_element['attributes']['name'],
            item_type="data_element",
            extension=".json",
            resource_id=data_element.get('id'),
        )
        with open(file_path, "w") as f:
            json.dump(data_element, f, indent=4)


def extractProperty(property: dict | Property, 
                    publishedVersion: bool = False,
                    folder: str = None,
                    strictPublished: bool = False):
    """
    Extract the rules, Data Elements and Extensions configuration for a given property and save them in a folder named after the property.
    Arguments:
        property: dict | Property: The property to extract. Can be a Property object or a dictionary containing the property data.
        publishedVersion: bool: If True, only the latest published version of each rule will be extracted. If False, all rules as latest state will be extracted.
            For rules that are not yet published, the latest state will be extracted regardless of the value of this parameter.
        folder : str: The folder where the property will be extracted. If None, a folder named after the property will be created in the current working directory.
            On Windows, non-absolute paths starting with '/' or '\\' (for example '/repo/folder') are prefixed with '.' so they resolve relative to the current working directory.
        strictPublished : bool: If True, the rule is ignored if no published version is available. If False, the latest state will be used for unpublihed rules and data elements.
    """
    if property is None:
        raise ValueError("Property is None")
    elif type(property) is not Property and type(property) is dict:
        if 'attributes' in property.keys() and 'id' in property.keys() and 'relationships' in property.keys():
            property = Property(property)
        else:
            raise ValueError("Property is not of type Property")
    shortened_paths: list[dict[str, str]] = []
    token = _shortened_paths_var.set(shortened_paths)
    try:
        if folder is None:
            folder = str(
                _build_safe_path(
                    Path("."),
                    property.name,
                    item_type="property",
                    is_dir=True,
                    reserved_child_length=_RESERVED_PROPERTY_CHILD_LENGTH,
                    resource_id=getattr(property, "id", None),
                )
            )
        else:
            folder = _normalize_export_folder(folder)
        Path(folder).mkdir(parents=True, exist_ok=True)
        rules = property.getRules()
        if publishedVersion:
            published_rules = []
            for rule in rules:
                revisions = property.getRevisions(rule)
                try:
                    publishedRule = property.getLatestPublishedVersion(revisions)
                    published_rules.append(publishedRule)
                except Exception as e:
                    if strictPublished:
                        continue
                    published_rules.append(rule)
            rules = published_rules
        asyncio.run(process_all_rules(rules, folder, property.header, property.connector.proxy))
        dataElements = property.getDataElements()
        if publishedVersion:
            published_data_elements = []
            for data_element in dataElements:
                revisions = property.getRevisions(data_element)
                try:
                    publishedDataElement = property.getLatestPublishedVersion(revisions)
                    published_data_elements.append(publishedDataElement)
                except Exception as e:
                    if strictPublished:
                        continue
                    published_data_elements.append(data_element)
            dataElements = published_data_elements
        dataElements_folder = Path(folder) / "data_elements"
        Path(dataElements_folder).mkdir(parents=True, exist_ok=True)
        asyncio.run(write_all_data_elements(dataElements, dataElements_folder, property.header))
        extension_folder = Path(folder) / "extensions"
        extension_folder.mkdir(parents=True, exist_ok=True)
        extensions = property.getExtensions()
        if publishedVersion:
            published_extensions = []
            for extension in extensions:
                revisions = property.getRevisions(extension)
                try:
                    publishedExtension = property.getLatestPublishedVersion(revisions)
                    published_extensions.append(publishedExtension)
                except Exception as e:
                    if strictPublished:
                        continue
                    published_extensions.append(extension)
            extensions = published_extensions
        for extension in extensions:
            file_path = _build_safe_path(
                extension_folder,
                extension['attributes']['name'],
                item_type="extension",
                extension=".json",
                resource_id=extension.get('id'),
            )
            with open(file_path, "w") as f:
                json.dump(extension, f, indent=4)
    finally:
        if folder is not None and shortened_paths and Path(folder).exists():
            report_path = _write_shortened_paths_report(folder, shortened_paths)
            count = len(shortened_paths)
            noun = "path was" if count == 1 else "paths were"
            warnings.warn(
                f"{count} {noun} shortened to respect Windows length limits. "
                f"See '{report_path}' for details.",
                ShortenedPathWarning,
                stacklevel=2,
            )
        _shortened_paths_var.reset(token)

def extractProperties(
    filter: str | None = None,
    publishedVersion: bool = False,
    strictPublished: bool = False,
    max_workers: int = 5,
) -> None:
    """
    Extract properties concurrently, waiting for all exports and propagating worker errors.
    Arguments:
        filter : OPTIONAL : If you want to filter by a specific property name. (regex compatible)
        publishedVersion : OPTIONAL : If you want to extract the published version of the properties.
        strictPublished : OPTIONAL : If set to True, skip rules, data elements and extensions for which a published revision cannot be selected. Default: False.
        max_workers : OPTIONAL : Maximum simultaneous property exports. Defaults to 5.
            Each export retains its own internal threading and asynchronous downloads;
            this is not a global limit on threads or requests. Use 1 for sequential exports.

    Notes:
        Each property export delegates to extractProperty. If any exported path for a property exceeds Windows length limits,
        it is shortened and recorded in a '__launchpy_shortened_paths__.txt' file inside that property's folder, accompanied by
        a single aggregated ShortenedPathWarning per affected property.
    """
    admin = Admin()
    list_properties = admin.getProperties(admin.getCompanyId())
    if filter:
        list_properties = [prop for prop in list_properties if re.search(filter, prop['attributes']['name'])]
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(extractProperty, prop, publishedVersion=publishedVersion, strictPublished=strictPublished)
            for prop in list_properties
        ]
        for future in futures:
            future.result()