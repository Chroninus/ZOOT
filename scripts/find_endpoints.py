import sys, re
sys.stdout.reconfigure(encoding="utf-8")
for fn in ["site/scripts/client.js", "site/scripts/umi.87fedd26.js"]:
    t = open(fn, encoding="utf-8").read()
    print("====", fn, len(t))
    for pat in [r'"([^"]*?/api/[^"]*?)"', r"'([^']*?/api/[^']*?)'", r'api/[a-zA-Z0-9_/\-]+']:
        found = sorted(set(re.findall(pat, t)))
        print("PAT", pat, len(found))
        for x in found[:100]:
            print(x)
    for kw in ["__REQUEST_HOST__", "songs", "album", "coverUrl", "sourceUrl", "lyricUrl"]:
        print("KW", kw, t.count(kw))
