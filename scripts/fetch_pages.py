import sys, urllib.request, os
sys.stdout.reconfigure(encoding="utf-8")
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
os.makedirs("data/pages",exist_ok=True)
for name,path in [("music","/music"),("about","/about"),("contact","/contact"),("index","/")]:
    try:
        req=urllib.request.Request("https://monster-siren.hypergryph.com"+path,headers=UA)
        r=urllib.request.urlopen(req,timeout=30)
        data=r.read()
        open(f"data/pages/{name}.html","wb").write(data)
        print(name,r.status,len(data))
    except Exception as e:
        print(name,"ERR",repr(e))
