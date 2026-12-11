import json
import re
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")

IDS = {
    "ploho": "VpVXFUzXQZY",
    "banks": "fL2otRCPCLQ",
    "higuchi": "jFG959VoT5g",
    "mili_song": "N1-DC0Pwcqw",
    "mili_video": "KawV_oK6lIc",
    "monkey_song": "M6-vUDih4iA",
    "monkey_video": "OEePhdVLEh8",
    "kuraki": "L2rlJu6t788",
    "starset_song": "iImwzIiL33Q",
    "starset_video": "pggN6f4h4So",
}

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "http://127.0.0.1:8787/",
})
S.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
S.cookies.set("SOCS", "CAI", domain=".youtube.com")

for name, vid in IDS.items():
    print("###", name, vid)
    try:
        r = S.get(f"https://www.youtube.com/embed/{vid}?autoplay=1&rel=0", timeout=40)
        t = r.text
        m = re.search(r"var ytInitialPlayerResponse = (\{.*?\});(?:var|</script>)", t, re.S)
        if not m:
            m = re.search(r'"ytInitialPlayerResponse":(\{.*?\}),"ytInitialData"', t, re.S)
        status = detail = dur = author = None
        if m:
            try:
                pr = json.loads(m.group(1))
                status = (pr.get("playabilityStatus") or {}).get("status")
                detail = (pr.get("playabilityStatus") or {}).get("reason")
                vd = pr.get("videoDetails") or {}
                dur = vd.get("lengthSeconds")
                author = vd.get("author")
            except Exception as exc:
                print("  parse err", exc)
        print("  http", r.status_code, "len", len(t), "status", status, "reason", detail, "dur", dur, "author", author)
    except Exception as exc:
        print("  embed err", exc)

    for kind in ("maxresdefault", "hqdefault"):
        try:
            ir = S.get(f"https://i.ytimg.com/vi/{vid}/{kind}.jpg", timeout=30)
            print("  thumb", kind, ir.status_code, len(ir.content), ir.headers.get("content-type"))
        except Exception as exc:
            print("  thumb err", exc)
    time.sleep(0.3)
