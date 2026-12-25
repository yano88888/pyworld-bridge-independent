"""Context completion for explicit PyWorld Script API names and option keys."""
import re
from build_api_reference import OPERATIONS
API_OPTIONS = {}
for row in OPERATIONS.splitlines():
    name, args, *_ = row.split("|")
    API_OPTIONS[name] = tuple(part.split(":", 1)[0].strip() for part in args.split(";")) if args != "なし" else ()
NAME_PREFIX = re.compile(r"""\bscript_api\s*\(\s*(['"])([\w.]*)$""")
OPTIONS_HEAD = re.compile(r"""\bscript_api\s*\(\s*(['"])([\w.]+)\1\s*,\s*(?:options\s*=\s*)?\{""")
KEY_PREFIX = re.compile(r"""\s*(?:(['"])([A-Za-z_0-9]*)|([A-Za-z_0-9]*))$""")

def completion(before, after):
    if name := NAME_PREFIX.search(before):
        value = name[2]
        count = len(re.match(r"[\w.]*", after)[0])
        return len(value), count, sorted(key for key in API_OPTIONS if key.startswith(value) and key != value)
    starts = list(OPTIONS_HEAD.finditer(before))
    if not starts:
        return None
    head = starts[-1]
    if head[2] not in API_OPTIONS:
        return None
    tail = before[head.end():]
    depth = []
    quote = None
    escaped = False
    begin = 0
    used = set()
    for i, c in enumerate(tail):
        if quote:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c in "([{":
            depth.append(")]}"["([{".index(c)])
        elif c in ")]}":
            if not depth or depth.pop() != c:
                return None
        elif c == "," and not depth:
            if found := re.match(r"""\s*(['"])([a-z_]+)\1\s*:""", tail[begin:i]):
                used.add(found[2])
            begin = i + 1
        elif c == "#":
            return None
    if depth:
        return None
    key = KEY_PREFIX.fullmatch(tail[begin:])
    if not key:
        return None
    delimiter = key[1] or '"'
    prefix = key[2] if key[1] else key[3]
    if re.match(r"[\w]*['\"]?\s*:", after):
        extra = len(re.match(r"[\w]*['\"]?[ \t]*:[ \t]*",after)[0])
    else:
        extra = len(re.match(r"[\w]*['\"]?",after)[0])
    options = [f"{delimiter}{name}{delimiter}: " for name in API_OPTIONS[head[2]]
               if name.startswith(prefix) and name not in used]
    return len(prefix) + bool(key[1]), extra, options
