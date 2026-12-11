import sys, re
sys.stdout.reconfigure(encoding="utf-8")
t = open("data/pages/music.html", encoding="utf-8").read()
print("len", len(t))
for kw in ["pageMusic", "albumSlider", "album___", "cover", "__INITIAL", "g_initialProps", "api/", 'src="']:
    print("KW", kw, "count", t.count(kw))
print(t[:3000])
print("\n=== scripts ===")
for m in re.finditer(r"<script[^>]*>(.*?)</script>", t, re.S):
    body = m.group(1)
    print("SCRIPT", len(body), body[:300].replace("\n", " "))
print("\n=== styles ===")
for m in re.finditer(r"<link[^>]*>", t):
    print(m.group(0)[:300])
