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
"""Plain-English reader for HAR files (browser network recordings, such as File Lens's network.har).

Prints the same report shape as analyze_json.py. The source pane shows the recording made readable: one block per
entry with its request and its answer, and answers stored base64-encoded are decoded first, so their text (web
addresses, settings such as "shouldBlur") can be read and searched. Pictures, videos, fonts and other non-text answers
are named with their size, not shown. Sections: the whole file, the web addresses found inside the answers, and one
section per entry."""
import base64, binascii, hashlib, json, re, sys
from pathlib import Path
from urllib.parse import urlsplit

from platforms import limit_memory

MAX_SHOWN = 1_000_000  # characters of one text answer shown in the source pane
MAX_CODE_SHOWN = 20_000  # characters of one script or style sheet shown (program code; long and rarely the point)
MAX_TOTAL = 60_000_000  # characters in the whole source pane; after that, entries are listed without their answers
WRAP = 4_000  # a longer line is shown in pieces of this length
MAX_ROWS = 1500  # rows in the addresses section
PER_SERVER = 15  # addresses per server in that section (the source pane lists them all)
MAX_ADDRESS_LINES = 20_000  # lines in the address list at the top of the source pane
MEMORY = 7 * 1024**3  # a 446 MB recording can need 3 GB; the largest accepted one is 1 GB
MAX_ENTRIES = 20_000  # entries given their own section

TEXT_MIME = re.compile(r"json|text/|javascript|ecmascript|xml|html|css|svg|x-www-form-urlencoded|graphql|event-stream|ndjson|x-component", re.I)
CODE_MIME = re.compile(r"javascript|ecmascript|text/css", re.I)
ADDRESS = re.compile(r"https?://[^\s\"'<>\\`{}|^]+", re.I)
VIDEO = re.compile(r"\.(mp4|webm|m3u8|mov|mkv|m4v|mpd)(\?|$)|//vid[.\-]|/video", re.I)


def path_of(address):
    try:
        return urlsplit(address).path or "/"
    except ValueError:
        return address


def plural(n, one, many=None):
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def kind_of(mime):
    m = (mime or "").lower()
    for test, word in (("json", "JSON"), ("html", "a web page (HTML)"), ("javascript", "program code (JavaScript)"),
                       ("ecmascript", "program code (JavaScript)"), ("css", "a style sheet (CSS)"), ("svg", "a drawing (SVG)"),
                       ("xml", "XML"), ("event-stream", "a live event stream"), ("x-component", "page data (React)"),
                       ("text/", "text"), ("image/", "a picture"), ("video/", "a video"), ("audio/", "sound"),
                       ("font", "a font"), ("wasm", "a WebAssembly program")):
        if test in m:
            return word
    return f"data ({mime})" if mime else "data of no stated type"


def body_of(content):
    """The answer as text, or None when it isn't text. Also says whether it was stored base64-encoded."""
    text = content.get("text")
    if text is None:
        return None, False, 0
    mime = content.get("mimeType") or ""
    if content.get("encoding") == "base64":
        try:
            raw = base64.b64decode(text, validate=False)
        except (binascii.Error, ValueError):
            return None, True, 0
        size = len(raw)
        if not TEXT_MIME.search(mime) and (mime or b"\x00" in raw[:4096]):
            return None, True, size
        try:
            return raw.decode("utf-8"), True, size
        except UnicodeDecodeError:
            return (raw.decode("utf-8", "replace"), True, size) if TEXT_MIME.search(mime) else (None, True, size)
    size = len(text.encode("utf-8", "surrogatepass"))
    if mime and not TEXT_MIME.search(mime) and not text.isprintable():
        return None, False, size
    return text, False, size


def readable(body):
    """The answer laid out in lines: JSON (and one-JSON-per-line answers, as tRPC streams send) indented."""
    try:
        return json.dumps(json.loads(body), indent=1, ensure_ascii=False).split("\n")
    except ValueError:
        pass
    parts = [p for p in body.split("\n") if p.strip()]
    if 1 < len(parts) <= 5000:
        try:
            out = []
            for p in parts:
                out += json.dumps(json.loads(p), indent=1, ensure_ascii=False).split("\n")
            return out
        except ValueError:
            pass
    return body.split("\n")


