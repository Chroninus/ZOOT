import json
import re, os, sys

sys.stdout.reconfigure(encoding="utf-8")
os.makedirs("web", exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import media_lib as ml


def _asset_version() -> str:
    """Cache-bust local CSS/JS whenever one of the served assets changes."""
    paths = [
        "site/styles/umi.62693412.css",
        "site/styles/custom.css",
        "site/styles/native.css",
        "site/styles/nowplaying.css",
        "site/styles/shell.css",
        "site/scripts/umi.87fedd26.js",
        "site/scripts/custom.js",
        "site/scripts/native.js",
        "site/scripts/nowplaying.js",
        "site/scripts/shell.js",
    ]
    mtimes = [os.path.getmtime(p) for p in paths if os.path.exists(p)]
    return str(int(max(mtimes)) if mtimes else 1)


ASSET_VERSION = _asset_version()

# The archived pages carry a pre-rendered Redux state with the old Chinese
# artist label.  Normalise the artist arrays there too, so the site's own React
# views render the English name from their very first paint (no flash of
# Chinese) and no stray label can leak through attributes or tooltips.
ARTIST_KEYS = ("artists", "artistes", "album_artists")
ARTIST_ALIAS_RE = re.compile(r"塞壬唱片(?:\s*-\s*MSR|MSR)?")
ARTIST_JSON_RE = re.compile(r'("(?:%s)"\s*:\s*\[)([^\]]*)\]' % "|".join(ARTIST_KEYS))
ARTIST_NAME = "Monster Siren Records"


def normalize_artist_arrays(html: str) -> str:
    def replace(match):
        try:
            names = json.loads("[" + match.group(2) + "]")
        except Exception:
            names = None
        if not isinstance(names, list):
            body = ARTIST_ALIAS_RE.sub(ARTIST_NAME, match.group(2))
            return match.group(1) + body + "]"
        out = []
        changed = False
        for name in names:
            if isinstance(name, str):
                new = ARTIST_ALIAS_RE.sub(ARTIST_NAME, name)
                new = ml.display_artist(new)
                if new != name:
                    changed = True
                name = new
            out.append(name)
        if not changed:
            return match.group(0)
        return match.group(1) + json.dumps(out, ensure_ascii=False)[1:-1] + "]"

    return ARTIST_JSON_RE.sub(replace, html)


ROUTES = {
    "index": "data/pages/index.html",
    "music": "data/pages/music.html",
    "about": "data/pages/about.html",
    "contact": "data/pages/contact.html",
}


def transform(html: str) -> str:
    # Remove third-party runtime SDK / analytics scripts entirely.
    html = re.sub(r'<script[^>]*src="[^"]*(?:googletagmanager|hg_web_sdk|hg-account-web-sdk|sentry|sdk\.entry)[^"]*"[^>]*>\s*</script>', "", html)
    # Point the React bundle at our local copy before stripping other CDN scripts.
    html = re.sub(
        r'<script[^>]*src="[^"]*umi\.[a-f0-9]+\.js"[^>]*>\s*</script>',
        f'<script src="/scripts/umi.87fedd26.js?v={ASSET_VERSION}"></script>',
        html,
    )
    # Any other script coming from a CDN is not needed locally.
    html = re.sub(r'<script[^>]*src="https?://[^"]+"[^>]*>\s*</script>', "", html)
    html = re.sub(r'<script[^>]*src="//[^"]+"[^>]*>\s*</script>', "", html)
    # Local stylesheet.
    html = re.sub(
        r'<link[^>]*rel="stylesheet"[^>]*href="[^"]*umi\.[a-f0-9]+\.css"[^>]*>',
        f'<link rel="stylesheet" href="/styles/umi.62693412.css?v={ASSET_VERSION}">',
        html,
    )
    # Remove remote manifest / icon links (we keep the favicon below).
    html = re.sub(r'<link[^>]*rel="manifest"[^>]*>', "", html)
    html = re.sub(r'<link[^>]*rel="apple-touch-icon"[^>]*>', "", html)
    html = re.sub(
        r'<link[^>]*rel="shortcut icon"[^>]*>',
        '<link rel="icon" href="/images/favicon.ico">',
        html,
    )
    # Point the React bundle at our local copy.
    html = re.sub(
        r'<script[^>]*src="[^"]*umi\.[a-f0-9]+\.js"[^>]*>\s*</script>',
        f'<script src="/scripts/umi.87fedd26.js?v={ASSET_VERSION}"></script>',
        html,
    )
    # Local fonts inside react-helmet style blocks.
    html = html.replace("https://web.hycdn.cn/siren/site/fonts/", "/images/fonts/")
    # React re-creates the font faces from window.g_initialProps where the URLs
    # are JSON-escaped (\u002F instead of /).
    html = html.replace(
        r"https:\u002F\u002Fweb.hycdn.cn\u002Fsiren\u002Fsite\u002Ffonts\u002F",
        "/images/fonts/",
    )
    # Cover art is hotlink-protected; route it through the local cache proxy.
    def localize(m):
        from urllib.parse import quote
        return "/media/cover?u=" + quote(m.group(0), safe="")
    html = re.sub(r'https://web\.hycdn\.cn/siren/pic/[^"\'\\\s<>]+', localize, html)

    # Same treatment for JSON-escaped artwork URLs in the initial props.
    def localize_escaped(m):
        from urllib.parse import quote
        raw = m.group(0).replace(r"\u002F", "/")
        return "/media/cover?u=" + quote(raw, safe="")
    html = re.sub(
        r'https:\\u002F\\u002Fweb\.hycdn\.cn\\u002Fsiren\\u002Fpic\\u002F[^"\s<>]+',
        localize_escaped,
        html,
    )
    # English artist name everywhere, including the embedded initial state.
    html = normalize_artist_arrays(html)
    # Inject our stylesheet + helper script.
    # Neutralise the remote analytics SDK before the bundle asks for it.
    html = html.replace(
        "</head>",
        '<script>/* Local analytics stub: keep the site fully offline. */'
        '(function(){'
        'function chain(){var f=function(){return p};'
        'var p=new Proxy(f,{get:function(t,k){if(k==="then")return undefined;return p},'
        'apply:function(){return p},construct:function(){return p}});return p}'
        'var sdk={meta:{copyright:"",ICP:"",NCL:"",address:"",telephone:""},'
        'assets:{MONSTER_SIREN:{copyright:""}},'
        'User:{getUserInfo:function(){return Promise.resolve({result:null,msg:""})},'
        'login:function(){return Promise.resolve({result:null,msg:""})},'
        'logout:function(){return Promise.resolve({result:null,msg:""})}},'
        'Share:{setShareInfo:function(){return Promise.resolve()}},'
        'Analytics:function(){return chain()},Event:function(){return chain()}};'
        'window.HG_SDK=sdk;})();</script>\n'
        '<script>/* Preloader safety: never let one broken decoration block the site. */'
        '(function(){var N=window.Image;function P(){var i=new N();'
        'i.addEventListener("error",function(){console.warn("[local] missing image",i.src);'
        'if(i.onload){try{i.onload({target:i})}catch(e){}}});return i}'
        'P.prototype=N.prototype;window.Image=P;})();</script>\n'
        f'<link rel="stylesheet" href="/styles/custom.css?v={ASSET_VERSION}">\n'
        f'<link rel="stylesheet" href="/styles/native.css?v={ASSET_VERSION}">\n</head>',
    )
    html = html.replace(
        "</body>",
        f'<script src="/scripts/custom.js?v={ASSET_VERSION}" defer></script>\n'
        f'<script src="/scripts/native.js?v={ASSET_VERSION}" defer></script>\n</body>',
    )
    return html


for name, path in ROUTES.items():
    t = open(path, encoding="utf-8").read()
    out = transform(t)
    open(f"web/{name}.html", "w", encoding="utf-8").write(out)
    print(name, len(t), "->", len(out))

# Map the odd .bin font files to the URLs the site expects.
os.makedirs("site/images/fonts", exist_ok=True)
FONT_MAP = {
    "SourceHanSansCN-Regular": "siren_site_fonts_SourceHanSansCN-Regular",
    "SourceHanSansCN-Bold": "siren_site_fonts_SourceHanSansCN-Bold",
}
for face, base in FONT_MAP.items():
    for ext in ("eot", "ttf", "woff"):
        src = f"site/images/{base}.{ext}.bin"
        dst = f"site/images/fonts/{face}.{ext}"
        if os.path.exists(src):
            open(dst, "wb").write(open(src, "rb").read())

# Favicon (not present in the archive) - fetch from the live site once.
if not os.path.exists("site/images/favicon.ico"):
    try:
        import urllib.request
        req = urllib.request.Request("https://web.hycdn.cn/siren/site/favicon.ico", headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=30).read()
        open("site/images/favicon.ico", "wb").write(data)
        print("favicon", len(data))
    except Exception as e:
        print("favicon failed", e)
