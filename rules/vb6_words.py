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
"""The word tables of the Visual Basic 6 reader: kinds of value, everyday functions, window parts and events."""
from phrases import P

# The language's own words: they are never the name of a procedure that is called.
RESERVED = set("""addressof and as boolean byref byte byval call case cbool cbyte cdate close const currency date declare defbool
defbyte defcur defdate defdbl defint deflng defobj defsng defstr defvar dim do double each else elseif empty end enum eqv erase event
exit false for friend function get global gosub goto if imp implements in integer is let lib like long loop lset me mod new next not
nothing null object on open option optional or paramarray preserve print private property public put raiseevent redim rem resume return
rset select set single static step stop string sub then to true type typeof unload until variant wend while with withevents write xor""".split())
RESERVED -= {"cbool", "cbyte", "cdate", "date", "string"}  # these are functions too

# A kind of value, said in words, and how it behaves in a condition.
TYPES = {"integer": (P("whole number"), "num"), "long": (P("large whole number"), "num"), "longlong": (P("very large whole number"), "num"),
         "longptr": (P("memory address"), "num"), "byte": (P("whole number from 0 to 255"), "num"), "single": (P("number with decimals"), "num"),
         "double": (P("precise number with decimals"), "num"), "currency": (P("amount of money"), "num"), "decimal": (P("exact number with decimals"), "num"),
         "string": (P("text"), "text"), "boolean": (P("true or false"), "bool"), "date": (P("date and time"), "date"),
         "variant": (P("any kind of value"), None), "object": (P("any object"), "object")}
SUFFIXES = {"%": "integer", "&": "long", "!": "single", "#": "double", "@": "currency", "$": "string"}
CONVERSIONS = {"cint": "integer", "clng": "long", "clnglng": "longlong", "clngptr": "longptr", "cbyte": "byte", "csng": "single", "cdbl": "double",
               "ccur": "currency", "cdec": "decimal", "cbool": "boolean", "cdate": "date", "cvdate": "date", "cvar": "variant"}
DEFTYPES = {"defint": "integer", "deflng": "long", "defstr": "string", "defbool": "boolean", "defdbl": "double", "defsng": "single",
            "defbyte": "byte", "defcur": "currency", "defdate": "date", "defobj": "object", "defvar": "variant", "defdec": "decimal"}

