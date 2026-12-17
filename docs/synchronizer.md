# Synchronizer

This page will provide information about the `Synchronizer` class available in launchpy module.\
The synchronizer module and class is built around existing methods and class available in the launchpy module.\
You can recreate a (more advanced) version that supports additional methods or extend this class if wishes, the current state is the one that is a minimal viable feature in my use-case.

The Synchronizer will allow you to specify a template property and target property **within the same organization** in order to sync these properties rules and data elements.

## Menu 

* [MENUI](#menu)
* [Pre Requisite](#pre-requisite)
* [Instantiation](#instantiation)
* [SyncComponent Method](#syncComponent-Method)
* [SyncComponents](#syncComponents)
* [SyncFromLibrary](#syncFromLibrary)
* [syncExtensions](#syncextensions)
* [syncDataElements](#syncdataelements)
* [SyncRules](#syncrules)
* [Dry-run synchronization](#dry-run-synchronization)
* [createTargetsLibrary](#createTargetsLibrary)
* [renameComponent](#renameComponent)


## PRE REQUISITE

This class is currently requiring the following elements on your side:

* You have imported the config file (via `importConfigFile`) or configure your module via `configure` method.
* You have unique name for your rule and data elements
* You have the same extension installed in both the template and target properties.\
  The Synchronizer will not sync the extensions configuration.

If a rule and a data element have the same name, by passing that name in the `syncComponent` method, you will only sync the rule.

## Instantiation

In order to instantiate the `Synchronizer` class, you will need to provide 2 elements:

* The name of the base property, as `string` or `launchpy.Property` instance
* The names of the target properties (as a list of `strings`, or `launchpy.Property` instances)

Example:

```python

import launchpy as lp

lp.importConfigFile('config.json')
synchronizor = lp.Synchronizer(base='Prop1',targets=['Prop2'])

```

### Multi Organization environments

For some clients, they may want to synchronize the rules and data elements across organization setup.\
That is possible, but the requirements are still needed regarding the following elements: 
* You have unique name for your rule and data elements
* You have the same extension installed in both the template and target properties.

#### Using the `@org_name` shorthand (recommended)

The simplest way is to import a **multi-org config file** (a JSON list where each block has its own `org_name`, see [getstarted](getstarted.md)) so that every organization you want to reference is loaded in a single call, then reference a property in a specific organization by appending `@<org_name>` to its name in `base` or `targets`. Any name without `@<org_name>` is resolved against the default/last configured organization.

```py
import launchpy as lp

lp.importConfigFile('config_multi_org.json') ## loads every org_name block in the file at once

synchronizor = lp.Synchronizer(
    base='Base Property Name@client_a',
    targets=['Target Property 1@client_b', 'Target Property 2@client_c']
)
```

You can mix organizations freely; a target without `@org_name` resolves to the default organization (the first one loaded, or the one set by your last `configure()` call without an explicit `org_name`):

```py
synchronizor = lp.Synchronizer(
    base='Base Property Name', ## resolved in the default org
    targets=['Target Property 1', 'Target Property 2@client_b']
)
```

#### Using explicit Property instances (alternative)

You can also build the `Property` instances yourself and pass them directly instead of strings. This is useful for one-off scripts or when you want to select a property that `getProperties` returns without relying on name matching.\
The synchronizer will use the environment credential lastly loaded in the system, so we recommend loading the target organization first, then the base organization, so that the `Property` instances you build stay tied to the correct organization's connector.

Example of setup

```py
import launchpy as lp


### targeted org
lp.importConfigFile('config_target.json')
admin_target = lp.Admin()
targetId = admin_target.getCompanyId()
target_props = admin_target.getProperties(targetId)

target_prop = lp.Property(target_props[1]) ## selecting one of the property

### Source org for base
lp.importConfigFile('config_source.json')
admin = lp.Admin()
sourceId = admin_target.getCompanyId()
source_props = admin.getProperties(sourceId)

base = lp.Property(source_props[0]) ### selecting the first one as base - it can be any

synchronizor = lp.Synchronizer(base=base,targets=['another Property Name to sync',target_prop])

### rest is as usual
```

If you have private extension that are not released between organization, you can pass a mapping to the synchronizer to tell that these extensions are to be treated as one.\
You would need to pass the target extension name and the base extension name so that it is mapped as a single one.

Example: 
```py

synchronizor = lp.Synchronizer(base=base,targets=['another Property Name to sync',target_prop],mapping_extensions={'extension_name_target':'extension_name_base'})

```

### Additional options
There is a possibility to setup some rules so you can filter when migrating from one property to another. See [dynamic Filtering](#dynamic-component-filter)

## SyncComponent Method

The `syncComponent` method can take 3 arguments.
Arguments:
 * componentName : The name of the component to sync between template and target properties
 * componentId : The id of the component to sync
 * publishedVersion : Set to `False` by default. If set to True, takes the latest published version of the component.
 * forceCreation : Set to `True` by default. It will create the element sync if it does not exist in the target property. Set to `False`, it will prevent that behavior.

Either of these 2 can be used, but in the end, the name of the component is used to do the matching between properties.
A component is either a Data Element or a Rule.

Example:
```python

synchronizor.syncComponent('my Component Name')
## or
synchronizor.syncComponent(componentId='myComponentId')
## or for publishedVersion
synchronizor.syncComponent('my Component Name',publishedVersion=True)

```
### syncComponent behavior

#### Data Elements
The method will replace the existing configuration of a data element by the template configuration.\
Completely overriding the existing element configuration in the target properties.
When a data element is created, its enabled state is updated if needed to match the selected source revision. The response from that update is retained in the target cache and library stack.

#### Rules
The method will delete all rule components existing in the Target property for that rule.\
It will then copy all template rule component existing in that base property to the target properties.\
No history is saved from the existing rule component, which will make revision check very hard.

## SyncComponents

You can pass down a list of component names or componentIds.\
It takes 3 arguments:\
Arguments:
* componentsName : REQUIRED : The list of component names to sync
* componentsId : REQUIRED : The list of component ID to sync
* publishedVersion : OPTIONAL : if you want to take the version that has been published

## syncFromLibrary

This method allows you to take a library in your base property and sync all of the components in that library to the target properties.
Arguments: 
* library : REQUIRED : the name or the ID of the library to sync from.
* state : OPTIONAL : the state of the library to sync from. Default: 'published', possible states: "development", "submitted", "approved", "rejected", "published"
* forceCreation : OPTIONAL : If set to True, it will create the element sync if it does not exist in the target property. Set to `False`, it will prevent that behavior. Default: `False`.
* libraryLinked : OPTIONAL : If set to True, it will use library linked components for comparison. Default: `True`.
* publishedVersion : OPTIONAL : If set to True, it will compare the components to the published version in the target properties. Default: `False`.
* dryRun : OPTIONAL : If set to True, will only check the sync status of the components without actually syncing them. Default `False`. Possible values: `True`, `False`
* verbose : OPTIONAL : Keyword argument to print details of the synchronization. Default: False.

**Note**: A library is not created automatically, so you will need to create a new one via the `createTargetsLibrary` method.

### Behaviors for syncFromLibrary
By default, the method will sync the rules and data elements present in the library as they are in the library.
If the `publishedVersion` is set to True, it will try to sync the version that has been published in the base property to the targets.\
If the `libraryLinked` is set to `False` and the `publishedVersion` is set to `False` (default), it will try to sync the latest version of the components present in the base property library to the targets.\

Extensions included in the library are synchronized first through `syncComponent`, rather than only requesting an extension upgrade. They are matched by name and use the current base property's extension configuration, not a library-linked or published extension revision. Existing target extensions are updated, and missing extensions are created only with `forceCreation=True`. Target component filters still apply.
The returned dictionary is keyed by component name and contains per-target status dictionaries, or an error message when a component fails to synchronize. Component failures are printed and do not prevent the remaining components from being processed.

## syncExtensions

This method allows you to sync the extension(s) from the base property to the target properties.\
It will check if the extension is already installed in the target property, if not, it will install it if you have used the forceCreation parameter. Note that we cannot guarantee the same version as only the latest version is available for installation.\
If the extension(s) is already installed, it will check if the settings are the same, if not, it will update the settings to match the base property.\
Arguments:
* regex : OPTIONAL : If you want to filter the extensions name to sync based on a regex pattern. Default: None (sync all extensions)
* forceCreation : OPTIONAL : If set to True, will force the creation of the extension even if it already exists. Default: False
* dryRun : OPTIONAL : If set to True, return a read-only comparison report instead of synchronizing. Default: False. See [Dry-run synchronization](#dry-run-synchronization).

## syncDataElements
Synchronizing the data elements in the base property to the target properties.
Arguments:
*  regex : OPTIONAL : If you want to filter the data elements to sync based on a regex pattern. Default: None (sync all data elements)
*  forceCreation : OPTIONAL : If set to True, it will sync the data elements even if they do not exist in the target properties. If set to False, it will only sync the data elements that already exist in the target properties. Default: False.
*  publishedVersion : OPTIONAL : If set to True, it will sync the latest published version of the data elements. Default: False.
*  ignoreDisabled : OPTIONAL : If set to True, skip data elements whose selected source revision has `enabled=False`. Default: False.
*  dryRun : OPTIONAL : If set to True, return a read-only comparison report instead of synchronizing. Default: False. See [Dry-run synchronization](#dry-run-synchronization).
*  warningHandler : OPTIONAL : Callback receiving the full warning text instead of printing it. Can be passed positionally after `dryRun`, or by keyword. Default: None (plain `print`).
*  ignoreEnabled : OPTIONAL : If set to True, synchronize only data elements whose selected source revision has `enabled=False`. Cannot be combined with `ignoreDisabled=True`. Default: False.

## SyncRules
It will synchronize the rules in the base property to the target properties.
Arguments:
*  regex : OPTIONAL : If you want to filter the rules to sync based on a regex pattern. Default: None (sync all rules)
*  forceCreation : OPTIONAL : If set to True, it will sync the rules even if they do not exist in the target properties. If set to False, it will only sync the rules that already exist in the target properties. Default: False.
*  publishedVersion : OPTIONAL : If set to True, it will sync the latest published version of the rules. Default: False.
*  ignoreDisabled : OPTIONAL : If set to True, skip rules whose selected source revision has `enabled=False`. Default: False.
*  dryRun : OPTIONAL : If set to True, return a read-only comparison report instead of synchronizing. Default: False. See [Dry-run synchronization](#dry-run-synchronization).
*  warningHandler : OPTIONAL : Callback receiving the full warning text instead of printing it. Can be passed positionally after `dryRun`, or by keyword. Default: None (plain `print`).
*  ignoreEnabled : OPTIONAL : If set to True, synchronize only rules whose selected source revision has `enabled=False`. Cannot be combined with `ignoreDisabled=True`. Default: False.

For both methods, `publishedVersion=True` skips components that have no published source revision, including during dry runs. A warning identifies the base property, component type and name, and target properties. Skipped components retain an empty per-target dictionary (`{}`) in the returned results, and the remaining components continue processing. Other errors still raise. Calling `syncComponent` directly with a component that has no published revision and `publishedVersion=True` still raises an `IndexError`.

Warnings use plain `print` by default. The CLI passes a `warningHandler` that renders them in yellow with Rich, without changing library output or redirecting global stdout.

For both methods, `ignoreDisabled=True` checks the selected source revision, not the target's enabled state. With `publishedVersion=True`, it checks the latest published source revision rather than the current draft. Disabled components are not created or updated, even with `forceCreation=True`. During normal synchronization they retain an empty per-target dictionary; during dry runs they retain source metadata and an ignored-component message for each target.

`ignoreEnabled=True` reverses this filter: enabled source components are not created or updated, and only disabled source components are synchronized. It uses the same revision selection and skipped-component result format. Setting both `ignoreDisabled=True` and `ignoreEnabled=True` raises `ValueError`.

```python
synchronizor.syncRules(ignoreDisabled=True)
synchronizor.syncDataElements(ignoreDisabled=True, publishedVersion=True)
synchronizor.syncRules(ignoreEnabled=True)
```

## Dry-run synchronization

`syncRules`, `syncDataElements` and `syncExtensions` accept `dryRun=True` (default: `False`). They call [checkComponentSync](#checkcomponentsync) for each selected source component instead of synchronizing it. Dry runs still require API access for reads, but do not create, update or delete remote components.

```python
rule_report = synchronizor.syncRules(regex=r"^Page", dryRun=True)
data_element_report = synchronizor.syncDataElements(
    publishedVersion=True,
    ignoreDisabled=True,
    dryRun=True,
)
extension_report = synchronizor.syncExtensions(dryRun=True)
```

The returned dictionary is keyed by component name. Each non-empty result contains `base-enabled` and `base-published` booleans for the selected source revision, plus a comparison message for each target property. For example:

```python
{
    "Page View": {
        "Target Property 1": "Similar",
        "Target Property 2": "Rule does not exist in Target",
        "base-enabled": True,
        "base-published": False,
    }
}
```

* `Similar` means the checked configuration matches; otherwise the message describes differences or a missing component.
* For rules and data elements, `ignoreDisabled=True` reports `Component is disabled and will be ignored during synchronization` for each target when the selected source revision is disabled.
* For rules and data elements, `ignoreEnabled=True` reports `Component is enabled and will be ignored during synchronization` for each target when the selected source revision is enabled.
* For rules and data elements, `publishedVersion=True` compares the latest published source and target revisions. A missing published source revision produces a warning and `{}` for that component. A target without a published revision falls back to its current version with a `(draft)` or `(not published)` annotation.
* Without `publishedVersion=True`, comparisons use the component versions loaded into the synchronizer. Extension dry runs use this current-version comparison.

This is a comparison report, not a complete synchronization plan. Missing components are reported the same way with or without `forceCreation=True`; dry runs do not label them as "would create". Per-target [dynamic component filters](#dynamic-component-filter) are not applied to these comparisons. Published-mode results compare published revisions, not any pending target draft changes.

## createTargetsLibrary

The synchronizer will automatically track the component that has been updated via the module.\
When you are done synchronizing your components, you can run this method to create a library, that will contain all the elements you synchronized.\
The library will be available within all of your synch properties.

You can pass a name to define the library name that is created.\
The name is then used to match if a library already exist with that name, in the case it exists, it will use this library name.\
Note that the match looked for is using regular expression (`re.search`) to find a match in the existing libraries name.\
Arguments:
* name : REQUIRED : Name of the library to create or to use.
* assignEnv : OPTIONAL : If you want to automatically assign an environment to the library and build it. Default False. 
  Possible values: `True`, `False` or a `string` which is the name of the environment you want to assign to the library.\
  If `True`, it will try to find a free environment and assign it to the library. If none is available, it will not assign any environment to the library.\
  If the name of the environment is provided, it will try to assign it to that library. If the environment is already used in a Library, it will remove that association and assign it to the new library. (A print statement will be printed to warn about that change of association)

## renameComponent

You can use the `renameComponent` method before you synchronize a renamed component in the base property.\ This way the name will be equals in all of the properties and the synchronization can happen.\
The Synchronizer can only use the name as common key between properties, therefore, if you need to change the name of a component in the base property, you would need to change that name as well in all of the target properties as well before doing the sync.
Otherwise, the component will not be recognized and the sync will not happen.
Arguments:
* old_name : REQUIRED : The name you want to replace.
* new_name : REQUIRED : The new name to be given to that component.

## checkComponentSync

Check if the component,from the base property, is synced to the different target properties.
It can also check for the Extensions.\
It will return a dictionary with the key being the target property and the value being the result of the evaluation, such as {targetProperty: 'Similar'} when component have same settings or {targetPropery : '<difference>'} when component do not have same settings.\
See below for differences.\
For rules and data elements, enabled-state differences are checked in both current and published modes. A matching configuration does not override an enabled-state difference with `"Similar"`. When a data element has multiple differences, they are returned together as a comma-separated message. Library dry runs use the same comparison logic.
Arguments:
* componentName : REQUIRED : the name of the component to compare
* componentID : REQUIRED : the id of the component to compare
* publishedVersion : OPTIONAL : if you want to compare to the version that has been published in your base vs the published version of your target.
possible kwargs:
* action_setting_path : [str,list] : The dot notation of the paths you want to verify for the settings object. ex: ["code","customAttributes"]. If not provided, the complete settings are compared.
* condition_setting_path : [str,list] : The dot notation of the paths you want to verify for the setting object . ex: ["id",""]. If not provided, the complete settings are compared
* event_setting_path : [str,list] : The dot notation of the paths you want to verify for the setting object . ex: ["id",""]. If not provided, the complete settings are compared
* ignoreDisabled : bool : If True, return source metadata and `Component is disabled and will be ignored during synchronization` for every target when the selected source revision is disabled. Default: False.
* ignoreEnabled : bool : If True, return source metadata and `Component is enabled and will be ignored during synchronization` for every target when the selected source revision is enabled. Default: False.

### Check realised for component

The script will provide these evaluations:
For Extensions: 
* It will check if the extension is also present in that property. (returns the following sentence `f'Extension "{extension_name}" is not present'` if not the case )
* It will check if the same version of the extension is used (return the following sentence  `f'Extension version is different: {version_base} vs {version_target}` in case different versions)
* It will check if the same settings has been applied (return `'Extension settings are different'` if not the same)

For Rules:
* It will check if the rule exist in the target property (if not, returning `"Rule does not exist in Target"`)
* It will check if the rules contain the same number of ruleComponents (return `"The rule does not have the same number of components"` in case different numbers)
* It will check if the enabled state is the same than your base (if not, returning `"Rule enabled status is different"`)
* It will check if the published state is the same than your base (if not, returning `"Rule published status is different"`)
* It will check each ruleComponent if it can be found (based on name) and generate a list of differences based on each component check:
  * If the ruleComponent name cannot be found in the target property : return `f'component {rule-component-name} does not exist in Target'`
  * If the ruleComponent is an event it will check if the order of the event is different. If different, it will return: `rule_order is different`
  * If the ruleComponent is an condition or an action it will check if the tiemout is different. If different, it will return: `f"condition|action {rule-component-name} timeout is different"`
  * If the ruleComponent cannot be found in the target rule, it will add the following elements: `'component {rule-component-name} does not exist in Target'`
  * If the ruleComponent name is found and the settings are different : return `f'<componentType> {rule-component-name} has different settings'`.\
  ComponentType can be: `event, condition, action`\
  The settings can be check globally or you can specify a specific part of the setting to be checked (see `possible kwargs`)
  * If the ruleComponent are all similar, then the result will be `Similar` 


For Data Elements:
* It will check if the Data Element name can be found : return `f'Data Element "{data-element-name}" does not exist in Target'` if not found
* If Data Element (based on name) is found and settings are the same : return `"Similar"`, else return `"Data Element settings are different"`

#### Additional elements
On top of the different properties check, additional information will be provided for the base component: 
* `base-published`: If the current component check is published.\
  **IMPORTANT NOTE**: When you using the `publishedVersion` parameter set to True, most of the element will be set to Published. In reverse, it is not because the component current version is not published that it has never been published. Use the `publishedVersion` to ensure this.
* `base-enabled`: If the current component check is enabled. 


#### Similar vs Same
The idea of checking the similarity of 2 components is partially done as not everything can be tested during the check.\
For that reason, the wording `Similar` is used and not `Same` as they are not technically the same. (different ids, different things.)

#### publishedVersion for checking
In the case that you want to compare the published versions, 2 similar problems could occure: 
- **The base component has no published revision**. Direct comparisons raise an exception. Bulk `syncRules` and `syncDataElements` dry runs warn and skip the component instead, returning `{}` for it.
- **One or all target properties have no published revision of the component**. The comparison falls back to the current target version and adds `(draft)` for data elements or `(not published)` for rules and extensions.

These annotations always refer to the target property.

## Dynamic Component filter

You could use a data element to store some rule on how the synchronization can be done. This can serve as a configuration file for your synchronization.This Data Element is expected to follow a particular data structure.

The data element is an array of objects, each object should contain these keys: 

* name : name of the rule
* targetProperties : string (can be a **VALID** regular expression) that will look at the target property. _It must be unique_.
* exclComponents : the list of component to exclude during the sync (can be empty, can use regular expression)
* inclComponents : the list of components to include (can be empty, can use regular expression)
                  If the list is not empty, then the list is the only source of truth for syncing the component.
                  If the list is empty, everything that is not in the exclComponent list will be synced

If a component is not found in any of these rules, it will be automatically mapped in all of the properties you want to sync.
An example on how the data element looks like:

```JS
[
  {
    'name':'myName',
    'targetProperties':'.+ some condition .+ ',
    'exclComponents':[
        'DE - My Data Element',
        'RL - My Rule'
      ],
    'inclComponents':[
        'somecomponent name'
      ]
  }
]
```
**NOTE** : The JSON representation should be flawless and the regular expression used as well, otherwise the script can break trying to decrypting it. 

### Dynamic Component Filtering options

#### Data Elements

You can pass a Data Element name during the instanciation of the `Synchronizer`. This data element needs to resides in the base property and it will contain a **valid** JSON that will describe the different rules that will apply during the synchronization.\
The format of the JSON representation for the data element is [explained above](#dynamic-component-filter)\
The data element name needs to be passed in the `dynamicRuleComponent` parameter.

Hence the code would look like this for instantiation:
```python

import launchpy as lp

lp.importConfigFile('config.json')
synchronizor = lp.Synchronizer(base='Prop1',targets=['Prop2'],dynamicRuleComponent='dataElementName')

```

#### Code

You can also provide the JSON representation of the filter used for synchronization via a dictionary, directly in your notebook.\
A method called `dynamicFiltering` allows you to load a dynamic filter directly within the python application and do not require the creation of data element for it.

So after instantiation, you can now pass the rule such as: 

```python
import launchpy as lp

lp.importConfigFile('config.json')
synchronizor = lp.Synchronizer(base='Prop1',targets=['Prop2'])
myRules = [
  {
    'name':'myName',
    'targetProperties':'.+ some condition .+ ',
    'exclComponents':[
        'DE - My Data Element',
        'RL - My Rule'
      ],
    'inclComponents':[
        'somecomponent name'
      ]
  }
]

synchronizor.dynamicFiltering(myRules)

```


### Dynamic Component filter check

Once you have loaded your dynamic component rules in your Synchronizer class, you can access 2 attributes to verify the correct setup.

* `dict_config` 
The `dict_config` attribute will be a copy of your data element setup, but a dictionary instead of an array where all of the target properties rule will be a key.\
These keys containing the include and exclude components to be deal with. 

* `target_configs`
The `target_configs` attribute will show you how the configuration you have passed is being applied to each of the target properties you want to sync to.
It basically merge all rules and components depending on the targetProperties rules or name you have passed.

### Logic of that Dynamic Component filter

The logic that will be applied during the sync is the following:

* IF there is a `target_configs` setup, we will use it to verify that the component can be sync.
* IF the Target property that is currently being sync is in the list:
  * IF the component is in the `exclComponents` list: It will **not** be synced
  * IF there is a list of `inclComponents` for that target property (and not empty)
    * IF the component name is in that list, **and not** in the `exclComponents` list, it will be sync
    * IF the component name is in that list **and** in the `exclComponents` list, it will **NOT** be sync
  * IF there is no list of `inclComponents` for that target property (or empty list), **and not** in the `exclComponents` list, the component will be synced
* ELSE: it will be sync

### Regular expression in Python

One common issue seeing the pattern used in Regular Expression is the use of the quantifier `*` without any character before.\
This can lead to some errors when using the following regular expression: `*some pattern*`\
This type of pattern needs to be replaced by `.*some pattern.*`\

The `*` is a quantifier that needs to have a character before it so it can know which character or pattern to repeat (or not).