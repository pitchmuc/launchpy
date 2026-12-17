# Release for launchpy

This page gathered the changes made between version of the launchpy module.\
This has been started after the 0.3.0 release.\

## 0.5.7
* Adding `ignoreEnabled=False` to [syncComponent](./synchronizer.md#synccomponent-method), [syncRules](./synchronizer.md#syncrules), [syncDataElements](./synchronizer.md#syncdataelements) and [checkComponentSync](./synchronizer.md#checkcomponentsync) to synchronize only disabled source rules and data elements (`enabled=False`), using the selected source revision (including `publishedVersion=True`). Combining `ignoreDisabled=True` and `ignoreEnabled=True` raises `ValueError`. During dry runs and `checkComponentSync`, enabled source components report `Component is enabled and will be ignored during synchronization` for each target.
* Adding `-I` / `--ignore_enabled` (optional boolean; bare flag means `True`) to the CLI [sync_rules](./cli.md#sync_rules) and [sync_data_elements](./cli.md#sync_data_elements) commands in a mutually exclusive group with `-i` / `--ignore_disabled`.
* Updating CLI [sync_from_library](./cli.md#sync_from_library) dry runs (`-dr` / `--dry_run`) to render the shared `Dry Run Results` table (with `base-enabled`, `base-published`, per-target color-coded status columns and escaped Rich markup) instead of raw JSON, matching `sync_rules`, `sync_data_elements` and `sync_extensions`.
* Adding `-l` / `--log` to the CLI [sync](./cli.md#sync), [sync_rules](./cli.md#sync_rules), [sync_data_elements](./cli.md#sync_data_elements), [sync_extensions](./cli.md#sync_extensions) and [sync_from_library](./cli.md#sync_from_library) commands to write output into a timestamped `log_<timestamp>.txt` file, with the command and passed parameter values on the first line followed by one line per message. Works with or without `-v` / `--verbose`: when `-v` is disabled, verbose messages stay hidden from the terminal while still being written to the log file (alongside warnings, errors, missing-target notices and dry-run rows).

## 0.5.6
* Adding `dryRun=True` to [syncRules](./synchronizer.md#syncrules), [syncDataElements](./synchronizer.md#syncdataelements) and [syncExtensions](./synchronizer.md#syncextensions) for read-only component comparisons. Reports include `base-enabled`, `base-published` and per-target similarity, difference or missing-component messages; normal synchronization remains the default.
* Adding `-dr` / `--dry_run` to the CLI [sync_rules](./cli.md#sync_rules), [sync_data_elements](./cli.md#sync_data_elements) and [sync_extensions](./cli.md#sync_extensions) commands. Dry runs display a `Dry Run Results` table without requiring verbose mode, with exact `Similar` results in green and other target messages in yellow.
* Reporting disabled source rules and data elements as ignored when combining dry runs with `ignoreDisabled=True` or `-i`. Published-mode dry runs warn and skip components without a published source revision, retaining `{}` in Python results and omitting those rows from the CLI table.
* Escaping Rich markup in dry-run component names, target property headers and status messages so bracketed text is displayed literally.
* Allowing `warningHandler` to be passed positionally or by keyword to `syncRules` and `syncDataElements`, after the new `dryRun` parameter.
* Handling Windows path length limits during [extractProperty](./main.md#extractproperty) and [extractProperties](./main.md#extractproperties).
* Writing a `__launchpy_shortened_paths__.txt` summary file inside each affected property export folder listing the item type, original name, full intended path, and new shortened path whenever any path is rewritten.
* Emitting a single aggregated `ShortenedPathWarning` per affected property indicating how many paths were shortened and where to find `__launchpy_shortened_paths__.txt`.
* Normalizing non-absolute leading-slash `folder` paths on Windows (such as `/repo/folder`) by automatically prefixing `.` so they resolve relative to the current working directory in both `extractProperty` and the CLI `extract_property` command.
* Hardening `__safe_name__` to sanitize newline characters and strip trailing dots for Windows filename compatibility.

## 0.5.5
* Adding [searchComponent](./admin.md#searchcomponent) to search rules, data elements and extensions by name across an organization's properties, with a regular-expression property filter, concurrent searches and cached component lists. Results contain the property name and component type; errors in one property do not stop the remaining searches.
* Adding the [search_component](./cli.md#search_component) CLI command, including JSON output and saving results to a file named after the searched component.
* Adding [extractProperties](./main.md#extractproperties) and the [extract_properties](./cli.md#extract_properties) CLI command for concurrent property exports with a regular-expression name filter. The Python helper accepts `max_workers` (default 5), waits for exports to finish and propagates worker errors.
* Adding `strictPublished` to [extractProperty](./main.md#extractproperty), and `-sp` / `--strict_published` to the CLI. With published-version extraction, rules, data elements and extensions without a selectable published revision can be skipped instead of falling back to current versions. The default is False in Python and True in the single-property CLI command; bulk exports retain the fallback behavior.
* Adding the optional `published` filter to [getRules](./property.md#getrules) and [getDataElements](./property.md#getdataelements), with up to five concurrent revision checks that preserve result order. True selects components with publication history, False selects components that have never been published, and None returns all components without revision checks. Returned definitions remain the current versions.
* Adding `-p` / `--published` to the CLI `get_rules` and `get_data_elements` commands, with green labels for published current revisions. The new Python `published` parameter precedes `verbose` in both method signatures; existing callers passing verbosity positionally should pass `verbose` by keyword.
* Improving [syncRules](./synchronizer.md#syncrules) and [syncDataElements](./synchronizer.md#syncdataelements) to warn and skip source components without a published revision when `publishedVersion=True`, returning an empty per-target result for each skipped component. Other errors still raise, and direct `syncComponent` calls still raise an IndexError for missing published revisions.
* Adding a keyword-only `warningHandler` callback to those bulk synchronization methods. Library warnings use plain print by default; the CLI displays them in yellow even without verbose output.
* Simplifying CLI status output for `sync_rules`, `sync_data_elements` and `sync_extensions` by removing redundant component/property prefixes. Missing-target messages remain yellow, and successful per-target messages are shown in green with `-v` / `--verbose`.
* Fixing [syncFromLibrary](./synchronizer.md#syncfromlibrary) when extensions are part of the library: extensions now use `syncComponent` to synchronize the current base extension configuration, respect component filters and `forceCreation`, and return synchronization statuses rather than only attempting upgrades.

## 0.5.4
* Fixing enabled state handling for rules, data elements, and extensions during synchronization. Before release, state enablement was respected only during -published synchronization.
* Ensuring that the verbose flag correctly displays detailed information for all synchronized entities, including those with enabled state changes.
* Adding the `ignore_disabled` flag to the synchronization commands to allow skipping disabled source entities.
* Adding `-i` / `--ignore_disabled` flag to the CLI synchronization commands.\
Patch:
* Fixing the header used in multi-organization API requests.


## 0.5.3
* Adding optional `proxy` support to `configure`, `importConfigFile`, `createConfigFile` and JSON configuration files. A single proxy URL is used for both HTTP and HTTPS, with separate settings per organization.
* Applying proxy settings to OAuth token acquisition and refresh, all API requests and their retries, and asynchronous rule-component downloads during `extractProperty`.
* Adding `--proxy` to CLI startup and the interactive `config` command. Explicit CLI and `importConfigFile` proxy arguments override file settings for all organizations loaded from the file.
* Preserving environment-based proxy behavior when no explicit proxy is supplied. Existing configuration files require no changes; empty strings and non-string proxy values are rejected.
* Fixing CLI configuration state and organization selection when `--org_name` is omitted. `change_org` now uses the shared connection setup and preserves each organization's proxy settings.
* Adding proxy configuration examples and documentation for Python, JSON, and CLI usage.

## 0.5.2
* Fixing recursive GET retries and always retrying HTTP 429 responses for GET, POST, PUT, PATCH, and DELETE.
* Respecting `Retry-After` seconds and HTTP dates, with exponential backoff when the header is absent or invalid.
* Keeping rate-limit retries independent of the connector's `retry` budget and per-call overrides, including when `retry=0`. Other retryable errors remain bounded by that budget.
* Preserving DELETE request bodies when sending and retrying requests.

## 0.5.1
* Raising the minimum supported Python version from 3.10 to 3.12.
* `syncComponent` now returns a dictionary of per-target status messages. `syncComponents`, `syncRules`, `syncDataElements`, `syncExtensions`, and `syncFromLibrary` now return results grouped by component name or ID, including error messages when library synchronization fails.
* Updating the CLI synchronization commands to report missing components instead of always reporting success. Successful per-target operations are displayed when verbose mode is enabled.
* Adding the `-v` / `--verbose` flag to the `sync_rules`, `sync_data_elements`, and `upgrade_extension` CLI commands.
* `checkExtensionUpdate` now raises a descriptive error when the requested extension is not installed, including the installed extension names.
* `upgradeTargetExtension` now respects the `platform` parameter and returns per-target upgrade, already-up-to-date, or failure messages. The CLI displays upgrade failures instead of reporting success.
* Fixing library-linked component preparation when no library component was retrieved, avoiding an uninitialized-variable error.

## 0.5.0
* Fixing the `create_property` method in the CLI
* Adding support for multi-org config files.
* Adding support for multi-org instantiation in the synchronizer module.
* Adding capability to sync extensions via syncComponent method.
* Adding `sync_rules` capabilitiy in the CLI and `syncRules` in synchronizer module.
* Adding `sync_extensions` capabilitiy in the CLI and `syncExtensions` in synchronizer module.
* Adding `sync_data_elements` capabilitiy in the CLI and `syncDataElements` in synchronizer module.
* Fixing the `createTargetsLibrary` method in the synchronizer where using existing library that contained rules not touched by the synchronizer would delete them. Now it will keep them and only update the ones that are in the source property.
* `extractProperty` can now extract the elements as they are in their published version. This is available in the CLI with the `-p` or `--published_version` flag and in the `extractProperty` function with the `publishedVersion` parameter.
* `extractProperty` has a new parameter `folder` that allows you to specify the folder where the property will be extracted. If None, a folder named after the property name will be created in the current working directory.\
Patch: 
* Printing the outcome that elements are not created when you do not have the `forceCreation` parameter.


## 0.4.9
* fixing httpx dependency requirement
* extractProperty will now also extract Data Elements and Extensions configurations in separate folders.
* fix the argument handling for linkedLibrary in CLI.
* Change of the `force` parameter to `create` in the synchronizer CLI for better understanding of the action. `create` is now default to `False`. The synchronizer module keeps its long name `forceCreation` for backward compatibility and better understanding of the action. Also turning it to `False` by default. \
Patch:
* adding a `verbose` parameter to the synchronizer CLI for better understanding of the process. Default to `False`.
* adding a `verbose` parameter to the synchronizer module for better understanding of the process. Default to `False`.
* fixing default value for `create` parameter and its documentation in the CLI.

## 0.4.8
* Adding the `clear` method in CLI
* Adding `syncFromLibrary` in synchronizer[doc](./synchronizer.md#syncFromLibrary).
* Adding `sync_from_library` command in CLI[doc](./cli.md#sync_from_library-command).
* Cleaning the JWT components and requirements
* Adding the `definition` attribute in the Library class
* Adding capability to define a specific environment name when creating a library in synchronizer.

## 0.4.7
* Modify `getRuleComponents` to `getRulesComponents` as it can return all the rules components if no rule is specified. Kept `getRuleComponents` as an alias for backward compatibility and also provide a single rule components retrieval.
* Adding the `CLI` layer. [Documentation to CLI](cli.md)

## 0.4.6
* Allow Synchronizer to be used in multi IMS organization setup.
Patch: 
* Fixing multi-org synchronization:
  * syncComponent method in Synchronizer class
  * createTargetsLibrary method in Synchronizer class

## 0.4.5
* adding `getExtension` in `Property` class
* improve `upgradeExtension` in `Property` class
* improving `checkComponentSync` in `Synchronizer` class
* improving `getLatestPublishedVersion` with error message defining which property is failing\
Patch:
* Better support of `publishedVersion` in checkComponentSync
* Adding more check in the `checkComponentSync` report
* Documentation improved in synchronizer
* Support of extension added in `createTargetsLibrary`
* Fixing dependency to `aepp` `som` module
* Fixing renaming path to use `renameComponent` and using `syncComponent`
* Adding capability to set environment to a lib in `Library` instance via `setEnvironment`
* Capability to get a `Library` class from the `getLibrary` method in `Property` instance
* Fixing code in `deleteLibrary`

## 0.4.4
* adding a `getBuilds` method on the `Library` class instance
* extend support for pagination on `getEnvironments`
* adding `getProductionEndpoint` and `getStagingEndpoint` to retrieve the URL to use on websites
* support the instantiation of the `Library` class via a single libraryId string.\
Patch:
* adding a name parameter for the `checkExtensionUpdate` method
* adding the `extractRuleComponents` method in property.
* Fixing `syncComponent` method when published version name is different than live version.
* Supporting `timeout` on synchronizer to override the existing setup during synchronization.


## 0.4.3
* Refactor `Translator` class for removing `pandas` dependency\
Patch:
* Fix an issue with dependency on `target_configs` attribute in synchronizor.

## 0.4.2
* Supporting the Oauth Token V2 authentication

### 0.4.1
* single component methods (getDataElement, getRule) will now return the definition directly and avoid that you need to access the `data` attibute.
* introducing the `updateDataElementCode` method that update directly the code from a custom code data element based on the stringify code passed.
* provide a possible configuration for Synchronizer via a Data Element name. (Link)[./synchronizer.md#dynamic-component-filter]

## 0.4.0
* Improve `getLatestPublishedVersion` as API response may not be consistent.
* Extending the `Translator` class with 
  * `extendBaseRules` & `extendTargetRules` for adding new rules in the mapping table.
* Fixing issue when synchronizing properties and creating a new rule that is not enabled.
* Taking care of `default_value` parameter for Data Element in synchronizer
* Adding the `renameComponent` method in the `Synchronizer`\
Patch:
* adding support for additional parameter for `getLibraries` method.
* supporting when synchronizer is used as duplicator 
* changing methods name from `updateEnvironments` to `updateEnvironment` and `createExtensions` to `createExtension`\
Patch: 
* change the build required setup after `transition` as the response from Launch API is incorrect.
* removing the `builds` attribute.

## 0.3.9

* adding a `syncComponents` method in `Synchronizer` class
* adding a `createTargetsLibrary` method `Synchronizer` class
* improving the `Library` class for fetching libraries with pagination.
* update name of method `updateDataElement` to `updateDataElements` as it takes a list of data element ids
* adding the `getLatestPublishedVersion` method in `Property` class to find the latest published version of a component
* adding "enabled" attribute in rule `copySetting` method\
Patch:
* adding the copySetting `enabled` attribute 
* adding `negate`, `delay_next` and `timeout` in copySetting method.
* Published version edge-case & typo fix issue.

## 0.3.8

* Cleaning methods and code to improve performance and load size
* Adding and fixing typing for methods
* Adding the `Synchronizer` class
* change `createDataElements` to `createDataElement` as only a single data element is created each time.
* change `updateDataElements` to `updateDataElement` for same reason
* change `createRuleComponents` to `createRuleComponent` for same reason
* change `createRules` to `createRule` for same reason
* rename `extractAnalyticsCode` to `extractAnalyticsCustomCode` for clarity\
Patch
* reverse the creation of ruleComponent in order to preserve the order.

## 0.3.7
* Fix issue with the Property class not present in last build.
* adding the `getRule` and `getDataElement` methods
* adding the `getRevisions` method to fetch the last revision of the element.\
Patch
* Fixing Revision typo
* Adding delete property + update documentation.

## 0.3.6

* adding `getProfile` method
* adding verbose parameters

Path

* add edge methods
* upgrade getRuleComponents method with `ruleInfo` paramater
* refine architecture with a `property.py` file
* change default filename for save of the extration to use the `id` of the element

## 0.3.5

* cleaning glbal variables
* separating admin code.

## 0.3.4

* Adding a `getRuleComponent` method to retrieve singleComponent
* Adding a `updateCustomCode` method to upload custom code directly to Launch
* Adding a `updateProperty` method to update the property settings
* separate `Library` class to its own submodule
* cleaning code in launchpy core library
* small fix `createConfigFile` method.
*Patch*
* adding encoding option and default to utf-8. `ENCODING` is now an attribute to launchpy 

## 0.3.3

* fixing the build method for library that didn't account for new optimized call with new architecture.
-- patch 0.3.3-1
fixed methods that didn't account for new architecture.

## 0.3.2

* adding a `getResources` method on `Admin` class.

## 0.3.1

* adding *analyticsCode* parameter for `extractSettings`. See documentation on [extractSettings in main documentation](main.md)

## 0.3.0

* Major change in architecture with addition of *configs* and *connector* submodules.
* Adding the `Admin` class to retrieve the CompanyId.
* Adding the `configure` method for server usage of the API
* Update documentation to reflect changes in the module.
* add update for Data Element, Rules, Extension for library management.
