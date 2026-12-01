# Admin class for launchpy

The Admin class is the first class that you would like to instantiate in order to retrieve useful information for further usage of the launchpy module.\
This class enables you to realize actions that are within administrative panel.

## Menu

- [Admin class for launchpy](#admin-class-for-launchpy)
  - [Menu](#menu)
  - [getCompanyId](#getcompanyid)
    - [getProperties](#getproperties)
    - [searchComponent](#searchcomponent)
    - [getAuditEvents](#getauditevents)
    - [createProperty](#createproperty)
    - [Other methods](#other-methods)
    - [Extension Packages](#extension-packages)

You can instantiate the Admin class once you have imported the information  

## getCompanyId

The most important method to use is the `getCompanyId` method that will return the company ID from your adobe IO connector.\
You can access your company ID by doing the following code:

```python
import launchpy as lp

lp.importConfigFile('myconfig.json')

admin = lp.Admin()
myCid = admin.getCompanyId()

## can be access via your variable
myCid
## or saved attribute
admin.COMPANY_ID

```

As you may have noted the result is automatically stored in the `COMPANY_ID` attribute of your instance.

### getProperties

This method takes one argument (the company id) and it will return a list of property that you will be able to feed the Property class.\
Following the previous example:

```python
myProperties = admin.getProperties(myCid)

## can be access via your variable
myProperties
## or saved attribute
admin.properties

```

### searchComponent

Search for rules, data elements, and extensions whose names contain a given string across the organization's properties.

* `componentName`: Required. The component name or part of its name to search for (case-sensitive).
* `filterProperty`: Optional. A regular expression used to filter property names.

```python
matches = admin.searchComponent("Checkout", filterProperty=r"^Production")
```

Returns a list of dictionaries containing `property` (the property name) and `type` (`rule`, `dataElement`, or `extension`). Component names, IDs and definitions are not included. Each matching component contributes an entry, so the same property and type can appear more than once.
If an exception occurs while searching a property, the property name and error are printed, that property is skipped, and the remaining searches continue.

The same search is available in the CLI through [search_component](./cli.md#search_component).

### getAuditEvents

You can request Audit Events directly from the Admin instance.\
These events will give you information about what has happened on your different properties so it is property agnostic.\
The method takes those arguments:
* page_size : How many result per page. (default 50 - max 100)
* nb_page : How many page to return. (default 10)
* type_of : event to look for.

As you can see, we can only have 10 pages of 100 results.

### createProperty

It takes several arguments:

* the company id
* a name
* the platform (by default it is web)
* return_class : a Boolean if you want to return an instance of the Property class.

It returns either the instance of the Property class or the object returned by the API.

### Other methods

* updateProperty : Update a property based on the information passed in the attributes.
  Arguments:
  * propertyId : REQUIRED : The property ID to be updated
  * attributes : REQUIRED : the dictionary containing the attributes to be updated
          more info here https://developer.adobelaunch.com/api/reference/1.0/properties/update/


* deleteProperty : Delete a property based on the information passed in the attributes.
  Arguments:
  * propertyId : REQUIRED : The property ID to be deleted



### Extension Packages

When creating a new property, you may want to see the possible packages that you can install. There is a method available in the core components to access the available module.

* getExtensionsCatalogue: returns a list of the extension available for your company.
  Arguments:
  * availability : OPTIONAL : to filter for a specific type of extension. ("public" or "private")
  * name : OPTIONAL : to filter for a specific extension name (contains method)
  * platform : OPTIONAL : to filter for a specific platform (default "web", mobile possible)
  * save : OPTIONAL : save the results in a txt file (packages.txt). Default False.

You will need to use the name, the display name and the platform

