# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
"""The words of rules/powershell.py: what the operators, the automatic variables and the well-known commands say."""
from phrases import OPPOSITE, P, Act, listed

# Automatic variables that have a plain meaning.
AUTOMATIC = {"null": "nothing (null)", "true": "true", "false": "false", "psscriptroot": "the folder this file is in", "pscommandpath": "the path of this file",
             "lastexitcode": "the exit code of the last program", "error": "the list of errors so far",
             "psboundparameters": "the parameters that were given, with their values", "pwd": "the current folder", "home": "your home folder",
             "matches": "what the last pattern match found", "input": "what comes through the pipe", "pid": "the number of this PowerShell process"}
SCOPES = {"script": "{0} (shared by the whole file)", "global": "{0} (shared by every script)", "using": "{0} (taken from the code around)",
          "local": "{0} (only here)", "private": "{0} (hidden from the code called from here)"}
TYPES = {"int": "a whole number", "int32": "a whole number", "long": "a whole number", "int64": "a whole number", "string": "a text", "bool": "true or false",
         "boolean": "true or false", "switch": "a switch that is on or off", "double": "a number", "decimal": "a number", "float": "a number",
         "string[]": "a list of texts", "int[]": "a list of whole numbers", "object[]": "a list", "psobject[]": "a list", "hashtable[]": "a list", "array": "a list", "hashtable": "a group of names with values",
         "scriptblock": "a piece of code", "datetime": "a date and time", "version": "a version number", "uri": "a web address", "object": "any value",
         "pscustomobject": "an object", "psobject": "an object", "void": "nothing"}
TEST_WORDS = {"eq": "{0} equals {1}", "ne": "{0} is not equal to {1}", "gt": "{0} is greater than {1}", "ge": "{0} is at least {1}", "lt": "{0} is less than {1}",
              "le": "{0} is at most {1}", "like": "{0} fits the pattern {1}", "notlike": "{0} does not fit the pattern {1}", "match": "{0} matches the pattern {1}",
              "notmatch": "{0} does not match the pattern {1}", "contains": "{0} contains {1}", "notcontains": "{0} does not contain {1}",
              "in": "{0} is in {1}", "notin": "{0} is not in {1}", "is": "{0} is a kind of {1}", "isnot": "{0} is not a kind of {1}"}
# What "not" turns a test into.
OPPOSITES = dict(OPPOSITE)
for a, b in (("{0} fits the pattern {1}", "{0} does not fit the pattern {1}"), ("{0} matches the pattern {1}", "{0} does not match the pattern {1}"),
             ("{0} exists", "{0} does not exist"), ("the file {0} exists", "the file {0} does not exist"), ("the folder {0} exists", "the folder {0} does not exist"),
             ("{0} succeeds", "{0} fails"), ("{0} is empty or not set", "{0} is neither empty nor missing"), ("{0} is empty or only spaces", "{0} holds more than spaces"),
             ("{0} starts with {1}", "{0} does not start with {1}"), ("{0} ends with {1}", "{0} does not end with {1}"), ("{0} contains {1}", "{0} does not contain {1}"),
             ("{0} is set", "{0} is not set"), ("{0} is not zero", "{0} is zero"), ("{0} is true", "{0} is not true"), ("the last command succeeded", "the last command failed")):
    OPPOSITES[a], OPPOSITES[b] = b, a
TESTING = {*OPPOSITES, *TEST_WORDS.values(), "{0} is greater than {1}", "{0} is at least {1}", "{0} is less than {1}", "{0} is at most {1}", "not ({0})",
           "either {0} or {1}, but not both", "{0} (capital letters count)", "{0} is not zero or empty"}
ARITHMETIC = {"+": "{0} plus {1}", "-": "{0} minus {1}", "*": "{0} times {1}", "/": "{0} divided by {1}", "%": "{0} remainder after dividing by {1}",
              "band": "the bits set in both {0} and {1}", "bor": "the bits set in {0} or {1}", "bxor": "the bits set in only one of {0} and {1}",
              "shl": "{0} with its bits moved left by {1}", "shr": "{0} with its bits moved right by {1}", "??": "{0} or, if that is missing, {1}",
              "..": "the numbers from {0} to {1}", "as": "{0} converted to {1}, or nothing if that cannot be done", "f": "{0} filled in with {1}"}

