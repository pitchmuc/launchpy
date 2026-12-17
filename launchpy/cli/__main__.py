import launchpy
from launchpy.config import config_objects, headers
from launchpy.configs import _validate_proxy
import argparse, cmd, shlex, json
from functools import wraps
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.panel import Panel
from pathlib import Path
import pandas as pd
from datetime import datetime, timedelta
from typing import Any, Concatenate, ParamSpec, ParamSpecKwargs, TextIO
from collections.abc import Callable, Iterator
import os
import threading
from contextlib import contextmanager
from copy import deepcopy
import warnings

def _build_sync_log_path(directory: Path | None = None, now: datetime | None = None) -> Path:
    """Build a unique timestamped log_<timestamp>.txt path."""
    target_dir = directory if directory is not None else Path.cwd()
    current_time = now if now is not None else datetime.now()
    timestamp = current_time.strftime("%Y%m%d_%H%M%S")
    log_path = target_dir / f"log_{timestamp}.txt"
    if not log_path.exists():
        return log_path
    microsecond_stamp = f"{timestamp}_{current_time.strftime('%f')}"
    log_path = target_dir / f"log_{microsecond_stamp}.txt"
    counter = 1
    while log_path.exists():
        log_path = target_dir / f"log_{microsecond_stamp}_{counter}.txt"
        counter += 1
    return log_path

def _sanitize_log_line(message: str) -> str:
    """Normalize embedded line breaks so each logged message occupies a single line."""
    return message.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")

def _format_log_header(command: str, parsed_args: argparse.Namespace) -> str:
    """Format the first log line with the command and all parsed argument values."""
    params = ", ".join(f"{key}={value!r}" for key, value in vars(parsed_args).items())
    return f"command={command} | {params}" if params else f"command={command}"

@contextmanager
def _capture_shortened_path_warnings():
    """Collect ShortenedPathWarning messages for styled CLI output while forwarding other warnings."""
    messages: list[str] = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", launchpy.ShortenedPathWarning)
        try:
            yield messages
        finally:
            for warning_item in caught:
                if issubclass(warning_item.category, launchpy.ShortenedPathWarning):
                    messages.append(str(warning_item.message))
                else:
                    warnings.showwarning(
                        warning_item.message,
                        warning_item.category,
                        warning_item.filename,
                        warning_item.lineno,
                        warning_item.file,
                        warning_item.line,
                    )

def str2bool(v):
    if isinstance(v, bool):
        return v
    if v.lower() in ('yes', 'true', 't', 'y', '1'):
        return True
    elif v.lower() in ('no', 'false', 'f', 'n', '0'):
        return False
    else:
        raise argparse.ArgumentTypeError('Boolean value expected.')

P = ParamSpec("P")

def property_required(f:Callable[Concatenate["PropertyCLI", P], None]) -> Callable[Concatenate["PropertyCLI", P], None]:
    """Decorator to block commands if not logged in."""
    @wraps(f)
    def wrapper(self:"PropertyCLI", *args:P.args, **kwargs:P.kwargs) -> None:
        if not hasattr(self, 'property') or self.property is None:
            print("(!) Access Denied: You must setup a property first.")
            return
        return f(self, *args, **kwargs)
    return wrapper

def login_required(f:Callable[Concatenate["MainShell", P], None]) -> Callable[Concatenate["MainShell", P], None]:
    """Decorator to block commands if not logged in."""
    @wraps(f)
    def wrapper(self:"MainShell", *args:P.args, **kwargs:P.kwargs) -> None:
        if (not hasattr(self, 'cid') or self.cid is None):
            print("(!) Access Denied: You must configure your connection first.")
            return
        return f(self, *args, **kwargs)
    return wrapper

def clear_terminal():
    """Clears the terminal screen based on the OS."""
    # os.name is 'nt' for Windows, 'posix' for Mac/Linux
    os.system('cls' if os.name == 'nt' else 'clear')

console = Console()

