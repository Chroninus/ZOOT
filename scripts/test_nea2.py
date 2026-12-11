import json, re, sys, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Referer": "https://music.163.com/", "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}

def get(u, headers=None):
    h=dict(UA); h.update(headers or {})
    req=urllib.request.Request(u, headers=h)
    return urllib.request.urlopen(req, timeout=30)

for u in ["https://music.163.com/album?id=407449780",
          "https://music.163.com/artist/album?id=32540734",
          "https://music.163.com/api/v1/album/407449780",
          "https://interface.music.163.com/api/album/407449780",
          "https://music.163.com/api/artist/albums/32540734?limit=100&offset=0"]:
    try:
        r=get(u)
        data=r.read()
        print("URL",u,"STATUS",r.status,"LEN",len(data), "FINAL", r.geturl())
        text=data.decode("utf-8","replace")
        print(text[:600].replace("\n"," "))
        if "__INITIAL_STATE__" in text:
            m=re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});\s*</script>", text, re.S)
            print("INITIAL_STATE found", bool(m), len(m.group(1)) if m else 0)
            if m:
                st=json.loads(m.group(1))
                open("data/nea_state_album.json","w",encoding="utf-8").write(json.dumps(st,ensure_ascii=False,indent=2))
                print("keys",list(st.keys())[:30])
    except Exception as e:
        print("URL",u,"ERR",repr(e))
    print("---")