# Everyday functions: (name, how many values) -> words. A capital marks something that is done.
KNOWN = {
    ("len", 1): "the number of characters in {0}", ("lenb", 1): "the number of bytes in {0}",
    ("left", 2): "the first {1} characters of {0}", ("right", 2): "the last {1} characters of {0}",
    ("leftb", 2): "the first {1} bytes of {0}", ("rightb", 2): "the last {1} bytes of {0}",
    ("mid", 2): "the part of {0} from position {1} on", ("mid", 3): "{2} characters of {0}, starting at position {1}",
    ("midb", 2): "the bytes of {0} from position {1} on", ("midb", 3): "{2} bytes of {0}, starting at position {1}",
    ("instr", 2): "the position of {1} in {0}", ("instr", 3): "the position of {2} in {1}, searching from position {0}",
    ("instr", 4): "the position of {2} in {1}, searching from position {0}, comparing in the way {3}",
    ("instrrev", 2): "the position of the last {1} in {0}", ("instrrev", 3): "the position of the last {1} in {0}, searching back from position {2}",
    ("trim", 1): "{0} without spaces around it", ("ltrim", 1): "{0} without spaces in front", ("rtrim", 1): "{0} without spaces behind",
    ("ucase", 1): "{0} in capital letters", ("lcase", 1): "{0} in small letters", ("strreverse", 1): "{0} written backwards",
    ("replace", 3): "{0} with {1} replaced by {2}", ("split", 1): "{0} split into words", ("split", 2): "{0} split at each {1}",
    ("split", 3): "{0} split at each {1}, into at most {2} parts", ("join", 1): "the items of {0} joined with spaces", ("join", 2): "the items of {0} joined with {1}",
    ("filter", 2): "the entries of {0} that contain {1}", ("space", 1): "{0} spaces", ("spc", 1): "{0} spaces", ("tab", 1): "a jump to column {0}", ("string", 2): "the character {1}, repeated {0} times",
    ("strcomp", 2): "how the texts {0} and {1} compare (0 means equal)", ("strcomp", 3): "how the texts {0} and {1} compare (0 means equal), in the way {2}",
    ("strconv", 2): "{0} changed in the way {1}",
    ("val", 1): "the number at the start of {0}", ("str", 1): "{0} as text, with room for a sign", ("cstr", 1): "{0} as text",
    ("format", 1): "{0} as text", ("format", 2): "{0} written in the format {1}",
    ("formatnumber", 1): "{0} written as a number", ("formatnumber", 2): "{0} written as a number with {1} decimals",
    ("formatcurrency", 1): "{0} written as money", ("formatpercent", 1): "{0} written as a percentage", ("formatdatetime", 1): "{0} written as a date",
    ("formatdatetime", 2): "{0} written in the format {1}",
    ("chr", 1): "the character with code {0}", ("chrw", 1): "the Unicode character with code {0}", ("chrb", 1): "the byte with the value {0}",
    ("asc", 1): "the code of the first character of {0}", ("ascw", 1): "the Unicode code of the first character of {0}", ("ascb", 1): "the first byte of {0}",
    ("hex", 1): "{0} written in hexadecimal", ("oct", 1): "{0} written in octal",
    ("abs", 1): "{0} without its minus sign", ("int", 1): "{0} rounded down", ("fix", 1): "{0} with its decimals cut off",
    ("sgn", 1): "the sign of {0} (-1, 0 or 1)", ("sqr", 1): "the square root of {0}", ("round", 1): "{0} rounded", ("round", 2): "{0} rounded to {1} decimals",
    ("exp", 1): "e to the power of {0}", ("log", 1): "the natural logarithm of {0}", ("sin", 1): "the sine of {0}", ("cos", 1): "the cosine of {0}",
    ("tan", 1): "the tangent of {0}", ("atn", 1): "the arctangent of {0}",
    ("rnd", 0): "a random number from 0 up to 1", ("rnd", 1): "a random number from 0 up to 1, chosen using {0}",
    ("now", 0): "the current date and time", ("date", 0): "today’s date", ("time", 0): "the current time", ("timer", 0): "the number of seconds since midnight",
    ("year", 1): "the year of {0}", ("month", 1): "the month of {0}", ("day", 1): "the day of {0}", ("hour", 1): "the hour of {0}",
    ("minute", 1): "the minute of {0}", ("second", 1): "the second of {0}", ("weekday", 1): "the day of the week of {0}",
    ("monthname", 1): "the name of month number {0}", ("weekdayname", 1): "the name of weekday number {0}",
    ("dateserial", 3): "the date with year {0}, month {1} and day {2}", ("timeserial", 3): "the time with hour {0}, minute {1} and second {2}",
    ("datevalue", 1): "the date written in {0}", ("timevalue", 1): "the time written in {0}",
    ("dateadd", 3): "{2} moved forward by {1} steps of the unit {0}", ("datediff", 3): "the number of steps of the unit {0} from {1} to {2}",
    ("datepart", 2): "the part {0} of the date {1}",
    ("ubound", 1): "the highest position in {0}", ("lbound", 1): "the lowest position in {0}",
    ("ubound", 2): "the highest position in dimension {1} of {0}", ("lbound", 2): "the lowest position in dimension {1} of {0}",
    ("isnumeric", 1): "{0} can be read as a number", ("isdate", 1): "{0} can be read as a date", ("isnull", 1): "{0} is nothing (null)",
    ("isempty", 1): "{0} has no value yet", ("ismissing", 1): "{0} was left out", ("isarray", 1): "{0} is a list",
    ("isobject", 1): "{0} is an object", ("iserror", 1): "{0} is an error value",
    ("typename", 1): "the name of the kind of {0}", ("vartype", 1): "the number for the kind of {0}",
    ("freefile", 0): "a free file number", ("eof", 1): "the end of file number {0} has been reached",
    ("lof", 1): "the size of file number {0}", ("loc", 1): "the current place in file number {0}", ("seek", 1): "the next place in file number {0}",
    ("filelen", 1): "the size of the file {0}", ("filedatetime", 1): "the date the file {0} was last changed",
    ("dir", 0): "the next matching file name", ("dir", 1): "the first file name matching {0} (empty if there is none)",
    ("dir", 2): "the first name matching {0} of the kind {1} (empty if there is none)", ("curdir", 0): "the current folder",
    ("getattr", 1): "the settings of the file {0}", ("command", 0): "the values the program was started with",
    ("environ", 1): "the system setting {0}", ("createobject", 1): "a new {0} object", ("getobject", 1): "the object in {0}",
    ("getobject", 2): "the running object {1} from {0}",
    ("rgb", 3): "the color mixed from red {0}, green {1} and blue {2}", ("qbcolor", 1): "the standard color number {0}",
    ("loadpicture", 1): "the picture in the file {0}", ("loadresstring", 1): "the text number {0} stored in the program",
    ("loadresdata", 2): "the data number {0} of the kind {1} stored in the program",
    ("getsetting", 3): "the saved setting {2} of {0}, part {1}", ("getsetting", 4): "the saved setting {2} of {0}, part {1}, or {3} if there is none",
    ("varptr", 1): "the memory address of {0}", ("strptr", 1): "the memory address of the text {0}", ("objptr", 1): "the memory address of the object {0}",
    ("array", None): "the list {0}", ("choose", None): "the value at position {0} of {1}",
    ("beep", 0): "Make a beep", ("doevents", 0): "Let Windows handle waiting events", ("randomize", 0): "Start the random numbers afresh",
    ("randomize", 1): "Start the random numbers afresh from {0}", ("sendkeys", 1): "Type the keys {0} into the active window",
    ("sendkeys", 2): "Type the keys {0} into the active window, waiting if {1}", ("appactivate", 1): "Bring the window {0} to the front",
    ("savesetting", 4): "Save {3} as the setting {2} of {0}, part {1}", ("deletesetting", 2): "Delete the saved settings of {0}, part {1}",
    ("chdir", 1): "Make {0} the current folder", ("chdrive", 1): "Make {0} the current drive", ("mkdir", 1): "Make the folder {0}",
    ("rmdir", 1): "Remove the folder {0}", ("kill", 1): "Delete the file {0}", ("filecopy", 2): "Copy the file {0} to {1}",
    ("setattr", 2): "Set the settings of the file {0} to {1}",
}
# Wordings above that are answers of yes or no.
YES_NO = {KNOWN[key] for key in KNOWN if key[0].startswith("is") or key[0] == "eof"}
NUMERIC = {"len", "lenb", "instr", "instrrev", "val", "abs", "int", "fix", "sgn", "ubound", "lbound", "asc", "ascw", "strcomp", "lof", "filelen", "freefile", "vartype",
           "year", "month", "day", "hour", "minute", "second", "weekday", "datediff", "rgb", "timer", "getattr", "round", "sqr"}

