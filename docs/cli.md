# Command Line Interface for launchpy

This document provides an overview of the command line interface (CLI) for `launchpy`, a tool designed to facilitate the launching of applications and services. The CLI allows users to interact with `launchpy` directly from the terminal, providing a convenient way to manage and execute tasks.

**Table of Contents**:
- [Command Line Interface for launchpy](#command-line-interface-for-launchpy)
  - [Prequisites](#prequisites)
  - [Installation](#installation)
  - [Usage](#usage)
    - [Instantiation](#instantiation)
      - [create\_config\_file](#create_config_file)
      - [config](#config)
      - [Proxy configuration](#proxy-configuration)
      - [change\_org](#change_org)
      - [get\_properties](#get_properties)
      - [create\_property](#create_property)
      - [delete\_property](#delete_property)
      - [search\_component](#search_component)
      - [extract\_property](#extract_property)
      - [extract\_properties](#extract_properties)
      - [load\_property](#load_property)
      - [get\_extensions](#get_extensions)
      - [load\_synchronizer](#load_synchronizer)
    - [Property Layer Commands](#property-layer-commands)
      - [get\_extensions](#get_extensions-1)
      - [get\_extension](#get_extension)
      - [get\_rules](#get_rules)
      - [get\_rule](#get_rule)
      - [get\_rules\_components](#get_rules_components)
      - [get\_rule\_components](#get_rule_components)
      - [get\_data\_elements](#get_data_elements)
      - [get\_data\_element](#get_data_element)
      - [get\_latest\_published\_version](#get_latest_published_version)
      - [get\_libraries](#get_libraries)
      - [delete\_library](#delete_library)
      - [delete\_library\_components](#delete_library_components)
      - [create\_env](#create_env)
    - [Synchronizer Layer Commands](#synchronizer-layer-commands)
      - [check\_component](#check_component)
      - [sync](#sync)
      - [sync\_rules](#sync_rules)
      - [sync\_data\_elements](#sync_data_elements)
      - [sync\_extensions](#sync_extensions)
      - [Dry-run synchronization](#dry-run-synchronization)
      - [rename\_component](#rename_component)
      - [get\_targets](#get_targets)
      - [upgrade\_extension](#upgrade_extension)
      - [get\_base\_rules](#get_base_rules)
      - [get\_base\_data\_elements](#get_base_data_elements)
      - [get\_base\_extensions](#get_base_extensions)
      - [get\_base\_libraries](#get_base_libraries)
      - [get\_base\_library](#get_base_library)
      - [sync\_from\_library](#sync_from_library)
    - [Behaviors for sync\_from\_library](#behaviors-for-sync_from_library)
      - [create\_libraries](#create_libraries)
    - [Multi-Organization Synchronization](#multi-organization-synchronization)
      - [1. Create and populate a multi-org config file](#1-create-and-populate-a-multi-org-config-file)
      - [2. Connect the CLI with the multi-org config](#2-connect-the-cli-with-the-multi-org-config)
      - [3. Load the synchronizer across organizations](#3-load-the-synchronizer-across-organizations)
      - [4. End-to-end cross-org synchronization workflow](#4-end-to-end-cross-org-synchronization-workflow)
      - [5. Dynamic component filtering across organizations](#5-dynamic-component-filtering-across-organizations)
      - [6. Multi-org limitations and notes](#6-multi-org-limitations-and-notes)



## Prequisites
Before using the `launchpy` CLI, ensure that you have the following prerequisites:
- Python 3.10 or higher installed on your system.
- Access to a terminal or command prompt.
- An active internet connection to install `launchpy` and its dependencies.
- An Adobe Developer Project that is connected to your Adobe Launch / Adobe Experience Platform Data Collection Tags. This would provide the information required (`client_id`, `secret`, `org_id`, `scopes`) to use the CLI to launch your applications and services.

## Installation
You would need to have Python installed on your system to use `launchpy`. The recommended version is Python 3.10 or higher. You can check your Python version by running:

```bash
python --version
```

In order to use the CLI, you would need to have at least the version `0.4.7` of `launchpy`.
To install `launchpy`, you can use pip:

```bash
pip install launchpy
```

to upgrade to the latest version, you can run:

```bash
pip install --upgrade launchpy
```

## Usage
Once installed, you can access the `launchpy` CLI by running the following command in your terminal:

```bash
python -m launchpy.cli
```

launchpy CLI provides various commands nested in different layer: 
- **Main Layer** : This is the top layer of the CLI where you can access the main functionalities such as creating a config file and setting up the configuration for API connection. It can be recognized by the `(Cmd)` or `launchpy>` (once config has been ran) prompt.
- **Property Layer**: This layer allows you to access information about a specific Launch property and perform actions related to that property. It can be recognized by the `property_name>` prompt, where `property_name` is replaced by the name of your property. You can directly access this layer by providing the property name in the `config` command in the main layer.
- **Synchronizer Layer**: This layer is focused on synchronizing Launch properties. It provides commands to check for updates and synchronize your property. It can be recognized by the `synchronizer:base_property>` prompt, where `base_property` will be replaced by the name of your base property.

All layers contains the following common commands:
- `help` : Display the help message with a list of available commands and their descriptions.
- `exit` : Exit the CLI.


### Instantiation

Once you have started the CLI, you can either create a config file if needed, or load the config file in the `config` method. 
The config method also take individual parameters as arguments, which would override the values in the config file. 

#### create_config_file
Create a config file to store your credentials and other necessary information for using `launchpy`. This is a one-time setup step that allows you to save your configuration for future use.\
Arguments:
`-fn`, `--file_name`: The name of the config file to be created. If not provided, it defaults to `launchpy_config.json`.
`-m`, `--multi_org`: Flag. If present, generate a config file template for multiple organizations (a JSON list, each entry with its own `org_name`) instead of the default single-organization template (a JSON object).

You can create a config file by running the following command:

```bash
python -m launchpy.cli
(Cmd) create_config_file
```

If you need to connect to several Adobe Experience Platform organizations from the same CLI session, generate a multi-org template instead:

```bash
python -m launchpy.cli
(Cmd) create_config_file --multi_org
```

This produces a JSON list of config blocks (instead of a single JSON object), where each block requires an `org_name` key used to reference that organization, for example:

```json
[
    {
        "org_id": "<orgID>",
        "client_id": "<client_id>",
        "secret": "<YourSecret>",
        "scopes": "<scopes>",
        "org_name": "<org_name>"
    }
]
```

You can duplicate that block for each organization you want to connect to, giving each a unique `org_name`. See the [config](#config) and [change_org](#change_org) commands below for how to use this file.


#### config
Setup the API connection to use the full capacity of the CLI. 
Arguments
`-cid`,`--client_id`: The client ID for your Adobe Developer Project. This is a required parameter.
`-s`,`--secret`: The secret key for your Adobe Developer Project. This is a required parameter.
`-o`,`--org_id`: The organization ID associated with your Adobe Developer Project. This is a required parameter.
`-sc`,`--scopes`: The scopes that define the permissions for your API connection. This is a required parameter.
`-cf`,`--config_file`: The path to the config file that contains your credentials and other necessary information.
`-p`,`--property` : The property name to be used and directly instantiated the property layer. This is an optional parameter.
`-on`,`--org_name`: The organization name to use when your `--config_file` is a multi-org config file (see [create_config_file](#create_config_file)). This is an optional parameter, it defaults to the first organization found in the file (or `default` when using individual parameters).
`--proxy`: Proxy URL for both HTTP and HTTPS destinations.

Example via parameters:
```bash
python -m launchpy.cli
(Cmd) config --client_id <your_client_id> --secret <your_secret> --org_id <your_org_id> --scopes <your_scopes>
```

Example via config file:
```bash
python -m launchpy.cli
(Cmd) config --config_file <path_to_your_config_file>
```
Example with direct access to property layer:
```bash
python -m launchpy.cli
(Cmd) config --config_file <path_to_your_config_file> --property <your_property_name>
```

**TIP**
When you are instantiating the CLI, you can directly pass the credentials information:

```bash
python -m launchpy.cli --client_id <your_client_id> --secret <your_secret> --org_id <your_org_id> --scopes <your_scopes>
```

or 

```bash
python -m launchpy.cli --config_file <path_to_your_config_file>
```

It also supports direct access to the property layer by providing the property name in the parameters:

```bash 
python -m launchpy.cli --config_file <path_to_your_config_file> --property <your_property_name>
```

Example with a multi-org config file, connecting directly to the `client_a` organization:
```bash
python -m launchpy.cli
(Cmd) config --config_file <path_to_your_multi_org_config_file> --org_name client_a
launchpy:client_a>
```

When in a non-multi-org environment, the prompt of the CLI will be `launchpy>`, and when in a multi-org environment, the prompt will be `launchpy:<org_name>`, where `<org_name>` is the name of the organization you are currently connected to.\
By default, the first organization found in the multi-org config file will be used if no `--org_name` is provided. You can switch between organizations using the `change_org` command.

#### Proxy configuration

The single `--proxy` option works both at startup and in the interactive `config` command,
with either a config file or individual credentials:

```bash
python -m launchpy.cli --config_file config.json --proxy http://proxy.example.com:8080
```

```text
(Cmd) config --config_file config.json --proxy http://proxy.example.com:8080
(Cmd) config --client_id <client_id> --secret <secret> --org_id <org_id> --scopes <scopes> --proxy http://proxy.example.com:8080
```

You can also store a single `proxy` URL in the JSON file:

```json
{
    "org_id": "your-org@AdobeOrg",
    "client_id": "your-client-id",
    "secret": "your-secret",
    "scopes": "your-scopes",
    "proxy": "http://proxy.example.com:8080"
}
```

The same proxy is used for both HTTP and HTTPS destinations. `--proxy` overrides
the file's proxy URL. For multi-org files, put `proxy` in each organization's
object; `--proxy` overrides it for every organization loaded from that file.
`change_org` preserves each organization's effective proxy settings.

The proxy covers authentication, token refresh, API calls, and property
exports. Existing files and commands without proxy options continue to work,
including environment-based proxy settings. Omitting `proxy` or setting it to
`null` in JSON does not disable environment proxies. Empty strings and non-string
values are rejected. TLS verification remains
enabled. For URL schemes, authentication, and Python configuration examples,
see [Proxy configuration in Getting Started](./getstarted.md#proxy-configuration).
Avoid putting proxy credentials on a shared terminal's command line or in
committed configuration files.

#### change_org
Switch the current CLI session to another organization that has already been loaded from a multi-org config file (via `config` or `--config_file` at startup). This avoids re-running `config` when you need to move between organizations.\
Arguments:
`org_name`: The name of the organization to switch to, matching one of the `org_name` values in your multi-org config file. This is a required parameter.

```bash
python -m launchpy.cli
(Cmd) config --config_file <path_to_your_multi_org_config_file>
launchpy:client_a> change_org client_b
launchpy:client_b>
```

#### get_properties
Retrieve a list of properties associated with your Adobe Developer Project. This command allows you to view the properties that you have access to and can manage using `launchpy`.\
Arguments: 
`-n`,`--name`: The name of the property to filter the results (partial match, non-case sensitive). This is an optional parameter.
`-s`,`--save`: Boolean. Save properties to a CSV file. Default False. Possible values: `True`, `False`

```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> get_properties -n <property_name> -s True
```

#### create_property
Create a new property in your Adobe Launch account. This command allows you to set up a new property that you can manage and synchronize using `launchpy`.\
Arguments:
`name` : The name of the new property to be created. This is a required parameter.
`-d`,`--description`: The description of the new property. This is an optional parameter.
`-p`,`--platform`: The platform for the new property. Default 'web', possible values: 'web', 'mobile'. This is an optional parameter.

Example: 
```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> create_property "New Property" --description "This is a new property"
```

#### delete_property
Delete an existing property from your Adobe Launch account. This command allows you to remove a property that you no longer need or want to manage using `launchpy`.\
Arguments:
`name`: The name of the property to be deleted. This is a required parameter.

```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> delete_property "Property Name"
```


#### search_component
Search for rules, data elements and extensions by name across the current organization's properties.\
Arguments:
`component_name`: Required. The component name or part of its name to search for (case-sensitive).
`-fp`, `--filter_property`: Optional regular expression matching property names.
`-s`, `--save`: Optional string value to enable saving results as JSON. A value is required; the output filename is derived from the sanitized component name, not the supplied value.

```bash
launchpy> search_component "Checkout" --filter_property "^Production"
launchpy> search_component "Checkout" -s True
```

Results are displayed as JSON entries containing `property` and `type` (`rule`, `dataElement`, or `extension`), without component names, IDs or definitions. The second example saves matching results to `checkout.json` in the current working directory. No file is written when no components match.
Component lists are cached for subsequent searches. Errors searching one property are printed and the remaining properties continue to be searched. See [Admin.searchComponent](./admin.md#searchcomponent).

#### extract_property
This method allows you to extract the details of a specific property and save them to a folder.\
By default, the folder name would be the name of the property, and it will contain sub folders for each rule.\
Arguments:
`name`: The name of the property to extract. This is a required parameter.
`-p`, `--published_version`: Boolean. Extract only the latest published version of the components instead of the current (development) version. Default False. Possible values: `True`, `False`
`-f`, `--folder`: The folder to extract the property into. This is an optional parameter, if not provided, it defaults to a folder named after the property in the current working directory. On Windows, non-absolute paths starting with `/` or `\` (such as `/repo/folder`) are automatically prefixed with `.` so they resolve relative to the current working directory.
`-sp`, `--strict_published`: Optional boolean. With `--published_version True`, skip rules, data elements and extensions for which no published revision can be selected. Default True; a bare flag means True. Set to False to fall back to current versions.

This can be useful for searching code or for backup purposes. Rule components are saved in a folder per rule, with separate `data_elements` and `extensions` folders.
`--strict_published` has no effect without published-version extraction. Its default is True in the CLI, unlike the Python [extractProperty](./main.md#extractproperty) function, where `strictPublished` defaults to False.

If any exported rule folder or JSON filename would exceed Windows path length limits (evaluated against each rule's actual component filenames), `launchpy` shortens only the oversized segment(s) at `_` boundaries with a short hash suffix, writes a `__launchpy_shortened_paths__.txt` mapping file in the export folder, and prints a single yellow summary warning showing the count of rewritten paths and the path to that file.

```bash

python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> extract_property "Property Name"
```

Example extracting the latest published version into a specific folder:
```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> extract_property "Property Name" --published_version True --folder "./exports/property_name"
```

To include current versions of components without a published revision:
```bash
launchpy> extract_property "Property Name" -p True --strict_published False
```

#### extract_properties
Extract all properties, or only properties whose names match a regular expression, concurrently. Each property is saved to a folder named after its sanitized property name in the current working directory.\
Arguments:
`-f`, `--filter`: Optional regular expression matching property names. Omit to export all properties.
`-p`, `--published_version`: Optional boolean. Export the latest published versions where available. Default False; a bare flag means True. Components without a selectable published revision fall back to their current versions.
`-sp`, `--strict_published`: Optional boolean. If set to `True`, skip rules, data elements and extensions for which a published revision cannot be selected. Default `False`.

```bash
launchpy> extract_properties
launchpy> extract_properties --filter "^Production" -p True
```

This command uses the Python [extractProperties](./main.md#extractproperties) helper with up to five concurrent property exports. It waits for the exports to finish and displays errors if an export fails. There are no CLI options for the worker count, output folder or strict publication filtering.
If any exported property has paths shortened for Windows length limits, a `__launchpy_shortened_paths__.txt` file is written inside that property's folder and a yellow summary warning is displayed in the CLI for each affected property.
In a multi-org configuration, it uses the first configured organization, regardless of `--org_name` or `change_org`. Use [extract_property](#extract_property) to export a property from the current CLI organization.

#### load_property
This method load the property layer for a specific property, allowing you to access and manage that property directly.
Arguments:
`name`: The name of the property to load. This is a required parameter.

```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> load_property "Property Name"
property_name>
```

#### get_extensions
List all available extensions in the connected Adobe Launch organization.
Arguments:
`-s`, `--save`: Boolean. Save extensions to a JSON file. Default False. Possible values: `True`, `False`

```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> get_extensions -s True
```

#### load_synchronizer
Load the synchronizer layer, allowing you to manage and synchronize properties with extensions, rules and data elements.\
Arguments:
`base_name`: Name of the Launch Property to use as base.
`-t`, `--targets`: list of target property names for synchronization. This is a required parameter.
`-dy`, `--dynamic_component`: Name of the Data Element that would contain dynamic component rules. This is an optional parameter, if not provided, it would not use dynamic component rules.

```bash
python -m launchpy.cli -cf <path_to_your_config_file>
launchpy> load_synchronizer "Base Property Name" -t "Target Property 1" "Target Property 2" -dy "Dynamic Component Data Element Name"
synchronizer:Base_Property_Name>
```

**Synchronizing across organizations**\
The synchronizer supports a base property and/or target properties across multiple Adobe IMS organizations. Append `@<org_name>` to any property name to resolve it against that `org_name` entry from a multi-org config file (see [create_config_file](#create_config_file)).

Any property name **without** `@<org_name>` defaults to the **first** organization defined in the multi-org config file (regardless of `--org_name` or `change_org`).

```bash
python -m launchpy.cli -cf <path_to_your_multi_org_config_file>
launchpy:client_a> load_synchronizer "Base Property Name@client_a" -t "Target Property 1@client_b" "Target Property 2@client_c"
synchronizer:Base Property Name>
```

Organizations can be mixed freely; properties omitting `@org_name` resolve to the first organization in the config file (`client_a` below):
```bash
launchpy:client_a> load_synchronizer "Base Property Name" -t "Target Property 1" "Target Property 2@client_b"
synchronizer:Base Property Name>
```

See [Multi-Organization Synchronization](#multi-organization-synchronization) for the complete end-to-end workflow, dynamic filtering behavior, and cross-org limitations.

### Property Layer Commands

Once you have instantiated the property layer for a specific property, you can access various commands to manage that property. These commands allow you to perform actions such as viewing and editing rules, data elements, and other configurations related to that property.

#### get_extensions
Get all extensions in the property and list them.\
Arguments:
`-s`, `--save`: Flag. Save extensions to a CSV file. Default False.

```bash
property_name> get_extensions -s
```

#### get_extension
Get details of a specific extension in the property.\
Arguments:
`name`: The name of the extension to retrieve details for. This is a required parameter.
`-s`, `--save`: Flag. Save the extension details to a JSON file. Default False.

```bash
property_name> get_extension "Extension Name" -s
```

#### get_rules
Get all rules in the property and list them.\
Arguments:
`-n`, `--name`: The name of the rule to filter the results (partial match, non-case sensitive). This is an optional parameter.
`-p`, `--published`: Optional value. True selects rules with a published revision; False selects rules that have never been published. Omit to list all rules.
`-s`, `--save`: Flag. Save rules to a CSV file. Default False.

```bash
property_name> get_rules -n "Rule Name" -s
property_name> get_rules --published True
property_name> get_rules --published False
```

The filter checks publication history but lists the current rule definitions. The Published column describes the current revision, so a rule selected with `--published True` can still display Unpublished if its latest changes are drafts. Published current revisions are shown in green.

#### get_rule
Get details of a specific rule in the property.\
Arguments:
`name`: The name of the rule to retrieve details for. This is a required parameter.
`-s`, `--save`: Flag. Save the rule details to a JSON file. Default False.

```bash
property_name> get_rule "Rule Name" -s
```

#### get_rules_components
Get all rule components, and save them to a CSV file if specified. Intended to be used for all components, but can be filtering.\
Arguments:
`-s`, `--save`: Flag. Save rules components to a CSV file. Default False.
`-rn`, `--rule_name`: (Partial) Name of the rule to get components for. This is an optional parameter.
`-rid`, `--rule_id`: ID of the rule to get components for. This is an optional parameter, if both `rule_name` and `rule_id` are provided, it will use `rule_id`.

```bash
property_name> get_rules_components -s
```

#### get_rule_components
Get all components for a specific rule by name or ID. Way more effective than the other methods and provide more details.\
Arguments:
`-s`, `--save`: Flag. Save the rule components to a JSON file. Default False.
`-rn`, `--rule_name`: (Partial) Name of the rule to get components for. This is an optional parameter.
`-rid`, `--rule_id`: ID of the rule to get components for. This is an optional parameter, if both `rule_name` and `rule_id` are provided, it will use `rule_id`.

```bash
property_name> get_rule_components -rn "Rule Name" -s
```

#### get_data_elements
Get all data elements in the property and list them.\
Arguments:
`-n`, `--name`: The name of the data element to filter the results (partial match, non-case sensitive). This is an optional parameter.
`-p`, `--published`: Optional value. True selects data elements with a published revision; False selects data elements that have never been published. Omit to list all data elements.
`-s`, `--save`: Boolean. Save data elements to a CSV file. Default False. Possible values: `True`, `False`

```bash
property_name> get_data_elements -n "Data Element Name" -s True
property_name> get_data_elements --published True
property_name> get_data_elements --published False
```

As with [get_rules](#get_rules), the filter checks publication history while the table shows current definitions and the current revision's Published status.

#### get_data_element
Get details of a specific data element in the property.\
Arguments:
`name`: The name of the data element to retrieve details for. This is a required parameter.
`-s`, `--save`: Flag. Save the data element details to a JSON file. Default False.

```bash
property_name> get_data_element "Data Element Name" -s
```

#### get_latest_published_version
Get the latest published version of a specific component in the property.\
Arguments:
`-n`, `--name`: The name of the component to get the latest published version for. This is a required parameter.
`-t`, `--type`: The type of the component (e.g. 'rule', 'data_element', 'extension') to get the latest published version for. This is a required parameter.
`-s`, `--save`: Flag. Save the latest published version details to a JSON file. Default False.

```bash
property_name> get_latest_published_version -n "Component Name" -t "rule" -s
```

#### get_libraries
Get all libraries in the property and list them.\
Arguments:
`-s`, `--save`: Flag. Save libraries to a CSV file. Default False.
`-st`, `--state`: Filter by library state. Possible values: 'development' (default), 'submitted', 'approved', 'rejected', 'published'. This is an optional parameter.

```bash
property_name> get_libraries -s -st "development"
```

#### delete_library
Delete a library from the property.\
Arguments:
`name`: The name of the library to delete. This is a required parameter.

```bash
property_name> delete_library "Library Name"
```

#### delete_library_components
Delete components from a library.\
Arguments:
`name`: The name of the library to delete components from. This is a required parameter.

```bash
property_name> delete_library_components "Library Name"
```

#### create_env
Create a new environment based on Adobe host in the property.\
Arguments:
`name`: The name of the environment to create. This is a required parameter.

```bash
property_name> create_env "Environment Name"
```

### Synchronizer Layer Commands
Once you have loaded the synchronizer layer for a specific base property, you can access commands to manage and synchronize that property with target properties. These commands allow you to perform actions such as checking for updates, synchronizing properties, and managing dynamic component rules.

#### check_component
Check if a specific component is in sync between the base property and target properties.\
Arguments:
`-n`, `--name`: The name of the component to check for synchronization. This is a required parameter.
`-id`, `--id`: ID of the component to check (overrides name if both provided)
`-p`, `--published` : Flag. Check the synchronization based on the latest published version of the component. Default False.

```bash
synchronizer:Base_Property_Name> check_component -n "Component Name" -p
```

#### sync
Synchronize a specific component between the base property and target properties.\
Arguments:
`-n`, `--name`: The name of the component to synchronize. This is a required parameter.
`-id`, `--id`: ID of the component to synchronize (overrides name if both provided)
`-p`, `--published` : Flag. Synchronize the latest published version of the component. Default False.
`-c`, `--create` : Flag. Create the component if it does not exist. Default False.
`-v`, `--verbose` : Flag. Print detailed information about the sync process. Default False.
`-l`, `--log` : Flag. Log output messages (one line per message, prefixed with a first line listing the command and passed parameter values) to a `log_<timestamp>.txt` file. Works with or without `-v`: when `-v` is disabled, verbose messages are omitted from the terminal but still written to the log file. Default False.

```bash
synchronizer:Base_Property_Name> sync -n "Component Name" -p -c
synchronizer:Base_Property_Name> sync -n "Component Name" -p -l
```

#### sync_rules
Synchronize all rules between the base property and target properties in a single call, instead of syncing them one by one with [sync](#sync).\
Arguments:
`-r`, `--regex`: Regex pattern to filter rules by name (partial match, non-case sensitive). This is an optional parameter, if not provided, all rules are synced.
`-c`, `--create` : Flag. Create rules that do not exist in the destination property. Default False.
`-p`, `--published` : Flag. Sync the latest published version of the rules. Default False.
`-i`, `--ignore_disabled` : Optional boolean. Skip disabled source rules. Default False; a bare flag means True. With `-p`, checks the latest published source revision.
`-I`, `--ignore_enabled` : Optional boolean. Synchronize only disabled source rules (`enabled=False`). Default False; a bare flag means True. With `-p`, checks the latest published source revision. Cannot be combined with `-i`.
`-v`, `--verbose` : Flag. Display successful per-target status messages in green. Default False.
`-dr`, `--dry_run` : Flag. Compare components without changing them and display the [dry-run results table](#dry-run-synchronization). Default False; no boolean value is required.
`-l`, `--log` : Flag. Log output messages to a `log_<timestamp>.txt` file (first line records the command and parameter values, followed by one line per message). Logs verbose messages even when `-v` is disabled. Default False.

```bash
synchronizer:Base_Property_Name> sync_rules -r "Rule Name" -c
synchronizer:Base_Property_Name> sync_rules -i
synchronizer:Base_Property_Name> sync_rules -I
synchronizer:Base_Property_Name> sync_rules --ignore_disabled True -p
synchronizer:Base_Property_Name> sync_rules -p -v
synchronizer:Base_Property_Name> sync_rules -p -dr
synchronizer:Base_Property_Name> sync_rules -p -l
```

With `-p`, rules without a published source revision are skipped with a yellow warning, even without verbose output, and omitted from the dry-run table. Status messages are displayed directly, without additional component and property prefixes. Missing-target messages remain yellow and are displayed without `-v`.

#### sync_data_elements
Synchronize all data elements between the base property and target properties in a single call, instead of syncing them one by one with [sync](#sync).\
Arguments:
`-r`, `--regex`: Regex pattern to filter data elements by name (partial match, non-case sensitive). This is an optional parameter, if not provided, all data elements are synced.
`-c`, `--create` : Flag. Create data elements that do not exist in the destination property. Default False.
`-p`, `--published` : Flag. Sync the latest published version of the data elements. Default False.
`-i`, `--ignore_disabled` : Optional boolean. Skip disabled source data elements. Default False; a bare flag means True. With `-p`, checks the latest published source revision.
`-I`, `--ignore_enabled` : Optional boolean. Synchronize only disabled source data elements (`enabled=False`). Default False; a bare flag means True. With `-p`, checks the latest published source revision. Cannot be combined with `-i`.
`-v`, `--verbose` : Flag. Display successful per-target status messages in green. Default False.
`-dr`, `--dry_run` : Flag. Compare components without changing them and display the [dry-run results table](#dry-run-synchronization). Default False; no boolean value is required.
`-l`, `--log` : Flag. Log output messages to a `log_<timestamp>.txt` file (first line records the command and parameter values, followed by one line per message). Logs verbose messages even when `-v` is disabled. Default False.

```bash
synchronizer:Base_Property_Name> sync_data_elements -r "Data Element Name" -c
synchronizer:Base_Property_Name> sync_data_elements -i
synchronizer:Base_Property_Name> sync_data_elements -I
synchronizer:Base_Property_Name> sync_data_elements --ignore_disabled False
synchronizer:Base_Property_Name> sync_data_elements -p -v
synchronizer:Base_Property_Name> sync_data_elements -p -dr
synchronizer:Base_Property_Name> sync_data_elements -p -l
```

With `-p`, data elements without a published source revision are skipped with a yellow warning, even without verbose output, and omitted from the dry-run table. Status messages are displayed directly, without additional component and property prefixes. Missing-target messages remain yellow and are displayed without `-v`.

#### sync_extensions
Synchronize all extensions between the base property and target properties in a single call, instead of syncing them one by one with [sync](#sync).\
Arguments:
`-r`, `--regex`: Regex pattern to filter extensions by name (partial match, non-case sensitive). This is an optional parameter, if not provided, all extensions are synced.
`-c`, `--create` : Flag. Create extensions that do not exist in the destination property. Default False.
`-v`, `--verbose` : Flag. Print detailed information about the sync process. Default False.
`-dr`, `--dry_run` : Flag. Compare components without changing them and display the [dry-run results table](#dry-run-synchronization). Default False; no boolean value is required.
`-l`, `--log` : Flag. Log output messages to a `log_<timestamp>.txt` file (first line records the command and parameter values, followed by one line per message). Logs verbose messages even when `-v` is disabled. Default False.

```bash
synchronizer:Base_Property_Name> sync_extensions -r "Extension Name" -c
synchronizer:Base_Property_Name> sync_extensions -dr
synchronizer:Base_Property_Name> sync_extensions -l
```

As with `sync_rules` and `sync_data_elements`, status messages are displayed without additional component and property prefixes. Missing-target messages are yellow; successful operations are green when `-v` is enabled.

#### Dry-run synchronization

Use the `-dr` or `--dry_run` flag with `sync_rules`, `sync_data_elements`, `sync_extensions` or `sync_from_library` to compare components without creating, updating or deleting them. API reads are still performed. Omit the flag to run normal synchronization. (`sync_rules`, `sync_data_elements` and `sync_extensions` accept the bare flag; `sync_from_library` accepts either the bare flag or explicit `True`/`False`.)

```bash
synchronizer:Base_Property_Name> sync_rules --dry_run -r "^Page"
synchronizer:Base_Property_Name> sync_data_elements -dr -p -i
synchronizer:Base_Property_Name> sync_extensions -dr
synchronizer:Base_Property_Name> sync_from_library -n "Library Name" -dr
```

All four commands display a `Dry Run Results` table, even without `-v`, instead of the normal synchronization status messages:

| Column | Meaning |
| --- | --- |
| `Component Name` | Source component name. |
| `base-enabled` | Enabled state of the selected source revision. |
| `base-published` | Published state of the selected source revision. |
| One column per target property | `Similar`, a difference or missing-component message, or an ignored-component message. |

Source booleans are green for `True` and red for `False`. Exact `Similar` target results are green; all other target messages are yellow. Bracketed text in component names, target headers and status messages is displayed literally, not interpreted as Rich markup. When combined with `-l` / `--log`, each row is also written as a single plain-text line to `log_<timestamp>.txt` (after the first-line command and argument header).

For rules and data elements:
* `-p` compares the latest published source and target revisions. Components without a published source revision produce a yellow warning and are omitted from the table. Targets without a published revision fall back to their current version, with a `(draft)` or `(not published)` annotation.
* `-i` keeps disabled source components visible in the table with `Component is disabled and will be ignored during synchronization` for each target. With `-p`, the enabled state comes from the published source revision.
* `-I` keeps enabled source components visible in the table with `Component is enabled and will be ignored during synchronization` for each target. Only disabled source components are selected for synchronization. With `-p`, the enabled state comes from the published source revision.

Without `-p`, the comparison uses the versions loaded into the synchronizer; extension dry runs always use those current versions. This is a comparison report, not a complete synchronization plan: `--create` does not change missing-component messages, per-target dynamic component filters are not applied, and published-mode comparisons do not describe pending target draft changes. See [Dry-run synchronization](./synchronizer.md#dry-run-synchronization) for the Python result format.

#### rename_component
Rename a component in the destination property.
Arguments:
`current_name` : The current name of the component to rename. This is a required parameter.
`new_name`: The new name for the component. This is a required parameter.

```bash
synchronizer:Base_Property_Name> rename_component "Current Component Name" "New Component Name"
```

#### get_targets
Get the target properties for synchronization. This command allows you to view the properties that are set as targets for synchronization with the base property.

```bash
synchronizer:Base_Property_Name> get_targets
```

#### upgrade_extension
Upgrade an extension in the destination property to the latest version available in the base property.
Arguments:
`name`: The name of the extension to upgrade. This is a required parameter.
`-p`, `--platform`: The platform of the extension to upgrade (e.g. 'web', 'app'). This is an optional parameter. Default `web`.

```bash
synchronizer:Base_Property_Name> upgrade_extension "Extension Name"
```

#### get_base_rules
This command allows you to view the rules that are availble in the base property for synchronization with the target properties.\
Arguments:
`-n`, `--name`: The name of the rule to filter the results (partial match, non-case sensitive). This is an optional parameter.


```bash
synchronizer:Base_Property_Name> get_base_rules -n "Rule Name"
```

#### get_base_data_elements
This command allows you to view the data elements that are availble in the base property for synchronization with the target properties.\
Arguments:
`-n`, `--name`: The name of the data element to filter the results (partial match, non-case sensitive). This is an optional parameter.

```bash
synchronizer:Base_Property_Name> get_base_data_elements -n "Data Element Name"
```

#### get_base_extensions
This command allows you to view the extensions that are availble in the base property for synchronization with the target properties.\
Arguments:
`-n`, `--name`: The name of the extension to filter the results (partial match, non-case sensitive). This is an optional parameter.

```bash
synchronizer:Base_Property_Name> get_base_extensions -n "Extension Name"
```

#### get_base_libraries
This command allows you to view the libraries that are availble in the base property for synchronization with the target properties.\
Arguments:
`-s`, `--state`: Filter by library state. Possible values: 'published'(default),'development' , 'submitted', 'approved', 'rejected'. This is an optional parameter.
`-n`, `--name`: Filter base libraries by name (partial match, non-case sensitive). This is an optional parameter.
`-d`, `--days`: Filter libraries that have been updated in the last X days. This is an optional parameter.

```bash
synchronizer:Base_Property_Name> get_base_libraries -s "published" -n "Library Name" -d 30
```

#### get_base_library
This command allows you to view the details of a specific library that is availble in the base property for synchronization with the target properties.\
It returns the rule, data elements and extensions that are part of the library, as well as the details of the library itself.\
Arguments:
`-n`, `--name`: The name of the library to get details for. This is a required parameter.
`-id`, `--id`: The ID of the library to get details for (overrides name if both provided). This is an optional parameter.

```bash
synchronizer:Base_Property_Name> get_base_library -n "Library Name"
```

#### sync_from_library
This command allows you to synchronize a library from the base property to the target properties.\
**IMPORTANT**: By default, rules and data elements use the versions linked to the selected published library. Extensions use the current base property's configuration.
* `-n`, `--name`: Name of the library to sync from. This is a required parameter.
* `-id`, `--id`: ID of the library to sync from (overrides name if both provided). This is an optional parameter.
* `-c`, `--create`: Boolean. Create the component if it does not exist. Default `False`. Possible values: True, False
* `-ll`, `--library_linked`: Boolean. Whether to use library linked components or not. If set to True, the sync will be done using the library linked components. If set to False, the sync will be done using the component IDs in the library. Default `True`. Possible values: True, False
* `-p`, `--published`: Boolean. Sync the latest published version of the component instead of the current version. Default `False`. Possible values: True, False
* `-dr`, `--dry_run`: Optional boolean. Compare library components without changing them and display the same [dry-run results table](#dry-run-synchronization) as `sync_rules` and `sync_data_elements`, including source enabled/published states and one column per target property. Default `False`; a bare flag means `True`. Explicit `True` and `False` values are also accepted.
* `-v`, `--verbose`: Optional boolean. Print detailed information about the sync process. Default `False`; a bare flag means `True`. Explicit `True` and `False` values are also accepted.
* `-l`, `--log`: Optional boolean. Log output messages to a `log_<timestamp>.txt` file (first line records the command and parameter values, followed by one line per message). Logs verbose messages even when `-v` is disabled. Default `False`; a bare flag means `True`. Explicit `True` and `False` values are also accepted.

```bash
synchronizer:Base_Property_Name> sync_from_library -id "LibraryId" -ll False -p True -dr True
synchronizer:Base_Property_Name> sync_from_library -n "Library Name" -l
```


### Behaviors for sync_from_library
By default, the method will sync the rules and data elements present in the library as they are in the library.
If the `published` is set to True, it will try to sync the version that has been published in the base property to the targets.\
If the `library_linked` is set to `False` and the `published` is set to `False` (default), it will try to sync the latest version of the components present in the base property library to the targets.\

Extensions included in the library are synchronized first using the current base property's extension configuration, rather than only being upgraded. Existing target extensions are updated; missing extensions are created only with `--create True`. They are matched by name and do not use library-linked or published extension revisions. See [syncFromLibrary](./synchronizer.md#syncfromlibrary).

```bash
synchronizer:Base_Property_Name> sync_from_library -n "Library Name"
```

#### create_libraries
This command allows you to create a library in the destination properties with the elements you have sync.\
Arguments:
`name`: Name for the new library to be created in the destination properties. This is a required parameter.
`-env`, `--environment`: String. If set to `True`, it will try to find a free environment and assign it to the library. If none is available, it will not assign any environment to the library. If the name of the environment is provided, it will try to assign it to that library. If the environment is already used in a Library, it will remove that association and assign it to the new library. Default False. Possible values: `True`, `False` or a `string` which is the (partial) name of the environment you want to assign to the library.

```bash
synchronizer:Base_Property_Name> create_libraries "Library Name" -env True
```

```bash
synchronizer:Base_Property_Name> create_libraries "Library Name" -env "Environment Name"
```

### Multi-Organization Synchronization

The `launchpy` CLI can synchronize extensions, data elements, rules, and libraries from a base property in one Adobe IMS organization to target properties in one or more other IMS organizations within a single interactive session.

#### 1. Create and populate a multi-org config file

Generate a multi-org configuration template from the main CLI prompt:

```bash
python -m launchpy.cli
(Cmd) create_config_file --multi_org -fn multi_org_config.json
```

Add `--proxy` (`-p`) if you also want a `"proxy"` placeholder added to the template.

Unlike a single-org config file (a JSON object), a multi-org config file is a **JSON array** where each element represents one IMS organization and **must** include a unique `"org_name"` alias:

```json
[
    {
        "org_id": "11111111111111110A495C00@AdobeOrg",
        "client_id": "<client_id_source>",
        "secret": "<secret_source>",
        "scopes": "openid,AdobeID,read_organizations,additional_info.projectedProductContext,additional_info.job_function,https://ims-na1.adobelogin.com/s/ent_reactor_admin_sdk",
        "org_name": "org_source"
    },
    {
        "org_id": "22222222222222220A495C00@AdobeOrg",
        "client_id": "<client_id_eu>",
        "secret": "<secret_eu>",
        "scopes": "openid,AdobeID,read_organizations,additional_info.projectedProductContext,additional_info.job_function,https://ims-na1.adobelogin.com/s/ent_reactor_admin_sdk",
        "org_name": "org_eu",
        "proxy": "http://proxy.example.com:8080"
    },
    {
        "org_id": "33333333333333330A495C00@AdobeOrg",
        "client_id": "<client_id_us>",
        "secret": "<secret_us>",
        "scopes": "openid,AdobeID,read_organizations,additional_info.projectedProductContext,additional_info.job_function,https://ims-na1.adobelogin.com/s/ent_reactor_admin_sdk",
        "org_name": "org_us"
    }
]
```

* `org_name` is a short alias you choose (for example `org_source`, `client_a`), **not** the Adobe `org_id` (`...@AdobeOrg`). Do **not** include `@` in `org_name`.
* Each entry can use `client_id` (or legacy `api_key`) and an optional per-organization `proxy`.

#### 2. Connect the CLI with the multi-org config

Load the multi-org file either when launching the CLI (`launchpy` or `python -m launchpy.cli`) or interactively with `config`:

```bash
python -m launchpy.cli -cf multi_org_config.json
launchpy:org_source>
```

Or interactively:

```text
(Cmd) config -cf multi_org_config.json -on org_source
launchpy:org_source>
```

All organizations in the JSON array are registered in memory at once. Before starting the synchronizer, you can optionally verify property names in each organization using `change_org` and `get_properties`:

```text
launchpy:org_source> get_properties
launchpy:org_source> change_org org_eu
launchpy:org_eu> get_properties
```

#### 3. Load the synchronizer across organizations

Run `load_synchronizer` from the main shell (`launchpy:<org_name>>`) using `<Property Name>@<org_name>` for any base or target property:

```text
launchpy:org_source> load_synchronizer "Global Template@org_source" -t "Brand Web@org_eu" "Brand Web@org_us"
synchronizer:Global Template>
```

**Organization resolution rules:**
* **With `@<org_name>`** (`"Property Name@org_eu"`): `launchpy` creates a dedicated connector for `org_eu` and looks up `"Property Name"` in that organization.
* **Without `@<org_name>`** (`"Property Name"`): `launchpy` resolves the property against the **first organization** in the multi-org config file (`org_source` in the example above). Changing the active CLI prompt via `--org_name` or `change_org` does **not** change this default fallback.
* **Prompt and target identifiers**:
  * The synchronizer prompt strips `@<org_name>` from the base property (`synchronizer:Global Template>`).
  * Target identifiers keep their exact input string (`"Brand Web@org_eu"`, `"Brand Web@org_us"`), which you can inspect with `get_targets`. Because `@<org_name>` stays part of each target key, target properties in different organizations can safely share the exact same property name.

#### 4. End-to-end cross-org synchronization workflow

Once inside `synchronizer:<Base Property>>`, all synchronizer commands automatically route API calls and translate extension/rule IDs per target organization:

```text
# 1. Verify configured targets
synchronizer:Global Template> get_targets

# 2. Install/align extensions in target orgs first (required before syncing dependent components)
synchronizer:Global Template> sync_extensions -c -v
synchronizer:Global Template> upgrade_extension "core" -v

# 3. Compare a component across target orgs before syncing
synchronizer:Global Template> check_component -n "DE - Page Name" -p

# 4a. Sync data elements and rules (skipping disabled source components)
synchronizer:Global Template> sync_data_elements -c -p -i -v
synchronizer:Global Template> sync_rules -c -p -i -v

# 4b. Or preview and sync everything from a specific library in the base property
synchronizer:Global Template> sync_from_library -n "Release 2026.11" -dr True
synchronizer:Global Template> sync_from_library -n "Release 2026.11" -c True -v True

# 5. Bundle all synced changes into a development library in each target org and build it
synchronizer:Global Template> create_libraries "Cross-Org Sync 2026.11" -env True

# 6. Return to the main CLI prompt
synchronizer:Global Template> exit
```

#### 5. Dynamic component filtering across organizations

If you pass `-dy "<Data Element Name>"` to `load_synchronizer`, the JSON filter rules are read from that Data Element in the **base** property:

```text
launchpy:org_source> load_synchronizer "Global Template@org_source" -t "Brand Web@org_eu" "Brand Web@org_us" -dy "DE - Sync Config"
```

Each filter object's `"targetProperties"` regular expression is matched (`re.search`) against the **target key** stored in the synchronizer — including `@<org_name>` when `@<org_name>` was specified in `-t`. For example, you can exclude GDPR-specific rules for US organization targets:

```json
[
    {
        "name": "US exclusions",
        "targetProperties": "@org_us$",
        "exclComponents": ["^RL - GDPR .*"],
        "inclComponents": []
    }
]
```

If you write a `"targetProperties"` regex with an end-of-string anchor (`$`), remember to include `@<org_name>` when targets are loaded with `@<org_name>`.

#### 6. Multi-org limitations and notes

* **First organization credentials are always queried on init**: `Synchronizer` initializes a default `Admin` connection against the first organization in the config file even when `base` and all `targets` include `@<org_name>`, so ensure the first entry in your multi-org config file has valid credentials.
* **No `@` in property names or `org_name`**: `@` is split using `split('@')`, so neither `org_name` nor property names passed with `@<org_name>` may contain `@`.
* **Unique component names & aligned extensions**: Rules and data elements are matched by exact name across organizations, and any extension referenced by synced rules or data elements must exist in the target property (use `sync_extensions -c` for catalog extensions).
* **Private extensions**:
  * A private extension published only to one IMS organization cannot be auto-installed in another IMS organization unless its package is also available there.
  * If equivalent private extensions have **different names** in two organizations, the CLI cannot map them; use `launchpy.Synchronizer(..., mapping_extensions={"target_ext_name": "base_ext_name"})` from Python instead.
