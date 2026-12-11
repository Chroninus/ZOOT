import re

h = open("web/music.html", encoding="utf-8").read()
ids = re.findall(r'data-album-slider-id="([^"]+)"', h)
print("cards", len(ids), ids[:12], ids[-5:])
print("alt5182", 'alt="卫戍协议' in h)
props = h[h.find("window.g_initialProps") :]
print("props ids first", re.findall(r'"cid": "(\d+)"', props)[:5])