# Constants everybody meets.
CONSTANTS = {"vbcrlf": P("a line break"), "vbnewline": P("a line break"), "vbtab": P("a tab"), "vbnullstring": P("no text (vbNullString)")}

# The parts of a window.
PARTS = {"form": P("a window"), "mdiform": P("a main window that holds other windows"), "commandbutton": P("a button"), "textbox": P("a text box"),
         "label": P("a label"), "frame": P("a frame around a group"), "checkbox": P("a check box"), "optionbutton": P("an option button"),
         "listbox": P("a list"), "combobox": P("a choice list"), "timer": P("a timer"), "picturebox": P("a picture box"), "image": P("a picture"),
         "menu": P("a menu entry"), "hscrollbar": P("a sideways scroll bar"), "vscrollbar": P("a scroll bar"), "shape": P("a drawn shape"),
         "line": P("a drawn line"), "usercontrol": P("a window part of your own"), "data": P("a link to a database"), "drivelistbox": P("a list of drives"),
         "dirlistbox": P("a list of folders"), "filelistbox": P("a list of files"), "progressbar": P("a progress bar")}

# Events: what a procedure named part_Event answers to.
EVENTS = {"click": "It runs when {0} is clicked", "dblclick": "It runs when {0} is double-clicked", "change": "It runs when {0} is changed",
          "load": "It runs when {0} is loaded", "unload": "It runs when {0} is about to be removed from memory", "queryunload": "It runs when {0} is about to close",
          "initialize": "It runs when {0} is set up", "terminate": "It runs when {0} is cleared away", "activate": "It runs when {0} becomes the active window",
          "resize": "It runs when the size of {0} changes", "paint": "It runs when {0} has to be drawn again", "timer": "It runs each time {0} fires",
          "keypress": "It runs when a key is typed in {0}", "keydown": "It runs when a key is pressed down in {0}", "keyup": "It runs when a key is let go in {0}",
          "mousedown": "It runs when a mouse button is pressed on {0}", "mouseup": "It runs when a mouse button is let go on {0}",
          "mousemove": "It runs when the mouse moves over {0}", "gotfocus": "It runs when {0} gets the keyboard", "lostfocus": "It runs when {0} loses the keyboard"}
