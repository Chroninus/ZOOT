import sys, re, json
sys.stdout.reconfigure(encoding="utf-8")


def extract_object(text, start):
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


t = open("data/pages/music.html", encoding="utf-8").read()
idx = t.find("window.g_initialProps")
start = t.find("{", idx)
raw = extract_object(t, start)
print("raw len", len(raw) if raw else None)
clean = re.sub(r"\bundefined\b", "null", raw)
st = json.loads(clean)
open("data/music_initial_props.json", "w", encoding="utf-8").write(json.dumps(st, ensure_ascii=False, indent=2))
print("keys", list(st.keys()))
for k, v in st.items():
    if isinstance(v, dict):
        print(k, "dict keys", list(v.keys()))
        for kk, vv in v.items():
            if isinstance(vv, (list, dict)):
                print("  ", kk, type(vv).__name__, len(vv))
            else:
                print("  ", kk, repr(vv)[:120])
    elif isinstance(v, list):
        print(k, "list", len(v))
    else:
        print(k, repr(v)[:200])

js = json.dumps(st, ensure_ascii=False)
for kw in ["albumList", "albums", "coverUrl", "cid", "music", "songs"]:
    print("KW", kw, js.count(kw))

count = 0
def walk(o, path=""):
    global count
    if count > 12:
        return
    if isinstance(o, dict):
        if "coverUrl" in o or ("cid" in o and "name" in o):
            print("OBJ", path, json.dumps(o, ensure_ascii=False)[:500])
            count += 1
        for k, v in o.items():
            walk(v, path + "/" + k)
    elif isinstance(o, list):
        for i, v in enumerate(o[:3]):
            walk(v, path + f"[{i}]")
walk(st)