ALIASES = {"?": "where-object", "where": "where-object", "%": "foreach-object", "foreach": "foreach-object", "ls": "get-childitem", "dir": "get-childitem",
           "gci": "get-childitem", "cat": "get-content", "gc": "get-content", "type": "get-content", "echo": "write-output", "write": "write-output",
           "cd": "set-location", "chdir": "set-location", "sl": "set-location", "pwd": "get-location", "gl": "get-location", "select": "select-object",
           "sort": "sort-object", "group": "group-object", "measure": "measure-object", "iex": "invoke-expression", "iwr": "invoke-webrequest",
           "irm": "invoke-restmethod", "rm": "remove-item", "del": "remove-item", "erase": "remove-item", "rd": "remove-item", "ri": "remove-item",
           "rmdir": "remove-item", "cp": "copy-item", "copy": "copy-item", "cpi": "copy-item", "mv": "move-item", "move": "move-item", "mi": "move-item",
           "ren": "rename-item", "rni": "rename-item", "ni": "new-item", "gi": "get-item", "sleep": "start-sleep", "ft": "format-table", "fl": "format-list",
           "saps": "start-process", "start": "start-process", "kill": "stop-process", "spps": "stop-process", "ps": "get-process", "gps": "get-process",
           "ipmo": "import-module", "gcm": "get-command", "set": "set-variable", "sv": "set-variable", "gv": "get-variable", "cls": "clear-host",
           "clear": "clear-host", "icm": "invoke-command", "sls": "select-string", "ipcsv": "import-csv", "epcsv": "export-csv", "pushd": "push-location",
           "popd": "pop-location", "rvpa": "resolve-path", "mkdir": "mkdir", "md": "mkdir"}
# The parameters of well-known commands, in the order in which values without a name are given to them.
POSITIONS = {
    "write-host": ("object",), "write-output": ("inputobject",), "write-error": ("message",), "write-warning": ("message",), "write-verbose": ("message",),
    "write-debug": ("message",), "write-information": ("messagedata",), "get-content": ("path",), "set-content": ("path", "value"), "add-content": ("path", "value"),
    "out-file": ("filepath",), "test-path": ("path",), "new-item": ("path",), "remove-item": ("path",), "copy-item": ("path", "destination"),
    "move-item": ("path", "destination"), "rename-item": ("path", "newname"), "get-item": ("path",), "get-childitem": ("path", "filter"), "mkdir": ("path",),
    "set-location": ("path",), "push-location": ("path",), "pop-location": (), "get-location": (), "join-path": ("path", "childpath"), "split-path": ("path",),
    "resolve-path": ("path",), "get-date": ("date",), "read-host": ("prompt",), "start-sleep": ("seconds",), "convertto-json": ("inputobject",),
    "convertfrom-json": ("inputobject",), "import-csv": ("path",), "export-csv": ("path",), "invoke-webrequest": ("uri",), "invoke-restmethod": ("uri",),
    "start-process": ("filepath", "argumentlist"), "stop-process": ("id",), "get-process": ("name",), "get-service": ("name",), "start-service": ("name",),
    "stop-service": ("name",), "restart-service": ("name",), "import-module": ("name",), "remove-module": ("name",), "get-module": ("name",),
    "install-module": ("name",), "new-object": ("typename", "argumentlist"), "add-type": ("typedefinition",), "invoke-expression": ("command",),
    "invoke-command": ("scriptblock",), "get-command": ("name",), "set-variable": ("name", "value"), "get-variable": ("name",), "remove-variable": ("name",),
    "set-alias": ("name", "value"), "set-strictmode": (), "get-itemproperty": ("path", "name"), "set-itemproperty": ("path", "name", "value"),
    "select-string": ("pattern", "path"), "out-null": (), "out-string": (), "out-host": (), "clear-host": (), "export-modulemember": ("function",),
    "format-table": ("property",), "format-list": ("property",), "get-random": ("maximum",), "where-object": ("property", "value"),
    "foreach-object": ("process",), "select-object": ("property",), "sort-object": ("property",), "group-object": ("property",), "measure-object": ("property",),
}
# Parameters that take no value.
SWITCHES = set("""force recurse passthru verbose debug whatif confirm nonewline raw ashashtable noprofile file directory append notypeinformation wait nonewwindow
 usebasicparsing assecurestring descending unique ascending casesensitive simplematch quiet hidden noclobber leaf parent resolve noenumerate asstring compress
 asjob allmatches notmatch list off unwind clear global disablenamechecking valueonly isvalid allowclobber skippublishercheck noexit nologo noninteractive
 sum average maximum minimum line word character windows syntax all showerror""".split())
