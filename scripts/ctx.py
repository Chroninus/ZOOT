import sys
sys.stdout.reconfigure(encoding="utf-8")
for fn in ["site/scripts/client.js", "site/scripts/umi.87fedd26.js"]:
    t = open(fn, encoding="utf-8").read()
    for kw in ["api/album/", "api/albums", "albumList", "getAlbum", "/album/"]:
        positions = []
        start = 0
        while True:
            i = t.find(kw, start)
            if i < 0:
                break
            positions.append(i)
            start = i + 1
        print("FILE", fn, "KW", kw, positions[:20])
        for i in positions[:3]:
            print("---", t[max(0, i - 700):i + 700].replace("\n", " "))
