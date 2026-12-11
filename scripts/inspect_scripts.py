import re, sys
sys.stdout.reconfigure(encoding="utf-8")
for fn in ["site/index.html", "data/pages/index.html", "data/pages/music.html"]:
    t = open(fn, encoding="utf-8").read()
    print("=====", fn, len(t))
    for m in re.finditer(r"<script[^>]*>", t):
        print(m.group(0)[:400])
    print("-- links")
    for m in re.finditer(r"<link[^>]*>", t):
        print(m.group(0)[:300])
    print("-- body start")
    bi = t.find("<body")
    print(t[bi:bi+800])
    print("-- root start")
    ri = t.find('id="root"')
    print(t[ri-100:ri+500])
print("==== js.bin head")
b = open("site/scripts/js.bin", "rb").read(2000)
print(b[:1500].decode("utf-8", "replace"))