def server_of(address):
    try:
        return urlsplit(address).hostname
    except ValueError:  # not a proper address; listed all the same
        return None


def addresses_in(text):
    found = []
    for m in ADDRESS.finditer(text.replace("\\/", "/").replace("\\u0026", "&")):
        a = m.group().rstrip(".,;:)]")
        if re.fullmatch(r"https?://\[[^\]/]*", a, re.I):
            a += "]"  # the bracket belongs to a numeric (IPv6) server address
        if len(a) > 10:
            found.append(a)
    return found


def analyze(path):
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    base = dict(inferredIncludes=[], classes=[], hash=digest, deps=[],
                build=dict(standard="HAR", source=None, macros=[], warnings=[]))
    try:
        har = json.loads(data)
    except UnicodeDecodeError as e:
        return dict(base, code=[""], functions=[], issues=[f"This is not a valid HAR file: from byte {e.start:,} on it holds data that is not text, so it is damaged or not a recording."])
    except ValueError as e:
        m = re.search(r"line (\d+) column (\d+)", str(e))
        where = f" (line {m.group(1)}, column {m.group(2)})" if m else ""
        return dict(base, code=[""], functions=[], issues=[f"This is not a valid HAR file: it is not valid JSON{where}."])
    del data
    entries = (har.get("log") or {}).get("entries") if isinstance(har, dict) else None
    if not isinstance(entries, list):
        return dict(base, code=[""], functions=[], issues=["This is valid JSON but not a HAR file: it has no log.entries list."])

    code = []
    total = [0]

    def add(line):
        # Count the whole line. The pieces below are only how it is shown.
        total[0] += len(line)
        while len(line) > WRAP:
            code.append(line[:WRAP]); line = line[WRAP:]
        code.append(line)
        return len(code)

    # First pass: decode every answer once, find repeats and the web addresses inside.
    info = []
    seen_body = {}
    first_seen = {}  # address -> (entry number, kind)
    hosts = {}
    stats = dict(text=0, decoded=0, other=0, missing=0, failed=0)
    for i, e in enumerate(entries):
        req, res = e.get("request") or {}, e.get("response") or {}
        content = res.get("content") or {}
        body, was64, size = body_of(content)
        url = req.get("url") or ""
        host = server_of(url) or "(no server)"
        hosts[host] = hosts.get(host, 0) + 1
        status = res.get("status") or 0
        same = None
        found = []
        if body is not None:
            stats["text"] += 1
            stats["decoded"] += was64
            key = hashlib.sha1(body.encode("utf-8", "surrogatepass")).hexdigest()
            if len(body) >= 200 and key in seen_body:
                same = seen_body[key]
            else:
                seen_body.setdefault(key, i + 1)
            found = addresses_in(body)
            for a in found:
                first_seen.setdefault(a, i + 1)
        elif content.get("text") is not None:
            stats["other"] += 1
        elif status:
            stats["missing"] += 1
        if not status:
            stats["failed"] += 1
        info.append(dict(req=req, res=res, content=content, body=body, was64=was64, size=size, url=url, host=host,
                         status=status, same=same, found=found))

    # The whole file, at the top of the source pane.
    whole_start = add(f"━━━ {path.name}: a browser network recording (HAR) ━━━")
    add(f"{plural(len(entries), 'entry', 'entries')} (requests and their answers) to {plural(len(hosts), 'server')}.")
    add(f"Text answers: {stats['text']:,}, of them {stats['decoded']:,} stored base64-encoded and decoded here.")
    add(f"Pictures, videos, fonts and other non-text answers: {stats['other']:,} (named with their size, not shown).")
    add(f"Answers the recording did not keep: {stats['missing']:,}. Requests with no answer at all: {stats['failed']:,}.")
    add("Entry numbers count from 1. The index in brackets counts from 0, as programs number the entries list.")
    whole_end = add("")

    # Every web address found inside the answers, videos first.
    by_host = {}
    for a, n in first_seen.items():
        by_host.setdefault(server_of(a) or "?", []).append((a, n))
    order = sorted(by_host, key=lambda h: (-sum(bool(VIDEO.search(a)) for a, _ in by_host[h]), -len(by_host[h]), h))
    addr_start = add(f"━━━ Web addresses inside the answers: {plural(len(first_seen), 'address', 'addresses')} on {plural(len(by_host), 'server')} ━━━")
    addr_rows = []
    addr_line = {}
    cut = False
    for h in order:
        items = sorted(by_host[h], key=lambda x: (not VIDEO.search(x[0]), x[1]))
        if len(code) - addr_start > MAX_ADDRESS_LINES:
            cut = True; break
        hl = add(f"{h}: {plural(len(items), 'address', 'addresses')}")
        if len(addr_rows) < MAX_ROWS:
            addr_rows.append(dict(line=hl, end=hl, tag="Server", depth=0, when="",
                                  body=f"{h}: {plural(len(items), 'address', 'addresses')} inside the answers"))
        for k, (a, n) in enumerate(items):
            if len(code) - addr_start > MAX_ADDRESS_LINES:
                cut = True; break
            ln = add(f"   {a}    (first in entry {n:,})")
            addr_line[a] = ln
            if len(addr_rows) < MAX_ROWS and k < PER_SERVER:
                addr_rows.append(dict(line=ln, end=ln, tag="Address", depth=1, when="", body=f"{a}, first in entry {n:,}"))
            elif len(addr_rows) < MAX_ROWS and k == PER_SERVER:
                addr_rows.append(dict(line=ln, end=ln, tag="More", depth=1, when="", body=f"…and {len(items) - PER_SERVER:,} more on {h}, listed in the source pane"))
    if cut:
        add(f"…the list stops here after {MAX_ADDRESS_LINES:,} lines.")
    if len(addr_rows) >= MAX_ROWS:
        addr_rows.append(dict(line=addr_rows[-1]["line"], end=addr_rows[-1]["end"], tag="Review", depth=0, when="",
                              body=f"Only the first {MAX_ROWS} rows are listed here; the source pane lists more."))
    addr_end = add("")

    functions = [
        dict(name="Whole file", title="Whole file",
             signature=f"{path.name}   ·   This is a browser network recording (HAR): {plural(len(entries), 'request')} and the answers the browser kept.",
             rows=[dict(line=whole_start + k, end=whole_start + k, tag="Summary", depth=0, when="", body=code[whole_start + k - 1]) for k in range(1, 6)]),
        dict(name="Addresses in answers", title="Web addresses inside the answers",
             signature=f"Addresses   ·   {plural(len(first_seen), 'web address', 'web addresses')} found inside the answers, on {plural(len(by_host), 'server')}.",
             rows=addr_rows),
    ]
    functions[0].update(line=whole_start, end=whole_end)
    functions[1].update(line=addr_start, end=addr_end)

    # One block and one section per entry.
    for i, x in enumerate(info):
        n = i + 1
        req, res, content = x["req"], x["res"], x["content"]
        method = req.get("method") or "GET"
        url = x["url"]
        start = add(f"━━━ Entry {n:,}  (index {i}) ━━━")
        rows = []
        rows.append(dict(line=add(f"{method} {url}"), tag="Request",
                         body=f"Asked {x['host']} for {path_of(url)} ({method})."))
        post = (req.get("postData") or {}).get("text")
        if post:
            ln = add(f"Sent with it ({plural(len(post), 'character')}):")
            for part in readable(post)[:400]:
                add("   " + part)
            rows.append(dict(line=ln, tag="Sent", body=f"Sent {plural(len(post), 'character')} with the request."))
        mime = content.get("mimeType") or ""
        status = x["status"]
        if not status:
            rows.append(dict(line=add("No answer: the request failed or was blocked."), tag="Answer",
                             body="No answer: the request failed or was blocked."))
        else:
            what = kind_of(mime)
            line = add(f"Answer: {status} {res.get('statusText') or ''}".rstrip() + f" · {what}" + (f" · {x['size']:,} bytes" if x["size"] else ""))
            rows.append(dict(line=line, tag="Answer", body=f"The server answered {status} with {what}" + (f", {x['size']:,} bytes." if x["size"] else ".")))
        if content.get("comment"):
            rows.append(dict(line=add(f"Note in the recording: {content['comment']}"), tag="Note", body=f"The recording notes: {content['comment']}."))
        body = x["body"]
        if body is None:
            if content.get("text") is not None:
                rows.append(dict(line=add(f"Not shown: {kind_of(mime)} is not text."), tag="Kept",
                                 body=f"The answer is {kind_of(mime)}, kept in the file but not shown as text."))
            elif status:
                rows.append(dict(line=add("The recording did not keep this answer."), tag="Missing",
                                 body="The recording did not keep this answer."))
        elif x["same"]:
            rows.append(dict(line=add(f"Same answer as entry {x['same']:,} (index {x['same'] - 1}), not repeated here."), tag="Same",
                             body=f"The answer is exactly the same as entry {x['same']:,}'s."))
        elif total[0] > MAX_TOTAL:
            rows.append(dict(line=add("Not shown: the source pane is full. The answer is in the file."), tag="Review",
                             body="Not shown here: this recording is too large to show every answer."))
        else:
            if x["was64"]:
                rows.append(dict(line=add("Stored base64-encoded in the file; decoded here:"), tag="Decoded",
                                 body="The answer is stored base64-encoded in the file. PlainSight decoded it to show it."))
            else:
                add("Answer text:")
            limit = MAX_CODE_SHOWN if CODE_MIME.search(mime) else MAX_SHOWN
            shown = body[:limit]
            first = len(code) + 1
            for part in readable(shown) if len(body) <= limit else shown.split("\n"):
                add("   " + part)
            if len(body) > limit:
                add(f"   …{len(body) - limit:,} more characters not shown.")
            rows.append(dict(line=first, end=len(code), tag="Text", body=f"The answer's text: lines {first:,} to {len(code):,}."))
        if x["found"]:
            uniq = list(dict.fromkeys(x["found"]))
            vids = [a for a in uniq if VIDEO.search(a)]
            rows.append(dict(line=rows[-1]["line"], tag="Addresses",
                             body=f"{plural(len(uniq), 'web address', 'web addresses')} inside the answer" + (f", {plural(len(vids), 'video address', 'video addresses')}" if vids else "") + "."))
            text_rows = [r for r in rows if r["tag"] == "Text"]
            lo, hi = (text_rows[0]["line"], text_rows[0]["end"]) if text_rows else (0, 0)
            for a in (vids + [a for a in uniq if a not in vids])[:60]:
                at = next((k for k in range(lo, hi + 1) if a in code[k - 1]), None) if lo else None
                rows.append(dict(line=at or addr_line.get(a, rows[-1]["line"]), tag="Address", body=a))
            if len(uniq) > 60:
                rows.append(dict(line=rows[-1]["line"], tag="Review", body=f"…and {len(uniq) - 60:,} more addresses in this answer."))
        end = add("")
        for r in rows:
            r.setdefault("end", r["line"]); r.setdefault("depth", 0); r.setdefault("when", "")
        if i < MAX_ENTRIES:
            short = re.sub(r"^https?://", "", url)
            functions.append(dict(name=f"{n:,} · {method} {short[:90]}", title=f"Entry {n:,}: {method} {short[:120]}",
                                  signature=f"{method} {url[:400]}   ·   Entry {n:,} (index {i}): " + rows[min(1, len(rows) - 1)]["body"],
                                  line=start, end=end, rows=rows))
    for f in functions:
        f.update(usr=None, calls=[], events=[], summary=None, role=[], purpose=None, owner=None, fieldRefs=[], params=[])
    issues = [] if len(entries) <= MAX_ENTRIES else [f"Only the first {MAX_ENTRIES:,} entries have their own section."]
    if total[0] > MAX_TOTAL:
        issues.append("This recording is very large: later answers are listed but not shown.")
    return dict(base, code=code, functions=functions, issues=issues)


if __name__ == "__main__":
    limit_memory(MEMORY)
    try:
        report = json.dumps(analyze(Path(sys.argv[1])))
    except MemoryError:
        sys.exit("This recording needs too much memory to read. Try a smaller one.")
    sys.stdout.write(report)