# Where one of those names does take a value.
NOT_SWITCHES = {"get-random": {"maximum", "minimum"}}
# Programs that are started by their names alone.
PROGRAMS = set("""git dotnet npm npx node python py pip choco nuget msbuild cmd powershell pwsh ping ipconfig robocopy xcopy tar docker kubectl az msiexec schtasks
 netsh reg takeown icacls make cargo go java javac winget code gh curl wget ssh scp whoami hostname nslookup tracert netstat taskkill tasklist shutdown""".split())


def act(words, *values):
    return Act(words[0].lower() + words[1:], *values), True


def val(words, *values):
    return P(words, *values), False


NONE = None, False


def sentence(word, has, get, on, path, piped, found, part):
    """(sentence, whether it is something done) for a well-known command. has, get, on and path look up a parameter and
    note that the sentence speaks of it."""
    if word == "write-host":
        x = get("object")
        if on("nonewline"):
            return act("Write {0} without starting a new line", x) if x else act("Write what comes through, without starting a new line") if piped else NONE
        return act("Print {0}", x) if x else act("Print what comes through") if piped else act("Print an empty line")
    if word == "write-output":
        x = get("inputobject")
        return act("Send {0} on as output", x) if x else act("Send what comes through on as output") if piped else NONE
    if word in ("write-error", "write-warning", "write-verbose", "write-debug", "write-information"):
        x = get("messagedata" if word == "write-information" else "message")
        if x is None:
            return NONE
        return act({"write-error": "Print the error {0}", "write-warning": "Print the warning {0}", "write-verbose": "Print {0}, shown only when detailed messages are asked for",
                    "write-debug": "Print {0}, shown only when debugging messages are asked for", "write-information": "Record the message {0}"}[word], x)
    if word == "get-content":
        x = path()
        return NONE if not x else val("all text in the file {0}", x) if on("raw") else val("the lines of the file {0}", x)
    if word in ("set-content", "add-content"):
        x, v = path(), get("value")
        if not x or v is None and not piped:
            return NONE
        if v is None:
            return act("Write what comes through to the file {0}, replacing what it holds", x) if word == "set-content" else act("Add what comes through to the end of the file {0}", x)
        return act("Write {1} to the file {0}, replacing what it holds", x, v) if word == "set-content" else act("Add {1} to the end of the file {0}", x, v)
    if word == "test-path":
        x = path()
        if not x:
            return NONE
        kind = found("pathtype")
        if kind in ("leaf", "container"):
            has("pathtype")
            return val("the file {0} exists" if kind == "leaf" else "the folder {0} exists", x)
        return val("{0} exists", x)
    if word in ("new-item", "mkdir"):
        x = path()
        if not x:
            return NONE
        key = "itemtype" if found("itemtype") else "type"
        kind = found(key)
        if word == "mkdir" or kind in ("directory", "dir"):
            has(key)
            return act("Make the folder {0}", x)
        if kind == "file":
            has(key)
            return act("Create the file {0}", x)
        return act("Create a new item at {0}", x)
    if word == "remove-item":
        x = path()
        if not x:
            return act("Delete what comes through") if piped else NONE
        return act("Delete {0} and everything inside it", x) if on("recurse") else act("Delete {0}", x)
    if word in ("copy-item", "move-item"):
        x, y = path(), get("destination")
        if not y or not x and not piped:
            return NONE
        if not x:
            return act("Copy what comes through to {0}", y) if word == "copy-item" else act("Move what comes through to {0}", y)
        if word == "move-item":
            return act("Move {0} to {1}", x, y)
        return act("Copy {0} and everything inside it to {1}", x, y) if on("recurse") else act("Copy {0} to {1}", x, y)
    if word == "rename-item":
        x, y = path(), get("newname")
        return act("Rename {0} to {1}", x, y) if x and y else NONE
    if word == "get-item":
        x = path()
        return val("the file or folder at {0}", x) if x else NONE
    if word == "get-childitem":
        if piped:
            return NONE
        x = path() or P("the current folder")
        deep = on("recurse")
        if on("file"):
            text = P("the files in {0} and in the folders inside it", x) if deep else P("the files in {0}", x)
        elif on("directory"):
            text = P("the folders in {0} and in the folders inside it", x) if deep else P("the folders in {0}", x)
        else:
            text = P("the files and folders in {0} and in the folders inside it", x) if deep else P("the files and folders in {0}", x)
        f = get("filter")
        return (P("{0}, only those named like {1}", text, f) if f else text), False
    if word in ("set-location", "push-location"):
        x = path()
        return NONE if not x else act("Go to the folder {0}", x) if word == "set-location" else act("Go to the folder {0}, remembering the one before", x)
    if word == "pop-location":
        return act("Go back to the folder remembered before")
    if word == "get-location":
        return val("the current folder")
    if word == "join-path":
        x, y = path(), get("childpath")
        return val("the path {1} inside {0}", x, y) if x and y else NONE
    if word == "split-path":
        x = path()
        if not x:
            return NONE
        if on("leaf"):
            return val("the last part of the path {0}", x)
        on("parent")
        return val("the folder that holds {0}", x)
    if word == "resolve-path":
        x = path()
        return val("the full path of {0}", x) if x else NONE
    if word == "get-date":
        x, f = get("date"), get("format")
        text = P("the date and time {0}", x) if x else P("the current date and time")
        return (P("{0}, written as {1}", text, f) if f else text), False
    if word == "read-host":
        x = get("prompt")
        return val("the text typed in after the question {0}", x) if x else val("the line typed in")
    if word == "start-sleep":
        s = get("seconds")
        if s:
            return act("Wait {0} seconds", s)
        ms = get("milliseconds") or get("ms")
        return act("Wait {0} milliseconds", ms) if ms else NONE
    if word in ("convertto-json", "convertfrom-json"):
        x = get("inputobject") or (P("what comes through") if piped else None)
        if not x:
            return NONE
        return val("{0} written out as JSON text", x) if word == "convertto-json" else val("the data read from the JSON text {0}", x)
    if word == "import-csv":
        x = path()
        return val("the rows of the CSV file {0}", x) if x else NONE
    if word == "export-csv":
        x = path()
        return act("Write what comes through as rows to the CSV file {0}", x) if x and piped else NONE
    if word in ("invoke-webrequest", "invoke-restmethod"):
        x = get("uri")
        if not x:
            return NONE
        save = get("outfile")
        if save:
            return act("Download {0} into the file {1}", x, save)
        m = get("method")
        if m:
            return val("the answer to a {1} request to the web address {0}", x, m)
        return val("the answer from the web address {0}", x) if word == "invoke-webrequest" else val("the data from the web address {0}", x)
    if word == "start-process":
        x, a = get("filepath"), get("argumentlist")
        if not x:
            return NONE
        text = Act("start the program {0} with {1}", x, a) if a else Act("start the program {0}", x)
        return (Act("{0}, and wait until it ends", text) if on("wait") else text), True
    if word == "stop-process":
        x = get("id")
        if x:
            return act("Stop the process number {0}", x)
        name = get("name")
        if name:
            return act("Stop the processes named {0}", name)
        return act("Stop the processes that come through") if piped else NONE
    if word in ("get-process", "get-service", "get-module"):
        x = get("name")
        words = {"get-process": ("the running processes named {0}", "the running processes"), "get-service": ("the services named {0}", "the services"),
                 "get-module": ("the loaded modules named {0}", "the loaded modules")}[word]
        return NONE if piped else val(words[0], x) if x else val(words[1])
    if word in ("start-service", "stop-service", "restart-service"):
        x = get("name")
        if not x:
            return NONE
        return act({"start-service": "Start the service {0}", "stop-service": "Stop the service {0}", "restart-service": "Restart the service {0}"}[word], x)
    if word == "import-module":
        x = get("name")
        return act("Use the module {0}", x) if x else NONE
    if word == "remove-module":
        x = get("name")
        return act("Unload the module {0}", x) if x else act("Unload the modules that come through") if piped else NONE
    if word == "install-module":
        x = get("name")
        return act("Install the module {0}", x) if x else NONE
    if word == "new-object":
        kind = found("typename", True)
        if not kind or not has("typename"):
            return NONE
        a = found("argumentlist", None)
        if a is None:
            return val("a new {0}", kind)
        has("argumentlist")
        while a.kind == "paren":
            a = a.of
        return val("a new {0} using {1}", kind, listed(part(v) for v in (a.items if a.kind == "array" else [a])))
    if word == "add-type":
        a = get("assemblyname")
        if a:
            return act("Load the program library {0}", a)
        c = get("typedefinition")
        return act("Build new types from the code {0}", c) if c else NONE
    if word == "invoke-expression":
        x = get("command") or (P("what comes through") if piped else None)
        return act("Run the text {0} as code", x) if x else NONE
    if word == "invoke-command":
        x = get("scriptblock")
        return act("Run {0}", x) if x else NONE
    if word == "get-command":
        x = get("name")
        return val("the command named {0}", x) if x else NONE
    if word == "set-variable":
        x, v = get("name"), get("value")
        return act("Set the variable named {0} to {1}", x, v) if x and v else NONE
    if word == "get-variable":
        x = get("name")
        return val("the variable named {0}", x) if x else NONE
    if word == "remove-variable":
        x = get("name")
        return act("Forget the variable {0}", x) if x else NONE
    if word == "set-alias":
        x, v = get("name"), get("value")
        return act("Let {0} be another name for {1}", x, v) if x and v else NONE
    if word == "set-strictmode":
        v = get("version")
        if v:
            return act("From here on, check strictly for mistakes (version {0})", v)
        return act("From here on, stop checking strictly for mistakes") if on("off") else NONE
    if word == "get-itemproperty":
        x, name = path(), get("name")
        return NONE if not x else val("the value {1} of {0}", x, name) if name else val("the properties of {0}", x)
    if word == "set-itemproperty":
        x, name, v = path(), get("name"), get("value")
        return act("Set {1} of {0} to {2}", x, name, v) if x and name and v else NONE
    if word == "select-string":
        x, p = path(), get("pattern")
        if not p:
            return NONE
        if x:
            return val("the lines of {1} that match the pattern {0}", p, x)
        return val("the lines coming through that match the pattern {0}", p) if piped else NONE
    if word == "out-null":
        return act("Throw away the output")
    if word == "out-string":
        return val("what comes through, as one text") if piped else NONE
    if word == "out-host":
        return act("Show what comes through on the screen") if piped else NONE
    if word == "out-file":
        x = get("filepath") or get("literalpath")
        if not x or not piped:
            return NONE
        return act("Add what comes through to the end of the file {0}", x) if on("append") else act("Write what comes through to the file {0}, replacing what it holds", x)
    if word == "clear-host":
        return act("Clear the screen")
    if word == "export-modulemember":
        given = [x for x in (get("function"), get("alias")) if x]
        return act("Share {0} with other modules", listed(given)) if given else NONE
    if word in ("format-table", "format-list"):
        p = get("property")
        if word == "format-table":
            return act("Show as a table: {0}", p) if p else act("Show as a table")
        return act("Show as a list: {0}", p) if p else act("Show as a list")
    if word == "get-random":
        low, high = get("minimum"), get("maximum")
        if low and high:
            return val("a random number from {0} to just before {1}", low, high)
        if high:
            return val("a random number from 0 to just before {0}", high)
        return val("a random number at least {0}", low) if low else val("a random number")
    return NONE