class PropertyCLI(cmd.Cmd):
    def __init__(self, property: launchpy.Property):
        super().__init__()
        self.prompt = f"{property.name}> "
        self.property = property
        self.data_elements = None
        self.rules_components = None
        self.rules = None
    
    @property_required
    def do_get_extensions(self, arg):
        """Get all extensions in the property and list them."""
        parser = argparse.ArgumentParser(prog='get_extensions', add_help=True)
        parser.add_argument("-s", "--save", help="Save extensions to a CSV file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            extensions = self.property.getExtensions()
            table = Table(title=f"Extensions for {self.property.name}")
            table.add_column("ID", style="cyan", no_wrap=True)
            table.add_column("Name", style="magenta")
            table.add_column("Version", style="green")
            table.add_column("Published", style="yellow")
            for ext in extensions:
                ext_id = ext['id']
                ext_name = ext['attributes']['name']
                ext_version = ext['attributes']['version']
                ext_published = str(ext['attributes']['published'])
                table.add_row(ext_id, ext_name, ext_version, ext_published)
            console.print(table)
            if args.save:
                df = pd.DataFrame([{
                    "id": ext['id'],
                    "name": ext['attributes']['name'],
                    "version": ext['attributes']['version'],
                    "published": ext['attributes']['published']
                } for ext in extensions])
                df.to_csv(f"{(self.property.name)}_extensions.csv", index=False)
                console.print(f"Extensions saved to {(self.property.name)}_extensions.csv", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
        except SystemExit:
            return

    def do_get_extension(self,args:Any):
        """Get details for a specific extension by name."""
        parser = argparse.ArgumentParser(prog='get_extension', add_help=True)
        parser.add_argument("name", help="Name of the extension to get details for", type=str)
        parser.add_argument("-s", "--save", help="Save extension details to a JSON file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(args))
            extensions = self.property.getExtensions()
            matching_exts = [ext for ext in extensions if ext['attributes']['name'] == args.name]
            if not matching_exts:
                console.print(f"Extension '{args.name}' not found in this property.", style="red")
                return
            ext = matching_exts[0]
            console.print_json(json.dumps(ext, indent=4))
            if args.save:
                with open(f"{args.name}_extension.json", "w") as f:
                    json.dump(ext, f, indent=4)
                console.print(f"Extension details saved to {args.name}_extension.json", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    @property_required
    def do_get_rules(self, arg):
        """Get all rules for the property."""
        parser = argparse.ArgumentParser(prog='get_rules', add_help=True)
        parser.add_argument("-n", "--name", help="Filter rules by name (partial match, non-case sensitive)", type=str, default=None)
        parser.add_argument("-p", "--published", help="Filter rules by published status (True/False/None). True filter for published rules only, False for unpublished rules, None returns everything", type=str, default=None)
        parser.add_argument("-s", "--save", help="Save rules to a CSV file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            arg_published = args.published
            if arg_published is None:
                arg_published = None
            elif arg_published.lower() == 'true':
                arg_published = True
            elif arg_published.lower() == 'false':
                arg_published = False
            rules = self.property.getRules(published=arg_published)
            self.rules = rules
            if args.name:
                rules = [rule for rule in rules if args.name.lower() in rule['attributes']['name'].lower()]
            table = Table(title=f"Rules for {self.property.name}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("Current Published State", style="yellow")
            for rule in rules:
                rule_id = rule['id']
                rule_name = rule['attributes']['name']
                if rule['attributes']['published']:
                    rule_published = "[green]Published[/green]"
                else:
                    rule_published = "Unpublished"
                table.add_row(rule_id, rule_name, rule_published)
            console.print(table)
            if args.save:
                df = pd.DataFrame([{
                    "id": rule['id'],
                    "name": rule['attributes']['name'],
                    "current_published_state": str(rule['attributes']['published'])
                } for rule in rules])
                df.to_csv(f"{(self.property.name)}_rules.csv", index=False)
                console.print(f"Rules saved to {(self.property.name)}_rules.csv", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    def do_get_rule(self, arg):
        """Get details for a specific rule by name."""
        parser = argparse.ArgumentParser(prog='get_rule', add_help=True)
        parser.add_argument("-n", "--name", help="Name of the rule to get details for", type=str)
        parser.add_argument("-id", "--id", help="ID of the rule to get details for (overrides name if both provided)", type=str)
        parser.add_argument("-s", "--save", help="Save rule details to a JSON file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            if self.rules is None:
                rules = self.property.getRules()
                self.rules = rules
            else:
                rules = self.rules
            if args.id:
                matching_rules = [rule for rule in rules if rule['id'] == args.id]
            elif args.name:
                matching_rules = [rule for rule in rules if rule['attributes']['name'] == args.name]
            else:
                console.print("(!) Please provide either a rule name using the -n or --name option, or a rule ID using the -id or --id option.", style="red")
                return
            if not matching_rules:
                console.print(f"Rule '{args.name or args.id}' not found in this property.", style="red")
                return
            rule = matching_rules[0]
            console.print_json(json.dumps(rule, indent=4))
            if args.save:
                filename = f"rule_{launchpy.__safe_name__(args.name or args.id)}.json"
                with open(filename, "w") as f:
                    json.dump(rule, f, indent=4)
                console.print(f"Rule details saved to {filename}", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @property_required
    def do_get_rules_components(self, arg):
        """Get all components, possibly for a given rule, and save them to a CSV file if specified."""
        parser = argparse.ArgumentParser(prog='get_rules_components', add_help=True)
        parser.add_argument("-rn", "--rule_name", help="(Partial) Name of the rule to get components for", type=str,default=None)
        parser.add_argument("-rid", "--rule_id", help="ID of the rule to get components for (overrides rule_name if both provided)", type=str, default=None)
        parser.add_argument("-s", "--save", help="Save components to a CSV file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            if self.rules_components is None:
                rcs = self.property.getRulesComponents()
                self.rules_components = rcs
            else:
                rcs = self.rules_components
            if args.rule_id is not None:
                rcs = [rc for rc in rcs if rc['rule_id'] == args.rule_id]
                if not rcs:
                    console.print(f"Rule with ID '{args.rule_id}' not found in this property.", style="red")
                    return
            elif args.rule_name is not None:
                rcs = [rc for rc in rcs if args.rule_name.lower() in rc['rule_name'].lower()]
                if not rcs:
                    console.print(f"Rule '{args.rule_name or args.rule_id}' not found in this property.", style="red")
                    return
            title_suffix = f" for rule '{args.rule_name or args.rule_id}'" if args.rule_name or args.rule_id else ""
            table = Table(title=f"Components{title_suffix}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("Type", style="green")
            table.add_column("Rule Name", style="yellow")
            for component in rcs:
                component_id = component['id']
                component_name = component['attributes']['name']
                component_type = component['attributes']['delegate_descriptor_id'].split("::")[1]
                component_rule_name = component['rule_name']
                table.add_row(component_id, component_name, component_type, component_rule_name)
            console.print(table)
            if args.save:
                if args.rule_name:
                    folder = f"{launchpy.__safe_name__(args.rule_name)}"
                    Path(folder).mkdir(parents=True, exist_ok=True)
                    for comp in rcs:
                        component_id = launchpy.__safe_name__(comp['id'])
                        file_path = Path(folder) / f"{component_id}.json"
                        with open(file_path, "w") as f:
                            json.dump(comp, f, indent=4)
                    console.print(f"Components saved to folder '{folder}'", style="green")
                else:
                    df = pd.DataFrame([{
                        "id": comp['id'],
                        "name": comp['attributes']['name'],
                        "order": comp['attributes']['order'],
                        "rule_order": comp['attributes']['rule_order'],
                        "timeout": comp['attributes']['timeout'],
                        "current_published_state": comp['attributes']['published'],
                        'rule_name': comp['rule_name']
                    } for comp in rcs])
                    df.to_csv(f"{(self.property.name)}_components.csv", index=False)
                    console.print(f"Components saved to {(self.property.name)}_components.csv", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
        
    def do_get_rule_components(self, arg:Any):
        """Get all components for a specific rule by name or ID."""
        parser = argparse.ArgumentParser(prog='get_rule_components', add_help=True)
        parser.add_argument("-rn", "--rule_name", help="(Partial) Name of the rule to get components for", type=str, default=None)
        parser.add_argument("-rid", "--rule_id", help="ID of the rule to get components for (overrides rule_name if both provided)", type=str, default=None)
        parser.add_argument("-s", "--save", help="Save components to a JSON file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            rule = None ## fallback
            if self.rules is None:
                rules = self.property.getRules()
                self.rules = rules
            else:
                rules = self.rules
            if args.rule_id is not None:
                rule = [rc for rc in rules if rc['id'] == args.rule_id]
                if len(rule) == 0:
                    console.print(f"Rule with ID '{args.rule_id}' not found in this property.", style="red")
                    return
            elif args.rule_name is not None:
                rule = [rc for rc in rules if args.rule_name.lower() in rc['attributes']['name'].lower()]
                if len(rule) == 0:
                    console.print(f"Rule '{args.rule_name or args.rule_id}' not found in this property.", style="red")
                    return
            if rule is None: ## in case mixed up between get_rules_components and get_rule_components 
                return self.do_get_rules_components(arg)
            else:
                rcs = self.property.getRuleComponents(rule=rule[0])
            for rc in rcs:
                rc['attributes']['settings'] = json.loads(rc['attributes']['settings']) if rc['attributes']['settings'] else {}
            console.print_json(json.dumps(rcs, indent=4))
            if args.save:
                filename = f"components_{launchpy.__safe_name__(args.rule_name or args.rule_id)}.json"
                with open(filename, "w") as f:
                    json.dump(rcs, f, indent=4)
                console.print(f"Components saved to {filename}", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
        
    def do_get_data_elements(self,args:Any):
        """Get all data elements, or only the ones matching a name filter, for the property. Can save them in CSV file."""
        parser = argparse.ArgumentParser(prog='get_data_elements', add_help=True)
        parser.add_argument("-n", "--name", help="Filter data elements by name (partial match, non-case sensitive)", type=str, default=None)
        parser.add_argument("-p", "--published", help="Filter data elements by published status (True/False/None). True filter for published data elements only, False for unpublished data elements, None returns everything", type=str, default=None)
        parser.add_argument("-s", "--save", help="Boolean. Save data elements to a CSV file. Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False)
        try:
            args = parser.parse_args(shlex.split(args))
            arg_published = args.published
            if arg_published is None:
                arg_published = None
            elif arg_published.lower() == 'true':
                arg_published = True
            elif arg_published.lower() == 'false':
                arg_published = False
            des = self.property.getDataElements(published=arg_published)
            if args.name:
                des = [de for de in des if args.name.lower() in de['attributes']['name'].lower()]
            self.data_elements = des
            table = Table(title=f"Data Elements for {self.property.name}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("Current Published State", style="green")
            for de in des:
                de_id = de['id']
                de_name = de['attributes']['name']
                if de['attributes']['published']:
                    de_published = "[green]Published[/green]"
                else:
                    de_published = "Unpublished"
                table.add_row(de_id, de_name, de_published)
            console.print(table)
            if args.save:
                df = pd.DataFrame([{
                    "id": de['id'],
                    "name": de['attributes']['name'],
                    "current_published_state": de['attributes']['published']
                } for de in des])
                df.to_csv(f"{(self.property.name)}_data_elements.csv", index=False)
                console.print(f"Data elements saved to {(self.property.name)}_data_elements.csv", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    def do_get_data_element(self, args:Any):
        """Get details for a specific data element by name."""
        parser = argparse.ArgumentParser(prog='get_data_element', add_help=True)
        parser.add_argument("name", help="Name of the data element to get details for", type=str)
        parser.add_argument("-s", "--save", help="Save data element details to a JSON file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(args))
            if self.data_elements is None:
                des = self.property.getDataElements()
                self.data_elements = des
            matching_des = [de for de in self.data_elements if de['attributes']['name'] == args.name]
            if not matching_des:
                console.print(f"Data element '{args.name}' not found in this property.", style="red")
                return
            de = matching_des[0]
            console.print_json(json.dumps(de, indent=4))
            if args.save:
                filename = f"data_element_{launchpy.__safe_name__(args.name)}.json"
                with open(filename, "w") as f:
                    json.dump(de, f, indent=4)
                console.print(f"Data element details saved to {filename}", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
        
    @property_required
    def do_get_latest_published_version(self, arg):
        """Get the latest published version for the component."""
        parser = argparse.ArgumentParser(prog='get_latest_published_version', add_help=True)
        parser.add_argument("-n", "--name", help="Name of the component to get the latest published version for", type=str, default=None)
        parser.add_argument("-t", "--type", help="Type of the component (e.g. 'rule', 'data_element', 'extension') to get the latest published version for. Default None", type=str, default=None)
        parser.add_argument("-s", "--save", help="Save the latest published version details to a JSON file. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            if args.type and args.name is None:
                console.print("(!) Please provide a component name using the -n or --name option when using the -t or --type option.", style="red")
                return
            if args.type == "rule":
                if self.rules is None:
                    rules = self.property.getRules()
                    self.rules = rules
                element = [rule for rule in self.rules if rule['attributes']['name'] == args.name]
                if not element:
                    console.print(f"Rule '{args.name}' not found in this property.", style="red")
                    return
            if args.type == "data_element":
                if self.data_elements is None:
                    des = self.property.getDataElements()
                    self.data_elements = des
                element = [de for de in self.data_elements if de['attributes']['name'] == args.name]
                if not element:
                    console.print(f"Data element '{args.name}' not found in this property.", style="red")
                    return
            if args.type == "extension":
                exts = self.property.getExtensions()
                element = [ext for ext in exts if ext['attributes']['name'] == args.name]
                if not element:
                    console.print(f"Extension '{args.name}' not found in this property.", style="red")
                    return
            curr_version = element[0]
            revisions = self.property.getRevisions(element=curr_version)
            try:
                latest_version = self.property.getLatestPublishedVersion(revisions)
                if args.type == 'rule':
                    rcs = self.property.getOneRuleComponents(rule=latest_version)
                    folder = launchpy.__safe_name__(args.name)
                    Path(folder).mkdir(parents=True, exist_ok=True)
                    for el in rcs:
                        component_id = launchpy.__safe_name__(el['id'])
                        file_path = Path(folder) / f"{component_id}.json"
                        with open(file_path, "w") as f:
                            json.dump(el, f, indent=4)
                    rule_path = Path(folder) / f"{launchpy.__safe_name__(args.name)}_rule.json"
                    with open(rule_path, "w") as f:
                        json.dump(latest_version, f, indent=4)
                    console.print(f"Latest published version of rule '{args.name}' and its components saved to folder '{folder}'", style="green")
                else:
                    with open(f"{launchpy.__safe_name__(args.name)}_latest_version.json", "w") as f:
                        json.dump(latest_version, f, indent=4)
                    console.print(f"Latest published version of {args.type} '{args.name}' saved to {launchpy.__safe_name__(args.name)}_latest_version.json", style="green")
                if latest_version['id'] == curr_version['id']:
                    console.print(f"The latest published version of {args.type} '{args.name}' is the same as the current version.", style="green")
                else:
                    console.print(f"The latest published version of {args.type} '{args.name}' is different from the current version.", style="yellow")
            except IndexError:
                console.print(f"Rule '{args.name}' has no published versions.", style="yellow")
                return
            console.print_json(json.dumps(latest_version, indent=4))
            if args.save:
                filename = f"{launchpy.__safe_name__(args.name)}_latest_published_version.json"
                with open(filename, "w") as f:
                    json.dump(latest_version, f, indent=4)
                console.print(f"Latest published version details saved to {filename}", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
    
    @property_required
    def do_get_libraries(self, arg: Any):
        """Get all libraries for the property."""
        parser = argparse.ArgumentParser(prog='get_libraries', add_help=True)
        parser.add_argument("-s", "--save", help="Save libraries to a CSV file. Default False.", action="store_true", default=False)
        parser.add_argument("-st", "--state", help="Filter by library state. Possible values: 'development' (default), 'submitted', 'approved', 'rejected', 'published'", type=str, default="development")
        try:
            args = parser.parse_args(shlex.split(arg))
            libraries = self.property.getLibraries(state=args.state)
            table = Table(title=f"Libraries for {self.property.name}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("Build Required", style="green")
            for lib in libraries:
                lib_id = lib['id']
                lib_name = lib['attributes']['name']
                lib_build_required = str(lib['attributes']['build_required'])
                table.add_row(lib_id, lib_name, lib_build_required)
            console.print(table)
            if args.save:
                df = pd.DataFrame([{
                    "id": lib['id'],
                    "name": lib['attributes']['name'],
                    "buildRequired": lib['attributes']['build_required']
                } for lib in libraries])
                df.to_csv(f"{(self.property.name)}_libraries.csv", index=False)
                console.print(f"Libraries saved to {(self.property.name)}_libraries.csv", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @property_required
    def do_delete_library(self, arg):
        """Delete a library by name."""
        parser = argparse.ArgumentParser(prog='delete_library', add_help=True)
        parser.add_argument("name", help="Name of the library to delete", type=str)
        try:
            args = parser.parse_args(shlex.split(arg))
            libraries = self.property.getLibraries()
            matching_libs = [lib for lib in libraries if lib['attributes']['name'] == args.name]
            if not matching_libs:
                console.print(f"Library '{args.name}' not found in this property.", style="red")
                return
            lib_id = matching_libs[0]['id']
            self.property.deleteLibrary(lib_id)
            console.print(f"Library '{args.name}' deleted successfully.", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @property_required
    def do_delete_library_components(self,args:Any):
        """Delete all components in a library by library name."""
        parser = argparse.ArgumentParser(prog='delete_library_components', add_help=True)
        parser.add_argument("name", help="Name of the library to delete components from", type=str)
        try:
            args = parser.parse_args(shlex.split(args))
            libraries = self.property.getLibraries()
            matching_libs = [lib for lib in libraries if lib['attributes']['name'] == args.name]
            if not matching_libs:
                console.print(f"Library '{args.name}' not found in this property.", style="red")
                return
            lib_id = matching_libs[0]['id']
            self.property.deleteLibrary(lib_id,components=True)
            console.print(f"Components in library '{args.name}' deleted successfully.", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @property_required
    def do_create_env(self,args:Any):
        """Create a new environment based on Adobe host."""
        parser = argparse.ArgumentParser(prog='create_env', add_help=True)
        parser.add_argument("name", help="Name of the new environment", type=str)
        parser.add_argument("-sg", "--stage", help="Stage of the environment. Default 'development'. Possible values: 'development', 'staging', 'production'", type=str, default="development")
        try:
            args = parser.parse_args(shlex.split(args))
            host = self.property.getHost()
            host_id = [h['id'] for h in host if h['attributes']['name'] == 'Managed by Adobe'][0]
            self.property.createEnvironment(name=args.name,stage=args.stage,host_id=host_id)
            console.print(f"Environment '{args.name}' created successfully.", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
        except SystemExit:
            return
    
    def do_clear(self, arg) -> None:
        """Clear the terminal screen."""
        clear_terminal()

    def do_exit(self, arg):
        """Return to the main menu."""
        console.print(Panel("Returning to main menu..."),style="blue")
        return True  # Returning True breaks the cmdloop

    def do_EOF(self, args:Any) -> None:
        """Handle Ctrl+D"""
        console.print(Panel("Exiting...", style="blue"))
        return True

class SynchronizerCLI(cmd.Cmd):
    """Interactive shell for managing launchpy synchronizers."""
    def __init__(self, synchronizer: launchpy.Synchronizer):
        super().__init__()
        self.synchronizer = synchronizer
        self.prompt = f"synchronizer:{self.synchronizer.base['name']}> "
        self._log_file: TextIO | None = None
        self._log_lock = threading.Lock()

    @contextmanager
    def _sync_log_session(self, command: str, parsed_args: argparse.Namespace) -> Iterator[Path | None]:
        """
        Context manager that optionally opens a timestamped log file (`log_<timestamp>.txt`)
        for the duration of a sync command. When logging is enabled, writes the command and all
        parsed arguments on line 1, binds `self._log_file` so helpers stream lines directly to disk,
        always resets and closes the file on exit, and prints a confirmation message to the terminal.
        When logging is disabled, yields `None` without creating a file.

        Arguments:
            command : REQUIRED : Name of the sync command being executed.
                Possible values: "sync", "sync_rules", "sync_data_elements", "sync_extensions", "sync_from_library".
            parsed_args : REQUIRED : `argparse.Namespace` of parsed CLI arguments for the command.
                Uses `parsed_args.log` (`True` or `False`) to enable logging and writes all
                argument key/value pairs on the first line of the log file.
        Yields:
            Path | None : Path to the created `log_<timestamp>.txt` file when `parsed_args.log` is `True`,
                otherwise `None`.
        """
        if not getattr(parsed_args, "log", False):
            yield None
            return
        log_path = _build_sync_log_path()
        with open(log_path, "w", encoding="utf-8") as log_file:
            self._log_file = log_file
            try:
                self._write_log_line(_format_log_header(command, parsed_args))
                yield log_path
            finally:
                self._log_file = None
        console.print(f"Log saved to {log_path.name}", style="green")

    def _write_log_line(self, message: str) -> None:
        """
        Thread-safely append a single sanitized line to the active sync log file and flush immediately.
        Acts as a no-op if no log session is active (`self._log_file` is `None`).

        Arguments:
            message : REQUIRED : Message text to write to the log file. Any embedded line breaks
                (`\\r`, `\\n`) are replaced with spaces so each call writes exactly one line.
        """
        with self._log_lock:
            if self._log_file is not None:
                self._log_file.write(f"{_sanitize_log_line(message)}\n")
                self._log_file.flush()

    def _emit_sync_message(
        self,
        message: str,
        *,
        style: str | None = None,
        verbose_only: bool = False,
        verbose: bool = False,
        markup: bool = True,
        highlight: bool = True,
    ) -> None:
        """
        Log a sync message to the active log file (if logging is enabled) and print it to the
        terminal when it should be visible. Verbose-only messages are still written to the log file
        even when `verbose` is `False`.

        Arguments:
            message : REQUIRED : Text to log and optionally print to the terminal.
            style : OPTIONAL : Rich style/color applied when printing to the terminal.
                Possible values: `None` (default terminal style) or any Rich style string
                (e.g. "green", "yellow", "red", "blue"). Default: `None`.
            verbose_only : OPTIONAL : If `True`, suppress terminal printing unless `verbose` is also `True`,
                while still writing the message to the log file.
                Possible values: `True`, `False`. Default: `False`.
            verbose : OPTIONAL : Reflects whether `--verbose` (`-v`) is active for the current command;
                controls terminal output for `verbose_only=True` messages.
                Possible values: `True`, `False`. Default: `False`.
            markup : OPTIONAL : Whether Rich should interpret bracket markup tags when printing.
                Set to `False` for messages that may contain literal brackets.
                Possible values: `True`, `False`. Default: `True`.
            highlight : OPTIONAL : Whether Rich should apply automatic syntax highlighting when printing.
                Possible values: `True`, `False`. Default: `True`.
        """
        self._write_log_line(message)
        if not verbose_only or verbose:
            print_kwargs: dict[str, Any] = {}
            if style is not None:
                print_kwargs["style"] = style
            if not markup:
                print_kwargs["markup"] = False
            if not highlight:
                print_kwargs["highlight"] = False
            console.print(message, **print_kwargs)

    def _emit_component_sync_results(self, result: dict, *, verbose: bool) -> None:
        """
        Emit per-target synchronization messages prefixed with `[<target_property>]` for
        single-component syncs (`sync` and rule/data-element entries in `sync_from_library`).
        Messages containing "does not exist" are always shown in yellow; all other messages are
        shown in green only when `verbose` is `True`, and all messages are written to the log file
        when logging is enabled.

        Arguments:
            result : REQUIRED : Mapping of target property name (`str`) to status message (`str`),
                as returned by `Synchronizer.syncComponent`.
            verbose : REQUIRED : Keyword-only flag indicating whether `--verbose` (`-v`) is enabled.
                Controls terminal visibility of non-missing status messages.
                Possible values: `True`, `False`.
        """
        for prop, message in result.items():
            if "does not exist" in message:
                self._emit_sync_message(f"[{prop}] {message}", style="yellow")
            else:
                self._emit_sync_message(f"[{prop}] {message}", style="green", verbose_only=True, verbose=verbose)

    def _emit_bulk_sync_results(self, result: dict, *, verbose: bool) -> None:
        """
        Emit per-target synchronization messages directly (without extra component/property prefixes)
        for bulk sync commands (`sync_rules`, `sync_data_elements`, `sync_extensions`).
        Messages containing "does not exist" are always shown in yellow; all other messages are
        shown in green only when `verbose` is `True`, and all messages are written to the log file
        when logging is enabled.

        Arguments:
            result : REQUIRED : Nested mapping of component name (`str`) to per-target status mapping
                (`dict[str, str] | None`), as returned by `Synchronizer.syncRules`,
                `Synchronizer.syncDataElements`, or `Synchronizer.syncExtensions`.
            verbose : REQUIRED : Keyword-only flag indicating whether `--verbose` (`-v`) is enabled.
                Controls terminal visibility of non-missing status messages.
                Possible values: `True`, `False`.
        """
        for target_results in result.values():
            for message in (target_results or {}).values():
                if "does not exist" in message:
                    self._emit_sync_message(f"{message}", style="yellow")
                else:
                    self._emit_sync_message(f"{message}", style="green", verbose_only=True, verbose=verbose)

    def _print_warning(self, message: str) -> None:
        self._emit_sync_message(message, style="yellow", markup=False, highlight=False)

    def _print_dry_run_results(self, result: dict) -> None:
        table = Table(title="Dry Run Results")
        table.add_column("Component Name", style="cyan")
        table.add_column("base-enabled", style="magenta")
        table.add_column("base-published", style="blue")
        for prop in self.synchronizer.targets.keys():
            table.add_column(escape(str(prop)), style="green")
        has_rows = False
        for key, items in result.items():
            if not items:
                continue
            has_rows = True
            component_name = escape(str(key))
            base_enabled_val = items.get("base-enabled", False)
            base_published_val = items.get("base-published", False)
            base_enabled = "[green]True[/green]" if base_enabled_val else "[red]False[/red]"
            base_published = "[green]True[/green]" if base_published_val else "[red]False[/red]"
            row = [component_name, base_enabled, base_published]
            log_parts = [
                str(key),
                f"base-enabled={base_enabled_val}",
                f"base-published={base_published_val}",
            ]
            for prop in self.synchronizer.targets.keys():
                raw_value = str(items.get(prop, ""))
                escaped_value = escape(raw_value)
                table_value = (
                    f"[green]{escaped_value}[/green]"
                    if raw_value == "Similar"
                    else f"[yellow]{escaped_value}[/yellow]"
                )
                row.append(table_value)
                log_parts.append(f"{prop}={raw_value}")
            table.add_row(*row)
            self._write_log_line(" | ".join(log_parts))
        if not has_rows:
            self._write_log_line("Dry Run Results: no components")
        console.print(table)

    def do_check_component(self,ars:Any):
        """Check if a specific component is in sync between source and destination properties."""
        parser = argparse.ArgumentParser(prog='check_component', add_help=True)
        parser.add_argument("-n", "--name", help="Name of the component to check", type=str)
        parser.add_argument("-id", "--id", help="ID of the component to check (overrides name if both provided)", type=str)
        parser.add_argument("-p", "--published", help="Check the latest published version of the component instead of the current version. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(ars))
            if args.id is not None:
                result = self.synchronizer.checkComponentSync(componentId=args.id, publishedVersion=args.published)
            else:
                result = self.synchronizer.checkComponentSync(componentName=args.name, publishedVersion=args.published)
            console.print_json(json.dumps(result, indent=4))
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    def do_sync(self,args:Any):
        """Sync a specific component between source and destination properties."""
        parser = argparse.ArgumentParser(prog='sync', add_help=True)
        parser.add_argument("-n", "--name", help="Name of the component to sync", type=str)
        parser.add_argument("-id", "--id", help="ID of the component to sync (overrides name if both provided)", type=str)
        parser.add_argument("-p", "--published", help="Sync the latest published version of the component instead of the current version. Default False.", action="store_true", default=False)
        parser.add_argument("-c", "--create", help="Create the component if it does not exist. Default False.", action="store_true", default=False)
        parser.add_argument("-v", "--verbose", help="Print detailed information about the sync process. Default False.", action="store_true", default=False)
        parser.add_argument("-l", "--log", help="Log output messages to a timestamped log file (log_<timestamp>.txt). Default False.", action="store_true", default=False)
        try:
            parsed_args = parser.parse_args(shlex.split(args))
        except SystemExit:
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        try:
            with self._sync_log_session("sync", parsed_args):
                try:
                    if parsed_args.id is not None:
                        result = self.synchronizer.syncComponent(componentId=parsed_args.id, publishedVersion=parsed_args.published, forceCreation=parsed_args.create, verbose=parsed_args.verbose)
                    else:
                        result = self.synchronizer.syncComponent(componentName=parsed_args.name, publishedVersion=parsed_args.published, forceCreation=parsed_args.create, verbose=parsed_args.verbose)
                    self._emit_component_sync_results(result, verbose=parsed_args.verbose)
                except Exception as e:
                    self._emit_sync_message(f"(!) Error: {str(e)}", style="red")
                    return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
    def do_sync_rules(self,args:Any):
        """Sync all rules between source and destination properties."""
        parser = argparse.ArgumentParser(prog='sync_rules', add_help=True)
        parser.add_argument("-r", "--regex", help="Regex pattern to filter rules by name (partial match, non-case sensitive). Default None.", type=str, default=None)
        parser.add_argument("-c", "--create", help="Create rules that do not exist in the destination property. Default False.", action="store_true", default=False)
        parser.add_argument("-p", "--published", help="Sync the latest published version of the rules. Default False.", action="store_true", default=False)
        state_filter = parser.add_mutually_exclusive_group()
        state_filter.add_argument("-i", "--ignore_disabled", help="Skip disabled source rules. Default False. A bare flag means True.", type=str2bool, nargs="?", const=True, default=False)
        state_filter.add_argument("-I", "--ignore_enabled", help="Only sync disabled source rules. Default False. A bare flag means True.", type=str2bool, nargs="?", const=True, default=False)
        parser.add_argument("-v", "--verbose", help="Print detailed information about the sync process, including successes. Default False.", action="store_true", default=False)
        parser.add_argument("-dr", "--dry_run", help="Simulate the synchronization without making any actual changes. Default False.", action="store_true", default=False)
        parser.add_argument("-l", "--log", help="Log output messages to a timestamped log file (log_<timestamp>.txt). Default False.", action="store_true", default=False)
        try:
            parsed_args = parser.parse_args(shlex.split(args))
        except SystemExit:
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        try:
            with self._sync_log_session("sync_rules", parsed_args):
                try:
                    result = self.synchronizer.syncRules(regex=parsed_args.regex, forceCreation=parsed_args.create, publishedVersion=parsed_args.published, ignoreDisabled=parsed_args.ignore_disabled, ignoreEnabled=parsed_args.ignore_enabled, dryRun=parsed_args.dry_run, warningHandler=self._print_warning)
                    if parsed_args.dry_run:
                        self._print_dry_run_results(result)
                        return
                    self._emit_bulk_sync_results(result, verbose=parsed_args.verbose)
                except Exception as e:
                    self._emit_sync_message(f"(!) Error: {str(e)}", style="red")
                    return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return

    def do_sync_data_elements(self,args:Any):
        """Sync all data elements between source and destination properties."""
        parser = argparse.ArgumentParser(prog='sync_data_elements', add_help=True)
        parser.add_argument("-r", "--regex", help="Regex pattern to filter data elements by name (partial match, non-case sensitive). Default None.", type=str, default=None)
        parser.add_argument("-c", "--create", help="Create data elements that do not exist in the destination property. Default False.", action="store_true", default=False)
        parser.add_argument("-p", "--published", help="Sync the latest published version of the data elements. Default False.", action="store_true", default=False)
        state_filter = parser.add_mutually_exclusive_group()
        state_filter.add_argument("-i", "--ignore_disabled", help="Skip disabled source data elements. Default False. A bare flag means True.", type=str2bool, nargs="?", const=True, default=False)
        state_filter.add_argument("-I", "--ignore_enabled", help="Only sync disabled source data elements. Default False. A bare flag means True.", type=str2bool, nargs="?", const=True, default=False)
        parser.add_argument("-v", "--verbose", help="Print detailed information about the sync process, including successes. Default False.", action="store_true", default=False)
        parser.add_argument("-dr", "--dry_run", help="Simulate the synchronization without making any actual changes. Default False.", action="store_true", default=False)
        parser.add_argument("-l", "--log", help="Log output messages to a timestamped log file (log_<timestamp>.txt). Default False.", action="store_true", default=False)
        try:
            parsed_args = parser.parse_args(shlex.split(args))
        except SystemExit:
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        try:
            with self._sync_log_session("sync_data_elements", parsed_args):
                try:
                    result = self.synchronizer.syncDataElements(regex=parsed_args.regex, forceCreation=parsed_args.create, publishedVersion=parsed_args.published, ignoreDisabled=parsed_args.ignore_disabled, ignoreEnabled=parsed_args.ignore_enabled, dryRun=parsed_args.dry_run, warningHandler=self._print_warning)
                    if parsed_args.dry_run:
                        self._print_dry_run_results(result)
                        return
                    self._emit_bulk_sync_results(result, verbose=parsed_args.verbose)
                except Exception as e:
                    self._emit_sync_message(f"(!) Error: {str(e)}", style="red")
                    return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return

    def do_sync_extensions(self,args:Any):
        """Sync all extensions between source and destination properties."""
        parser = argparse.ArgumentParser(prog='sync_extensions', add_help=True)
        parser.add_argument("-r", "--regex", help="Regex pattern to filter extensions by name (partial match, non-case sensitive). Default None.", type=str, default=None)
        parser.add_argument("-c", "--create", help="Create extensions that do not exist in the destination property. Default False.", action="store_true", default=False)
        parser.add_argument("-v", "--verbose", help="Print detailed information about the sync process. Default False.", action="store_true", default=False)
        parser.add_argument("-dr", "--dry_run", help="Simulate the synchronization without making any actual changes. Default False.", action="store_true", default=False)
        parser.add_argument("-l", "--log", help="Log output messages to a timestamped log file (log_<timestamp>.txt). Default False.", action="store_true", default=False)
        try:
            parsed_args = parser.parse_args(shlex.split(args))
        except SystemExit:
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        try:
            with self._sync_log_session("sync_extensions", parsed_args):
                try:
                    result = self.synchronizer.syncExtensions(regex=parsed_args.regex, forceCreation=parsed_args.create, verbose=parsed_args.verbose, dryRun=parsed_args.dry_run)
                    if parsed_args.dry_run:
                        self._print_dry_run_results(result)
                        return
                    self._emit_bulk_sync_results(result, verbose=parsed_args.verbose)
                except Exception as e:
                    self._emit_sync_message(f"(!) Error: {str(e)}", style="red")
                    return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return

    def do_rename_component(self,args:Any):
        """Rename a component in the destination property."""
        parser = argparse.ArgumentParser(prog='rename_component', add_help=True)
        parser.add_argument("current_name", help="Current name of the component to rename", type=str)
        parser.add_argument("new_name", help="New name for the component", type=str)
        try:
            args = parser.parse_args(shlex.split(args))
            self.synchronizer.renameComponent(old_name=args.current_name, new_name=args.new_name)
            console.print(f"Component '{args.current_name}' renamed to '{args.new_name}' successfully.", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
        
    def do_get_targets(self, args:Any):
        """Get the target properties for this synchronizer."""
        try:
            targets = self.synchronizer.targets.keys()
            console.print_json(json.dumps(list(targets), indent=4))
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
    
    def do_upgrade_extension(self,args:Any):
        """Upgrade an extension in the destination property to the latest version available in the source property."""
        parser = argparse.ArgumentParser(prog='upgrade_extension', add_help=True)
        parser.add_argument("name", help="Name of the extension to upgrade", type=str)
        parser.add_argument("-p", "--platform", help="Platform to be used for extension upgrade. default 'web'. Possible values: web, app", type=str, default="web")
        parser.add_argument("-v", "--verbose", help="Print detailed information about the upgrade process, including successes. Default False.", action="store_true", default=False)
        try:
            args = parser.parse_args(shlex.split(args))
            response = self.synchronizer.upgradeTargetExtension(extensionName=args.name, platform=args.platform, verbose=args.verbose)
            for prop, message in response.items():
                failed = message.startswith("Could not upgrade")
                if failed:
                    console.print(f"[{prop}] {message}", style="red")
                elif args.verbose:
                    console.print(f"[{prop}] {message}", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    def do_get_base_rules(self,args:Any):
        """Get the base rules that are available for synchronization."""
        parser = argparse.ArgumentParser(prog='get_base_rules', add_help=True)
        parser.add_argument("-n", "--name", help="Filter base rules by name (partial match, non-case sensitive)", type=str, default=None)
        try:
            args = parser.parse_args(shlex.split(args))
            base_rules = self.synchronizer.base['rules']
            if args.name:
                base_rules = [rule for rule in base_rules if args.name.lower() in rule['attributes']['name'].lower()]
            table = Table(title=f"Rules for {self.synchronizer.base['name']}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            for rule in base_rules:
                rule_id = rule['id']
                rule_name = rule['attributes']['name']
                table.add_row(rule_id, rule_name)
            console.print(table)
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    def do_get_base_data_elements(self,args:Any):
        """Get the base data elements that are being synchronized."""
        parser = argparse.ArgumentParser(prog='get_base_data_elements', add_help=True)
        parser.add_argument("-n", "--name", help="Filter base data elements by name (partial match, non-case sensitive)", type=str, default=None)
        try:
            args = parser.parse_args(shlex.split(args))
            base_des = self.synchronizer.base['dataElements']
            if args.name:
                base_des = [de for de in base_des if args.name.lower() in de['attributes']['name'].lower()]
            table = Table(title=f"Data Elements for {self.synchronizer.base['name']}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            for de in base_des:
                de_id = de['id']
                de_name = de['attributes']['name']
                table.add_row(de_id, de_name)
            console.print(table)
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
        
    def do_get_base_extensions(self,args:Any):
        """Get the base extensions that are being synchronized."""
        parser = argparse.ArgumentParser(prog='get_base_extensions', add_help=True)
        parser.add_argument("-n", "--name", help="Filter base extensions by name (partial match, non-case sensitive)", type=str, default=None)
        try:
            args = parser.parse_args(shlex.split(args))
            base_exts = self.synchronizer.base['extensions']
            if args.name:
                base_exts = [ext for ext in base_exts if args.name.lower() in ext['attributes']['name'].lower()]
            table = Table(title=f"Extensions for {self.synchronizer.base['name']}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            for ext in base_exts:
                ext_id = ext['id']
                ext_name = ext['attributes']['name']
                table.add_row(ext_id, ext_name)
            console.print(table)
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    def do_get_base_libraries(self,args:Any):
        """Get the base libraries that are being synchronized."""
        parser = argparse.ArgumentParser(prog='get_base_libraries', add_help=True)
        parser.add_argument('-s', '--state', help="Filter by library state. Possible values: 'published'(default),'development' , 'submitted', 'approved', 'rejected', ", type=str, default="published")
        parser.add_argument("-n", "--name", help="Filter base libraries by name (partial match, non-case sensitive)", type=str, default=None)
        parser.add_argument("-d", "--days", help="Filter libraries that have been updated in the last X days", type=int, default=None)
        try:
            args = parser.parse_args(shlex.split(args))
            base_libs = self.synchronizer.base["api"].getLibraries(state=args.state)
            if args.name:
                base_libs = [lib for lib in base_libs if args.name.lower() in lib['attributes']['name'].lower()]
            if args.days is not None:
                cutoff_date = datetime.now() - timedelta(days=args.days)
                base_libs = [lib for lib in base_libs if 'updated_at' in lib['attributes'] and datetime.strptime(lib['attributes']['updated_at'], "%Y-%m-%dT%H:%M:%S.%fZ") >= cutoff_date]
            table = Table(title=f"Libraries for {self.synchronizer.base['name']}")
            table.add_column("ID", style="cyan")
            table.add_column("Name", style="magenta")
            table.add_column("State", style="green")
            table.add_column("Published", style="yellow")
            for lib in base_libs:
                lib_id = lib['id']
                lib_name = lib['attributes']['name']
                lib_state = lib['attributes']['state']
                lib_published = lib['attributes'].get('published_at', 'N/A')
                table.add_row(lib_id, lib_name, lib_state, lib_published)
            console.print(table)
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    def do_get_base_library(self,args:Any):
        """ Return the components that are in the base library specified (rules, data elements, extensions)"""
        parser = argparse.ArgumentParser(prog='get_base_library', add_help=True)
        parser.add_argument("-n", "--name", help="Name of the library to get details for", type=str)
        parser.add_argument("-id", "--id", help="ID of the library to get details for (overrides name if both provided)", type=str)
        try:
            args = parser.parse_args(shlex.split(args))
            if args.id is not None:
                lib = self.synchronizer.base["api"].getLibrary(args.id, return_class=True)
            else:
                libs = self.synchronizer.base["api"].getLibraries()
                matching_libs = [lib for lib in libs if lib['attributes']['name'] == args.name]
                if not matching_libs:
                    console.print(f"Library '{args.name}' not found in this property.", style="red")
                    return
                lib = self.synchronizer.base["api"].getLibrary(matching_libs[0]['id'], return_class=True)
            rules = lib.getRules()
            data_elements = lib.getDataElements()
            extensions = lib.getExtensions()
            data = {
                "rules": [],
                "dataElements": [],
                "extensions": []
            }
            if len(rules) > 0:
                data['rules'] = [r['attributes']['name'] for r in rules]
            if len(data_elements) > 0:
                data['dataElements'] = [de['attributes']['name'] for de in data_elements]
            if len(extensions) > 0:
                data['extensions'] = [ext['attributes']['name'] for ext in extensions]
            console.print_json(json.dumps(data, indent=4))
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    def do_sync_from_library(self,args:Any):
        """Sync all components from a base library in the source property to the destination properties. 
        Rules and data elements will be the library version by default. Can be changed with --ll parameter."""
        parser = argparse.ArgumentParser(prog='sync_from_library', add_help=True)
        parser.add_argument("-n", "--name", help="Name of the library to sync from", type=str)
        parser.add_argument("-id", "--id", help="ID of the library to sync from (overrides name if both provided)", type=str)
        parser.add_argument("-c", "--create", help="Boolean. Create the component if it does not exist. Default False. Possible values: True, False", type=str2bool, default=False)
        parser.add_argument("-ll", "--library_linked", help="Boolean. Whether to use library linked components or not. If set to True, the sync will be done using the library linked components. If set to False, the sync will be done using the component IDs in the library. Default True. Possible values: True, False", type=str2bool, default=True)
        parser.add_argument("-p", "--published", help="Boolean. Sync the latest published version of the component instead of the current version. Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False,)
        parser.add_argument("-dr", "--dry_run", help="Boolean. If set to True, will only check the sync status of the components without actually syncing them. Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False,)
        parser.add_argument("-v", "--verbose", help="Boolean. Print detailed information about the sync process. Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False)
        parser.add_argument("-l", "--log", help="Boolean. Log output messages to a timestamped log file (log_<timestamp>.txt). Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False)
        try:
            parsed_args = parser.parse_args(shlex.split(args))
        except SystemExit:
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        try:
            with self._sync_log_session("sync_from_library", parsed_args):
                try:
                    publishedVersion = parsed_args.published # default False
                    libraryLinked = parsed_args.library_linked # default True
                    if parsed_args.published:
                        publishedVersion = True
                        libraryLinked = False
                    if parsed_args.id is not None:
                        lib = self.synchronizer.base["api"].getLibrary(parsed_args.id, return_class=True)
                    else:
                        libs = self.synchronizer.base["api"].getLibraries()
                        matching_libs = [lib for lib in libs if lib['attributes']['name'] == parsed_args.name]
                        if not matching_libs:
                            self._emit_sync_message(f"Library '{parsed_args.name}' not found in this property.", style="red")
                            return
                        lib = self.synchronizer.base["api"].getLibrary(matching_libs[0]['id'], return_class=True)
                    if parsed_args.dry_run:
                        results = self.synchronizer.__checkLibrarySync__(library=lib.id, state=lib.state, excludeSimilar=False,libraryLinked=libraryLinked,publishedVersion=publishedVersion)
                        self._print_dry_run_results(results)
                        return
                    rules = lib.getRules()
                    dataelements = lib.getDataElements()
                    extensions = lib.getExtensions()
                    if len(extensions)>0:
                        self._emit_sync_message(f"Upgrading {len(extensions)} extension{'s' if len(extensions) > 1 else ''} from library '{lib.name}'...", style="blue")
                        for ext in extensions:
                            try:
                                response = self.synchronizer.upgradeTargetExtension(extensionName=ext['attributes']['name'], platform=ext['attributes']['platform'], verbose=parsed_args.verbose)
                                for prop, message in response.items():
                                    if message.startswith("Could not upgrade"):
                                        self._emit_sync_message(f"[{prop}] {message}", style="red")
                                    else:
                                        self._emit_sync_message(f"[{prop}] {message}", style="green", verbose_only=True, verbose=parsed_args.verbose)
                            except Exception as e:
                                self._emit_sync_message(f"(!) Error upgrading extension '{ext['attributes']['name']}': {str(e)}", style="red")
                    if len(rules)>0:
                        self._emit_sync_message(f"Syncing {len(rules)} rule{'s' if len(rules) > 1 else ''} from library '{lib.name}'...", style="blue")
                        for rule in rules:
                            try:
                                if parsed_args.library_linked:
                                    ruleId = rule['links']['self'].split('/').pop()
                                else:
                                    ruleId = rule['id']
                                response = self.synchronizer.syncComponent(componentId=ruleId, publishedVersion=publishedVersion, forceCreation=parsed_args.create,libraryLinked=libraryLinked,verbose=parsed_args.verbose)
                                self._emit_component_sync_results(response, verbose=parsed_args.verbose)
                            except Exception as e:
                                self._emit_sync_message(f"(!) Error syncing rule '{rule['attributes']['name']}': {str(e)}", style="red")
                    if len(dataelements)>0:
                        self._emit_sync_message(f"Syncing {len(dataelements)} data element{'s' if len(dataelements) > 1 else ''} from library '{lib.name}'...", style="blue")
                        for de in dataelements:
                            try:
                                if parsed_args.library_linked:
                                    deId = de['links']['self'].split('/').pop()
                                else:
                                    deId = de['id']
                                response = self.synchronizer.syncComponent(componentId=deId, publishedVersion=publishedVersion, forceCreation=parsed_args.create,libraryLinked=libraryLinked,verbose=parsed_args.verbose)
                                self._emit_component_sync_results(response, verbose=parsed_args.verbose)
                            except Exception as e:
                                self._emit_sync_message(f"(!) Error syncing data element '{de['attributes']['name']}': {str(e)}", style="red")
                except Exception as e:
                    self._emit_sync_message(f"(!) Error: {str(e)}", style="red")
                    return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
    
    def do_create_libraries(self,args:Any):
        """Create libraries in the destination property based on the libraries in the source property that are selected for synchronization."""
        parser = argparse.ArgumentParser(prog='create_libraries', add_help=True)
        parser.add_argument("name",help="Name for the new library to be created in the destination properties", type=str)
        parser.add_argument("-env",'--environment',help='Set to True to try to assign an available environment. Set a string with name of an environment to set a specific environment. Default False',type=str,default=False)
        try:
            args = parser.parse_args(shlex.split(args))
            if args.environment == "True":
                args.environment = True
            if args.environment == "False":
                args.environment = False
            res = self.synchronizer.createTargetsLibrary(name=args.name,assignEnv=args.environment)
            console.print_json(json.dumps(res, indent=4))
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    def do_clear(self, arg) -> None:
        """Clear the terminal screen."""
        clear_terminal()

    def do_exit(self, arg):
        """Return to the main menu."""
        console.print(Panel("Returning to main menu...", style="blue"))
        return True  # Returning True breaks the cmdloop

    def do_EOF(self, args:Any) -> None:
        """Handle Ctrl+D"""
        console.print(Panel("Exiting...", style="blue"))
        return True
        

# --- 2. The Main Interactive Shell ---
class MainShell(cmd.Cmd):
    """Interactive shell for managing Adobe Launch properties."""

    def __init__(self, **kwargs:ParamSpecKwargs) -> None:
        super().__init__()
        proxy = _validate_proxy(kwargs.get("proxy"))
        self.admin = None
        self.cid = None
        self.properties = None
        self.header_template = {"Accept": "application/vnd.api+json;revision=1",
          "Content-Type": "application/vnd.api+json",
          "Authorization": "Bearer ",
          "x-gw-ims-org-id": '',#config_object['org_id']
          "x-api-key": ''#config_object['client_id']
          }
        self.config_template = {
            "org_id": "",
            "client_id": "",
            "secret": "",
            "oauthTokenEndpointV2" : "https://ims-na1.adobelogin.com/ims/token/v2",
            "date_limit" : 0,
            "scope_admin" : "https://ims-na1.adobelogin.com/s/ent_reactor_admin_sdk",
            "scope_dev" : "https://ims-na1.adobelogin.com/s/ent_reactor_sdk",
            "official_scope" :  "",
            "scopes":""
        }
        if kwargs.get("config_file") is not None:
            config_path = Path(kwargs.get("config_file"))
            if not config_path.is_absolute():
                config_path = Path.cwd() / config_path
            with open(config_path, "rb") as f:
                dict_config = json.load(f)
            if type(dict_config) == dict:
                config_key = kwargs.get("org_name") or "default"
                self.config = {config_key: deepcopy(self.config_template)}
                self.config[config_key]['secret'] = dict_config.get("secret", kwargs.get("secret"))
                self.config[config_key]['org_id'] = dict_config.get("org_id", kwargs.get("org_id"))
                self.config[config_key]['client_id'] = dict_config.get("client_id", dict_config.get("api_key", kwargs.get("client_id", kwargs.get("api_key"))))
                self.config[config_key]['scopes'] = dict_config.get("scopes", kwargs.get("scopes"))
                self.config[config_key]['proxy'] = proxy if proxy is not None else _validate_proxy(dict_config.get("proxy"))
                config_objects.update(self.config)
            elif type(dict_config) == list:
                self.config = {}
                for config in dict_config:
                    if 'org_name' not in config:
                        console.print("(!) Error: 'org_name' key is missing in the config file.", style="red")
                        return
                    config_key = config.get("org_name")
                    self.config[config_key] = deepcopy(self.config_template)
                    self.config[config_key]['secret'] = config.get("secret", kwargs.get("secret"))
                    self.config[config_key]['org_id'] = config.get("org_id", kwargs.get("org_id"))
                    self.config[config_key]['client_id'] = config.get("client_id", config.get("api_key", kwargs.get("client_id", kwargs.get("api_key"))))
                    self.config[config_key]['scopes'] = config.get("scopes", kwargs.get("scopes"))
                    self.config[config_key]['proxy'] = proxy if proxy is not None else _validate_proxy(config.get("proxy"))
                config_objects.update(self.config)
                config_key = dict_config[0].get("org_name", "default")
        else:
            config_key = kwargs.get("org_name") or "default"
            self.config = {config_key: deepcopy(self.config_template)}
            self.config[config_key]['secret'] = kwargs.get("secret")
            self.config[config_key]['org_id'] = kwargs.get("org_id")
            self.config[config_key]['client_id'] = kwargs.get("client_id",kwargs.get("api_key"))
            self.config[config_key]['scopes'] = kwargs.get("scopes")
            self.config[config_key]['proxy'] = proxy
            config_objects.update(self.config)
        if self.config[config_key]['secret'] is not None and self.config[config_key]['org_id'] is not None and self.config[config_key]['client_id'] is not None and self.config[config_key]['scopes'] is not None:
            myheaders = {}
            for org_name, config in config_objects.items():
                myheaders[org_name] = deepcopy(self.header_template)
                myheaders[org_name]["x-gw-ims-org-id"] = config['org_id']
                myheaders[org_name]["x-api-key"] = config['client_id']
            headers.update(myheaders)
            config_key = kwargs.get("org_name") or config_key
            console.print("Configuring connection...", style="blue")
            self._configure_connection(config_key)
            if kwargs.get("property") is not None:
                console.print(f"Auto-loading property '{kwargs.get('property')}'...", style="blue")
                try:
                    property_name = kwargs.get("property")
                    cid = self.admin.getCompanyId()
                    properties = self.admin.getProperties(cid)
                    if property_name in [prop['attributes']['name'] for prop in properties]:
                        prop_def = [prop for prop in properties if prop['attributes']['name'] == property_name][0]
                        myproperty = launchpy.Property(prop_def, org_name=self.org_name)
                        property_shell = PropertyCLI(myproperty)
                        property_shell.cmdloop()
                    else:
                        console.print(f"property '{property_name}' cannot be found.", style="red")
                        return
                except Exception as e:
                    console.print(f"(!) Error loading property: {str(e)}", style="red")
            console.print(Panel(f"Connected to [bold green]launchpy[/bold green]", style="blue"))

    def _configure_connection(self,org_name:str) -> None:
        if org_name is not None and org_name in self.config.keys():
            config_key = org_name
        else:
            config_key = list(self.config.keys())[0]
        self.org_name = config_key
        launchpy.configure(
            secret=config_objects[config_key]['secret'],
            org_id=config_objects[config_key]['org_id'],
            client_id=config_objects[config_key]['client_id'],
            scopes=config_objects[config_key]['scopes'],
            org_name=config_key,
            proxy=config_objects[config_key].get("proxy")
        )
        self.config = config_objects
        self.admin = launchpy.Admin(org_name=config_key)
        self.cid = self.admin.getCompanyId()
        if config_key == 'default' or config_key is None:
            self.prompt = f"launchpy> "
        else:
            self.prompt = f"launchpy:{config_key}> "

    def do_change_org(self, arg:Any) -> None:
        """Change the organization context for the current session."""
        parser = argparse.ArgumentParser(prog='change_org', add_help=True)
        parser.add_argument("org_name", help="Name of the organization to switch to", type=str)
        try:
            args = parser.parse_args(shlex.split(arg))
            org_name = args.org_name
            if org_name not in config_objects.keys():
                console.print(f"(!) Error: Organization '{org_name}' not found in the configuration.", style="red")
                return
            self._configure_connection(org_name)
            console.print(f"Switched to organization '{org_name}'.", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    def do_create_config_file(self, arg:Any) -> None:
        """Create a configuration file for storing your Launch API connection details."""
        parser = argparse.ArgumentParser(prog='create_config_file', add_help=True)
        parser.add_argument("-fn", "--file_name", help="file name for your config file", default="launchpy_config.json",type=str)
        parser.add_argument("-m","--multi_org", help="Enable multi-org configuration", action="store_true", default=False)
        parser.add_argument("-p","--proxy", help="Enable proxy for the connection", action="store_true", default=False) 
        try:
            args = parser.parse_args(shlex.split(arg))
            filename = args.file_name
            launchpy.createConfigFile(filename=filename,proxy=args.proxy,multi_org=args.multi_org)
            filename_json = filename + ".json" if not filename.endswith(".json") else filename
            console.print(f"Configuration file created at {Path.cwd() / Path(filename_json)}", style="green")
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    # # --- Commands ---
    def do_config(self, arg:Any) -> None:
        """Pass the different configuration parameters to connect to Launch API. Either individually or through a config file with the --config_file option."""
        parser = argparse.ArgumentParser(prog='config', add_help=True)
        parser.add_argument("-s", "--secret", help="Secret")
        parser.add_argument("-o", "--org_id", help="IMS org ID")
        parser.add_argument("-sc", "--scopes", help="Scopes")
        parser.add_argument("-cid", "--client_id", help="client ID")
        parser.add_argument("-cf", "--config_file", help="Path to config file", default=None)
        parser.add_argument("-p", "--property", help="Property Name to auto-load on startup", default=None)
        parser.add_argument("-on", "--org_name", help="Organization Name to use from config file", default=None)
        parser.add_argument("--proxy", help="Proxy URL for both HTTP and HTTPS")
        try:
            args = parser.parse_args(shlex.split(arg))
            proxy = _validate_proxy(args.proxy)
            if args.config_file is not None:
                config_path = Path(args.config_file)
                if not config_path.is_absolute():
                    config_path = Path.cwd() / config_path
                with open(config_path, "rb") as f:
                    dict_config = json.load(f)
                if type(dict_config) == dict:
                    config_key = args.org_name if args.org_name else "default"
                    self.config = {config_key: deepcopy(self.config_template)}
                    self.config[config_key]['secret'] = dict_config.get("secret", args.secret)
                    self.config[config_key]['org_id'] = dict_config.get("org_id", args.org_id)
                    self.config[config_key]['client_id'] = dict_config.get("client_id", dict_config.get("api_key", args.client_id))
                    self.config[config_key]['scopes'] = dict_config.get("scopes", args.scopes)
                    self.config[config_key]['proxy'] = proxy if proxy is not None else _validate_proxy(dict_config.get("proxy"))
                    config_objects.update(self.config)
                elif type(dict_config) == list:
                    self.config = {}
                    for config in dict_config:
                        if 'org_name' not in config:
                            console.print("(!) Error: 'org_name' key is missing in the config file.", style="red")
                            return
                        config_key = config.get("org_name")
                        self.config[config_key] = deepcopy(self.config_template)
                        self.config[config_key]['secret'] = config.get("secret", args.secret)
                        self.config[config_key]['org_id'] = config.get("org_id", args.org_id)
                        self.config[config_key]['client_id'] = config.get("client_id", config.get("api_key", args.client_id))
                        self.config[config_key]['scopes'] = config.get("scopes", args.scopes)
                        self.config[config_key]['proxy'] = proxy if proxy is not None else _validate_proxy(config.get("proxy"))
                    config_objects.update(self.config)
                    config_key = dict_config[0].get("org_name")
            else:
                config_key = args.org_name if args.org_name else "default"
                if not isinstance(self.config, dict):
                    self.config = {}
                self.config[config_key] = deepcopy(self.config_template)
                if args.secret: self.config[config_key]['secret'] = str(args.secret)
                if args.org_id: self.config[config_key]['org_id'] = str(args.org_id)
                if args.scopes: self.config[config_key]['scopes'] = str(args.scopes)
                if args.client_id: self.config[config_key]['client_id'] = str(args.client_id)
                self.config[config_key]['proxy'] = proxy
                config_objects.update(self.config)
            missing = [
                key for key, value in {
                    "secret": self.config[config_key].get('secret'),
                    "org_id": self.config[config_key].get('org_id'),
                    "client_id": self.config[config_key].get('client_id'),
                    "scopes": self.config[config_key].get('scopes'),
                }.items() if value is None
            ]
            if missing:
                console.print(
                    f"(!) Missing required config values: {', '.join(missing)}",
                    style="red"
                )
                self.config = None
                self.admin = None
                self.cid = None
                return
            console.print("Configuring connection...", style="blue")
            myheaders = {}
            for org_name, config in config_objects.items():
                myheaders[org_name] = deepcopy(self.header_template)
                myheaders[org_name]["x-gw-ims-org-id"] = config['org_id']
                myheaders[org_name]["x-api-key"] = config['client_id']
            headers.update(myheaders)
            config_key = args.org_name if args.org_name else config_key
            self._configure_connection(org_name=config_key)
            console.print(Panel(f"Connected to [bold green]launchpy[/bold green]", style="blue"))
            if args.property is not None:
                console.print(f"Auto-loading property '{args.property}'...", style="blue")
                try:
                    property_name = args.property
                    cid = self.admin.getCompanyId()
                    properties = self.admin.getProperties(cid)
                    if property_name in [prop['attributes']['name'] for prop in properties]:
                        prop_def = [prop for prop in properties if prop['attributes']['name'] == property_name][0]
                        myproperty = launchpy.Property(prop_def,org_name=self.org_name)
                        property_shell = PropertyCLI(myproperty)
                        property_shell.cmdloop()
                    else:
                        console.print(f"property '{property_name}' cannot be found.", style="red")
                        return
                except Exception as e:
                    console.print(f"(!) Error loading property: {str(e)}", style="red")
            return
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
        
    @login_required
    def do_get_properties(self, arg:Any) -> None:
        """List all properties available in the connected AEP instance."""
        parser = argparse.ArgumentParser(prog='get_properties', add_help=True)
        parser.add_argument("-n", "--name", help="Filter properties by name (partial match, non-case sensitive)", type=str, default=None)
        parser.add_argument("-s", "--save", help="Boolean. Save properties to a CSV file. Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            properties = self.admin.getProperties(self.cid)
            if args.name:
                properties = [prop for prop in properties if args.name.lower() in prop['attributes']['name'].lower()]
            self.properties = properties
            if len(properties) == 0:
                console.print("No properties found in this instance.", style="yellow")
                return
            table = Table(title="Available Properties")
            table.add_column("ID", style="cyan", no_wrap=True)
            table.add_column("Name", style="magenta")
            for prop in properties:
                prop_id = prop['id']
                prop_name = prop['attributes']['name']
                table.add_row(prop_id, prop_name)
            console.print(table)
            if args.save:
                df = pd.DataFrame([{
                    "id": prop['id'],
                    "name": prop['attributes']['name']
                } for prop in properties])
                df.to_csv("properties.csv", index=False)
                console.print(f"Properties saved to properties.csv", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @login_required
    def do_create_property(self, arg:Any) -> None:
        """
        Create a new property in the organization. 
        """
        parser = argparse.ArgumentParser(prog='create_property', add_help=True)
        parser.add_argument("name", help="Name of the new property", type=str)
        parser.add_argument("-d", "--description", help="Description of the new property", type=str, default="")
        parser.add_argument("-p", "--platform", help="Platform of the new property. Default 'web', possible values: 'web', 'mobile'", type=str, default="web")
        try:
            args = parser.parse_args(shlex.split(arg))
            if str(args.name).strip() == "" or args.name is None:
                console.print("(!) Property name cannot be empty.", style="red")
                return
            new_property = self.admin.createProperty(companyId=self.cid, name=args.name, description=args.description,platform=args.platform)
            console.print(f"Property '{args.name}' created with ID: {new_property.id}", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @login_required
    def do_load_property(self, arg:Any) -> None:
        """Load a property CLI to manage its rules and components."""
        parser = argparse.ArgumentParser(prog='load_property', add_help=True)
        parser.add_argument("name", help="Name of the property to load", type=str)
        try:
            args = parser.parse_args(shlex.split(arg))
            if self.properties is None:
                properties = self.admin.getProperties(self.cid)
                self.properties = properties
            matching_props = [prop for prop in self.properties if prop['attributes']['name'] == args.name]
            if not matching_props:
                console.print(f"Property '{args.name}' not found in this instance.", style="red")
                return
            prop_def = matching_props[0]
            myproperty = launchpy.Property(prop_def, org_name=self.org_name)
            property_shell = PropertyCLI(myproperty)
            property_shell.cmdloop()
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    @login_required
    def do_search_component(self,arg:Any)->None:
        """
        Search for a specific component by name across all properties.
        Arguments:
            component_name : REQUIRED : The name of the component to search for (or part of name)
            filter_property : OPTIONAL : If you want to filter by a specific property name. (regex compatible)
            save : OPTIONAL : If you want to save the search results to a file.
        """
        parser = argparse.ArgumentParser(prog='search_component', add_help=True)
        parser.add_argument("component_name", help="Name of the component to search for", type=str)
        parser.add_argument("-fp", "--filter_property", help="Filter by specific property name", type=str, default=None)
        parser.add_argument("-s", "--save", help="Save the search results to a file", type=str, default=None)
        try:
            args = parser.parse_args(shlex.split(arg))
            component_name = args.component_name
            filter_property = args.filter_property
            results = self.admin.searchComponent(component_name, filter_property)
            if not results:
                console.print("No components found.", style="yellow")
            else:
                console.print_json(data=results)
                if args.save:
                    try:
                        namefile = launchpy.__safe_name__(component_name)
                        with open(f"{namefile}.json", "w") as f:
                            json.dump(results, f, indent=4)
                        console.print(f"Results saved to {namefile}.json", style="green")
                    except Exception as e:
                        console.print(f"(!) Error saving results: {str(e)}", style="red")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
        except SystemExit:
            return

    @login_required
    def do_extract_property(self, arg:Any) -> None:
        """
        Extract all rules, data elements, and extensions for a given property into a folder.
        On Windows, leading-slash relative folders (e.g. '/repo/folder') are prefixed with '.'.
        If any exported path exceeds Windows length limits, oversized segments are shortened,
        details are written to '__launchpy_shortened_paths__.txt' in the export folder, and a
        yellow summary warning is displayed.
        """
        parser = argparse.ArgumentParser(prog='extract_property', add_help=True)
        parser.add_argument("name", help="Name of the property to extract", type=str)
        parser.add_argument("-p","--published_version", help="Whether to extract only the latest published version for the components (default False)", type=str2bool, nargs="?", const=True, default=False)
        parser.add_argument("-f","--folder", help="Folder to extract the property into (default is current working directory)", type=str, default=None)
        parser.add_argument("-sp","--strict_published", help="Whether to strictly use only published versions (default False)", type=str2bool, nargs="?", const=True, default=True)
        try:
            args = parser.parse_args(shlex.split(arg))
            if self.properties is None:
                properties = self.admin.getProperties(self.cid)
                self.properties = properties
            matching_props = [prop for prop in self.properties if prop['attributes']['name'] == args.name]
            if not matching_props:
                console.print(f"Property '{args.name}' not found in this instance.", style="red")
                return
            prop_def = matching_props[0]
            myproperty = launchpy.Property(prop_def, org_name=self.org_name)
            target_folder = (
                launchpy._normalize_export_folder(args.folder)
                if args.folder is not None
                else None
            )
            console.print(f"Extracting property '{args.name}'...", style="blue")
            with _capture_shortened_path_warnings() as shortened_warnings:
                launchpy.extractProperty(myproperty, publishedVersion=args.published_version, folder=target_folder, strictPublished=args.strict_published)
            console.print(f"Extraction completed for property '{args.name}'. Check the folder '{target_folder if target_folder else launchpy.__safe_name__(args.name)}' for the output files.", style="green")
            for warning_msg in shortened_warnings:
                console.print(f"(!) Warning: {warning_msg}", style="yellow", markup=False)
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    @login_required
    def do_extract_properties(self,arg:Any)->None:
        """
        Extract all properties concurrently.
        Arguments:
            filter : OPTIONAL : If you want to filter by a specific property name. (regex compatible)
            publishedVersion : OPTIONAL : If you want to extract the published version of the properties.
        If any exported paths exceed Windows length limits, each affected property folder receives a
        '__launchpy_shortened_paths__.txt' report and a yellow summary warning is displayed per property.
        """
        parser = argparse.ArgumentParser(prog='extract_properties', add_help=True)
        parser.add_argument("-f", "--filter", help="Filter by property name (regex compatible)", type=str, default=None)
        parser.add_argument("-p", "--published_version", help="Whether to extract only the latest published version for the components (default False)", type=str2bool, nargs="?", const=True, default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            with _capture_shortened_path_warnings() as shortened_warnings:
                launchpy.extractProperties(filter=args.filter, publishedVersion=args.published_version)
            for warning_msg in shortened_warnings:
                console.print(f"(!) Warning: {warning_msg}", style="yellow", markup=False)
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @login_required
    def do_delete_property(self, arg:Any) -> None:
        """
        Delete a property by name.
        Arguments:
            name : REQUIRED : Name of the property to delete.
        """
        parser = argparse.ArgumentParser(prog='delete_property', add_help=True)
        parser.add_argument("name", help="Name of the property to delete", type=str)
        try:
            args = parser.parse_args(shlex.split(arg))
            if self.properties is None:
                properties = self.admin.getProperties(self.cid)
                self.properties = properties
            matching_props = [prop for prop in self.properties if prop['attributes']['name'] == args.name]
            if not matching_props:
                console.print(f"Property '{args.name}' not found in this instance.", style="red")
                return
            prop_id = matching_props[0]['id']
            self.admin.deleteProperty(prop_id)
            console.print(f"Property '{args.name}' deleted successfully.", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @login_required
    def do_get_extensions(self, arg:Any) -> None:
        """List all available extensions in the connected Adobe Launch organization."""
        parser = argparse.ArgumentParser(prog='get_extensions', add_help=True)
        parser.add_argument("-s", "--save", help="Boolean. Save extensions to a JSON file. Default False. Possible values: True, False", type=str2bool, nargs="?", const=True, default=False)
        try:
            args = parser.parse_args(shlex.split(arg))
            extensions = self.admin.getExtensionsCatalogue()
            if len(extensions) == 0:
                console.print("No extensions found in this instance.", style="yellow")
                return
            table = Table(title="Available Extensions")
            table.add_column("ID", style="cyan", no_wrap=True)
            table.add_column("Name", style="magenta")
            table.add_column("Version", style="green")
            table.add_column("Current Published State", style="yellow")
            for ext in extensions:
                ext_id = ext['id']
                ext_name = ext['attributes']['name']
                ext_version = ext['attributes']['version']
                ext_current_published_state = str(ext['attributes']['published'])
                table.add_row(ext_id, ext_name, ext_version, ext_current_published_state)
            console.print(table)
            if args.save:
                with open("extensions.json", "w") as f:
                    json.dump(extensions, f, indent=4)
                console.print(f"Extensions saved to extensions.json", style="green")
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return
    
    @login_required
    def do_load_synchronizer(self, arg:Any) -> None:
        """Load a synchronizer to manage synchronization between different properties."""
        parser = argparse.ArgumentParser(prog='load_synchronizer', add_help=True)
        parser.add_argument("base_name", help="Name of the Launch Property to use as base", type=str)
        parser.add_argument("-t", "--targets", help="list of target property names for synchronization", nargs='+', type=str, default=None)
        parser.add_argument("-dy","--dynamic_component", help="Name of the Data Element that would contain dynamic component rules", type=str, default=None)
        try:
            args = parser.parse_args(shlex.split(arg))
            if args.targets is None:
                console.print("(!) Please provide at least one target property name using the -t or --targets option.", style="red")
                return
            synchronizer = launchpy.Synchronizer(base=args.base_name, targets=args.targets, dynamicRuleComponent=args.dynamic_component)
            synchronizer_shell = SynchronizerCLI(synchronizer)
            synchronizer_shell.cmdloop()
        except Exception as e:
            console.print(f"(!) Error: {str(e)}", style="red")
            return
        except SystemExit:
            return

    def do_clear(self, arg:Any) -> None:
        """Clear the terminal screen."""
        clear_terminal()

    def do_exit(self, arg:Any) -> bool:
        """Exit the application."""
        console.print(Panel("Exiting...", style="blue"))
        return True  # Returning True breaks the cmdloop
    
    def do_EOF(self, args:Any) -> None:
        """Handle Ctrl+D"""
        console.print(Panel("Exiting...", style="blue"))
        return True

def main():
    # ARGPARSE: Handles the initial setup flags
    parser = argparse.ArgumentParser(description="Interactive Client Tool",add_help=True)
    
    # Optional: Allow passing user/pass via flags to skip the interactive login step
    parser.add_argument("-s", "--secret", help="Secret")
    parser.add_argument("-o", "--org_id", help="Auto-login org ID")
    parser.add_argument("-sc", "--scopes", help="Scopes")
    parser.add_argument("-cid", "--client_id", help="Auto-login client ID")
    parser.add_argument("-cf", "--config_file", help="Path to config file", default=None)
    parser.add_argument("-p", "--property", help="Property Name to auto-load on startup", default=None)
    parser.add_argument("-on", "--org_name", help="Organization Name to use from config file", default=None)
    parser.add_argument("--proxy", help="Proxy URL for both HTTP and HTTPS")
    args = parser.parse_args() 
    shell = MainShell(**vars(args))
    try:
        shell.cmdloop()
    except KeyboardInterrupt:
        console.print(Panel("\nForce closing...", style="red"))

if __name__ == "__main__":
    main()