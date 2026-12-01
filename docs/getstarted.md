# Getting Started with the python wrapper for Launch API

On this page, an intro on how to start with the wrapper for Launch.

## Menu

- [Getting Started with the python wrapper for Launch API](#getting-started-with-the-python-wrapper-for-launch-api)
  - [Menu](#menu)
  - [1. Create an Adobe IO console account](#1-create-an-adobe-io-console-account)
  - [2. Download the library](#2-download-the-library)
  - [3. Setup a JSON with your information](#3-setup-a-json-with-your-information)
    - [3. Bis Multi Org Setup](#3-bis-multi-org-setup)
  - [4. Import the configuration file](#4-import-the-configuration-file)
    - [4. Bis Multi Org Setup](#4-bis-multi-org-setup)
    - [Proxy configuration](#proxy-configuration)
  - [5. Instantiate the Admin class \& get Company ID to retrieve properties](#5-instantiate-the-admin-class--get-company-id-to-retrieve-properties)
  - [6. Instanciate your Property class](#6-instanciate-your-property-class)
  - [7. Use the property methods or Library methods](#7-use-the-property-methods-or-library-methods)


## 1. Create an Adobe IO console account

First you should create an Adobe IO account and connect to a Product Profile.
You can also create an Adobe IO account and then go to the product Profile in Adobe Admin Console to contect to your Adobe IO account.
When you create your Adobe IO account, you need to set a certificate, keep the key nearby because you will need it.
You can follow this [tutorial](https://www.datanalyst.info/python/adobe-io-user-management/adobe-io-jwt-authentication-with-python/)

## 2. Download the library

You can download the library from [here](https://github.com/pitchmuc/launchpy.git) and install it directly in your python3X/Lib.
or by doing the following command line: pip install launchpy

## 3. Setup a JSON with your information

Starting with the wrapper, you can import it and create a template for the JSON file that will store your credential to your Adobe IO account.

```python
import launchpy as lp
lp.createConfigFile()
```

It takes these parameters: 
* filename : OPTIONAL : The name of the JSON file to create. Default: "config_launch.json"
* auth_type : OPTIONAL : The type of authentication to use. Default: "oauthV2".
* scope : OPTIONAL : The scope of the authentication. Default: "https://ims-na1.adobelogin.com/s/ent_reactor_admin_sdk".
  if any problem occurs, you can update the scope to "https://ims-na1.adobelogin.com/s/ent_reactor_sdk"
* multi_org : OPTIONAL : If set to True, it will create a multi-org config file. Default: False.


The config JSON will look like: 

```JSON
{
    "org_id": "<orgID>",
    "client_id": "<client_id>",
    "secret": "<YourSecret>",
    "scopes": "<scopes>",
}
```

This will create a JSON and you will need to fill it with the information available in your adobe io account.

**NOTE**: scope in the config file has evolved over time so you can change it. Following this [link](https://www.adobe.io/authentication/auth-methods.html#!AdobeDocs/adobeio-auth/master/JWT/Scopes.md) to see the different scope possible.\
You can change the `scope` attribute for one of these values: `"https://ims-na1.adobelogin.com/s/ent_reactor_admin_sdk"` or `"https://ims-na1.adobelogin.com/s/ent_reactor_sdk"`
By default, I will test the dev scope if the scope provided fails. So normally nothing you need to do.


### 3. Bis Multi Org Setup

In case you have a multi IMS Org setup and you would need to do synchronization between different IMS Org, you can use the `multi_org` parameter to create a multi-org config file.\
This will change your JSON file into a list, and add the `org_name` attribute.\
So your config file will look like this: 
```JSON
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


## 4. Import the configuration file

Once this is done, you can import the configuration file.
I would recommend to store the config file and the key in the folder that you are using, however, the element will work if you are using correct path.

```python
lp.importConfigFile('myconfig.json')
```

### 4. Bis Multi Org Setup

In case you are loading multi org setup, you need to have the `org_name` attribute filled.\
So your config file will look like this: 
```JSON
[
    {
    "org_id": "<orgID>",
    "client_id": "<client_id>",
    "secret": "<YourSecret>",
    "scopes": "<scopes>",
    "org_name": "org_name1"
    },
    {
    "org_id": "<orgID>",
    "client_id": "<client_id>",
    "secret": "<YourSecret>",
    "scopes": "<scopes>",
    "org_name": "org_name2"
    }
]
```


### Proxy configuration

To connect through a proxy, pass the optional `proxy` URL to `configure`.
The same proxy is used for both HTTP and HTTPS:

```python
lp.configure(
    org_id="your-org@AdobeOrg",
    client_id="your-client-id",
    secret="your-secret",
    scopes="your-scopes",
    proxy="http://proxy.example.com:8080",
)
```

Alternatively, add `proxy` to your configuration JSON and load it with
`lp.importConfigFile("myconfig.json")` as usual:

```json
{
    "org_id": "your-org@AdobeOrg",
    "client_id": "your-client-id",
    "secret": "your-secret",
    "scopes": "your-scopes",
    "proxy": "http://proxy.example.com:8080"
}
```

The proxy URL includes its scheme and port.
An HTTPS destination commonly uses an `http://` proxy
URL, which tunnels HTTPS with CONNECT; use `https://` only if the proxy itself
requires TLS. TLS certificate verification remains enabled.

For proxy authentication, use `http://username:password@proxy.example.com:8080`,
URL-encoding special characters in the username and password. Treat files and
command-line arguments containing proxy credentials as secrets.

In a multi-org JSON file, put `proxy` inside each organization's object.
Organizations can use different proxies, or omit the field independently.
To override the file's proxy for every imported organization, use
`lp.importConfigFile("myconfig.json", proxy="http://other-proxy:8080")`.

The settings apply to initial OAuth token acquisition, token refresh, all API
methods and their retries, and asynchronous rule-component downloads during
`extractProperty`. Configure before creating `Admin`, `Property`, `Library`,
or `Synchronizer` instances; existing connectors retain their configuration.
Calling `configure` again without `proxy` clears the previous explicit
proxy for that organization.

Omitting `proxy` or passing `None` preserves the HTTP libraries'
normal environment-based behavior (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`,
and `NO_PROXY`). This does **not** disable environment proxies.
Empty strings and non-string proxy values are rejected.
Existing configuration files without a proxy require no changes.

## 5. Instantiate the Admin class & get Company ID to retrieve properties

Once all of these setup steps are completed, you can instantiate the `Admin` class.
The `Admin` class provides different methods that will return important information going forward.
The first method is the `getCompanyId()`, that will return you the company ID that is attached to your Adobe IO account.
You will use the *companyId* to retrieve the different properties.

```python
import launchpy as lp
lp.importConfigFile('myconfig.json')
admin = lp.Admin()
myCid = admin.getCompanyId()

myProperties = admin.getProperties(myCid)
```

This will return you a list of properties.

**NOTE**: The getCompanyId will also save the value inside an attribute (`COMPANY_ID`) of your instance.\
The getProperties will also save the value inside a class attribute (`properties`).\
Therefore, the different information can also be found like this:

```python
## Return the companyId after the usage of the getCompanyId() method
admin.COMPANY_ID

## Return the list of properties after the usage of the getProperties() method
admin.properties
```

## 6. Instanciate your Property class

You can use one of your element of the list return to instantiate the work on a property.
I usually select the property by name by doing the following :

```python
myProperty = [prop for prop in myProperties if prop['attributes']['name'] == "mypropertyName"][0]
mypropertyName = lp.Property(myProperty) ## here instanciation
```

## 7. Use the property methods or Library methods

When you have instanciate the property, you can start using the different methods hosted in the property class.
Example:

```python
dataelements = mypropertyName.getDataElements()
```

You can have a more complete view of the methods on the [property documentation](./property.md)

you can also use the libray class to publish the changes, more details on the [library class](./library.md)

Global documentation link [launchpy starting page](./main.md).
