import json, sys, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Referer": "https://music.163.com/", "Accept": "application/json, text/plain, */*"}

def get(u, headers=None, method="GET"):
    h=dict(UA); h.update(headers or {})
    req=urllib.request.Request(u, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=30)

album_id=407449780
r=get(f"https://interface.music.163.com/api/album/{album_id}")
obj=json.loads(r.read().decode())
open("data/nea_album_407449780.json","w",encoding="utf-8").write(json.dumps(obj,ensure_ascii=False,indent=2))
album=obj["album"]
print("album",album.get("name"),"songs",len(album.get("songs",[])),"desc",album.get("description","")[:100])
for s in album.get("songs",[]):
    print("SONG",s.get("id"),s.get("name"),"fee",s.get("fee"),"dt",s.get("dt"),"mp3Url",s.get("mp3Url"),"h",s.get("h"),"l",s.get("l"))
    break

song=album["songs"][0]
sid=song["id"]
for u in [f"https://music.163.com/song/media/outer/url?id={sid}.mp3",
          f"https://music.163.com/song/media/outer/url?id={sid}",
          song.get("mp3Url")]:
    if not u: continue
    try:
        req=urllib.request.Request(u, headers=UA, method="GET")
        # range to avoid download
        req.add_header("Range","bytes=0-1023")
        rr=urllib.request.urlopen(req, timeout=30)
        data=rr.read(1024)
        print("URL",u,"STATUS",rr.status,"FINAL",rr.geturl(),"LEN",len(data),"TYPE",rr.headers.get("Content-Type"),"CL",rr.headers.get("Content-Length"))
        print(data[:20])
    except Exception as e:
        print("URL",u,"ERR",repr(e))
