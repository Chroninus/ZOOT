import json
import sys

import requests

sys.stdout.reconfigure(encoding="utf-8")

QUERIES = [
    "Ploho When Your Soul Hurts",
    "BANKS With You Around",
    "Ai Higuchi When We Were the Most Beautiful",
    "Mili Grown-up's Paradise",
    "MONKEY MAJIK Running In The Dark",
    "Mai Kuraki Proof of being alive",
    "STARSET INFECTED",
]
TOKENS = ["CzET4vdadNUFQ5JU", "4zx46pyr9o8qZNRw", "wc8j_yBJd20zOmx0"]
S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
})

for token in TOKENS:
    r = S.get(
        "https://api.tidal.com/v1/search/tracks",
        params={"query": "STARSET INFECTED", "limit": 3, "countryCode": "US"},
        headers={"x-tidal-token": token},
        timeout=30,
    )
    print("TOKEN", token, r.status_code, r.text[:200].replace("\n", " "))
    if r.status_code == 200:
        break
