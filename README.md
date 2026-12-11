# Monster Siren Local

A local, offline-capable mirror of <https://monster-siren.hypergryph.com/> with a
built-in downloader for **FLAC 24-bit** tracks and album/playlist ZIPs.

The site itself is the original React bundle and stylesheet, served locally, so
the layout, typography, animations and artwork match the official site. A small
`custom.js` / `custom.css` layer adds the download UI, an English UI translation
and a docked now-playing column without changing the original pages.

The seven Monster Siren Records releases that exist only on NetEase are folded
into the **Music** grid as ordinary albums, with NetEase metadata and artwork.
They stream as audio only; no video player is embedded and no FLAC download is
offered for them.

## Requirements

- Windows 11 (or Windows 10 with the **WebView2 runtime** installed)
- Python 3.10 or newer (3.12 recommended)
- Python packages:

  ```powershell
  pip install -r requirements.txt
  ```

  This includes `yt-dlp`, which is only used to fetch the official audio for the
  seven streaming-catalogue singles when they are not already cached, and
  `cutlet` + `unidic-lite`, used to romanise Japanese lyrics. Without the
  romaniser, Japanese lyric lines are simply shown as written.
- `ffmpeg` + `ffprobe` for FLAC transcoding. The app looks in this order:
  1. `FFMPEG_PATH`
  2. `tools\ffmpeg\bin\ffmpeg.exe` inside this folder
  3. `D:\Softwares\FFmpeg\bin\ffmpeg.exe` / `C:\ffmpeg\bin\ffmpeg.exe`
  4. `PATH`

  Without ffmpeg, browsing, playback and the seven singles still work, but FLAC
  downloads fail.

## Run as a desktop app

Double-click **`Monster Siren.lnk`** or **`MonsterSiren.pyw`**.

The app starts the local mirror and opens it in a native, **borderless**
WebView2 window. There is no console window and no browser chrome:

- Drag the slim title bar at the top to move the window.
- Drag any window edge or corner to resize it.
- Use the title-bar buttons to minimize, maximize/restore, or close.
- Closing the window stops the local server as well.
- Downloads open a native **Save As** dialog (default folder: Downloads).
- Transcoding runs hidden, so no console window appears while a download is
  prepared.

If the shortcut is missing or the project is moved, recreate it with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\make_shortcut.ps1
# optional desktop copy:
powershell -ExecutionPolicy Bypass -File scripts\make_shortcut.ps1 -Desktop
```

The launcher uses port `8787` when free and otherwise picks the next free port;
this is internal only. Logs are written to `data\native.log`.

For debugging with a console, run `python native.py`. Set
`MONSTER_SIREN_DEBUG=1` to enable WebView2 developer tools.

## Run in a browser (optional)

```powershell
cd "D:\A9GameDatacn\ZOOT"
.venv\Scripts\python.exe app.py
```

Then open <http://127.0.0.1:8787>.

## Sharing the app with another PC

Build a portable folder and ZIP:

```powershell
# metadata, covers and the seven singles' cached audio; no regenerable FLAC/ZIP caches
powershell -ExecutionPolicy Bypass -File scripts\package.ps1

# also include cache\audio (browser playback cache, ~700 MB)
powershell -ExecutionPolicy Bypass -File scripts\package.ps1 -IncludePlaybackCache
```

The result is `dist\MonsterSiren-win64.zip`. On the target PC:

1. Extract the ZIP.
2. Install Python 3.10+ from <https://www.python.org/downloads/> and tick
   **Add python.exe to PATH**.
3. Right-click **`Install.ps1`** → **Run with PowerShell**, or run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File Install.ps1
   ```

`Install.ps1` installs the Python packages, checks for WebView2 and ffmpeg,
creates a Desktop shortcut and launches the app. Use
`Install.ps1 -NoLaunch -NoDesktopShortcut` for a silent setup. The package
deliberately excludes the WebView2 profile (`data\webview*`) and the generated
`cache\tagged`, `cache\zips` and `cache\covers` folders; they are recreated on
demand.

The seven singles' audio is already in `cache\nea`, so they play immediately
without a network fetch. If that folder is removed, their audio is re-extracted
with `yt-dlp` on first play.

## Downloading

There are five entry points:

1. **Nav → Download** opens the searchable archive panel (albums and tracks).
2. **Album detail → Download album** packs the whole album.
3. **Player playlist header → Download** downloads the current track.
4. **Playlist row → download icon** (shown on hover) downloads that track.
5. **Now-playing column → download icon** downloads the track that is
   currently selected, even after leaving the player page.

The player header button and row icons follow the currently visible song, and the
album button follows the visible album even after using the site's Back button or
browser Back/Forward. The album button is removed as soon as the detail panel
closes, and navigating away closes the download panel.

The now-playing column is a fixed, full-height dock on the left. It is an
external overlay: the site keeps its own full-width layout underneath and is
never re-flowed or compressed. It is hidden while the site's full player page is
on screen and slides back in when you leave that page. It shows the cover, title
and artist, a seekable progress bar, previous / play-pause / next controls and
the FLAC download button. Below those, **Lyrics** and **Tracks** are two tabs in
the same space: the synced lyric sheet (active line highlighted and auto-centred
while you listen, with scrolling paused briefly if you read ahead) and the
current album's track list for direct selection. Choosing a row plays it in
place without opening the player page; choosing the row that is already playing
resumes it rather than restarting it. The cover/title opens the full player.

Album **PLAY** starts the first track immediately. The stock site only selected
the track and left it paused; the app now raises the player's play intent before
the album switches songs, so playback begins as soon as the audio source is
ready. Pressing PLAY while that same album is already selected resumes the
paused track instead of pausing it again.

All official audio downloads are **FLAC 24-bit / 48 kHz**, losslessly encoded
from the official 24-bit WAV sources. Album ZIPs contain:

```
NN - Track title.flac   (FLAC 24-bit + embedded tags, cover, lyrics)
NN - Track title.lrc    (merged official + NetEase lyrics)
album.json              (album/song metadata and both sets of IDs)
cover.jpg               (normalized album cover)
playlist.m3u8
README.txt
```

Browser playback still uses cached 320 kbps MP3 (`cache/audio/*.mp3`) to keep
streaming light; downloads never use MP3.

Metadata, covers and lyrics are enriched from NetEase Music artist
[`32540734`](https://music.163.com/#/artist?id=32540734) (Monster Siren Records).
Official Monster Siren IDs remain in the tags (`MONSTER_SIREN_CID`,
`MONSTER_SIREN_ALBUM_CID`) alongside `NETEASE_SONG_ID` / `NETEASE_ALBUM_ID`.
The old embedded artist label (`塞壬唱片-MSR`) is normalised to **Monster Siren
Records** in the API responses, the UI, the tags of new downloads and in cached
FLACs that are re-tagged automatically.

## Streaming-catalogue singles

Seven image songs were released through NetEase and other streaming services but
never appeared on <https://monster-siren.hypergryph.com>. They are served from
NetEase metadata (`https://music.163.com/#/artist/album?id=32540734`) and appear
as normal album cards in the Music grid, mixed into the release-date order:

| Album | NetEase album |
| --- | --- |
| Когда душе твоей больно — Ploho | `405374207` |
| With You Around — BANKS | `372489965` |
| When We Were the Most Beautiful — Ai Higuchi | `287883202` |
| Grown-up's Paradise — Mili | `193147057` |
| Running In The Dark — MONKEY MAJIK | `153340389` |
| Proof of being alive — Mai Kuraki | `135110867` |
| INFECTED — STARSET | `126550370` |

Behaviour:

- Each one is a one-track album with its NetEase cover and `nea-` IDs, so the
  normal album detail, PLAY, playlist and now-playing flows apply.
- Album header artists merge the track artist with **Monster Siren Records**;
  song rows keep the per-track artists, romanised, with no CJK names.
- Non-English album and song titles are shown as
  `Translated name [Original Name]`; English titles are unchanged.
- Playback is **audio only**. The app resolves the official upload's audio track
  with `yt-dlp`, caches it as a plain audio file in `cache\nea`, and streams it
  from `/media/nea/<cid>.mp3` with HTTP Range support. No `<iframe>` or `<video>`
  element is created.
- Lyrics come from NetEase's timed lyric API, so the player's normal lyric panel
  works for all seven. Credit rows (`作词 : ...`) are dropped, Japanese lines are
  shown in romaji (via `cutlet`, with `pykakasi` as a fallback), and the NetEase
  Chinese translation is only shown under Chinese originals, never under English,
  Japanese or Russian lines. The fetched documents are cached in
  `cache\nea\lyrics`.
- There is **no local FLAC download** for these seven. The album download button
  is removed and the now-playing FLAC control is hidden. The audio cache exists
  only for streaming and seeking.

Every lyric view uses the same display policy, including the official site's
own LRC files: credit rows are removed, the first letter of each line is
capitalised, Japanese lines are romanised, and a Chinese translation is only
shown under a Chinese original — never under English, Japanese or Russian
lines.

Two of the seven (`Grown-up's Paradise`, `Proof of being alive`) are cached as
320 kbps NetEase CDN MP3s; the rest are the official YouTube uploads' audio
(128 kbps AAC). Rebuild the catalogue with:

```powershell
python scripts\build_exclusives_album.py
```

**UnblockNeteaseMusic was evaluated and rejected.** Re-tested with 0.28.0, it
returned real NetEase CDN 320 kbps MP3s for `Grown-up's Paradise` and
`Proof of being alive` (both already cached here), a 30-second SoundCloud
preview for `With You Around`, and for the other four the same YouTube audio
this app fetches directly (via its own `yt-dlp` source, 128 kbps AAC, and a
165 s edit instead of the 255 s `When Your Soul Hurts`). It rewrites song URLs
only, so artist pages and covers are unaffected, it spawns `yt-dlp` per match,
and it refuses to start if a source list is unavailable. It is not bundled or
required.

## Data layout

- `site/` – original site archive (bundle, styles, images, fonts) plus the
  local `custom.js` / `custom.css` additions and the native `native.js` /
  `native.css` window chrome.
- `native.py` – borderless WebView2 shell; `MonsterSiren.pyw` is the
  console-free entry point and `Monster Siren.lnk` the generated shortcut.
- `nea_stream.py` – NetEase singles: metadata payloads and the audio cache.
- `web/` – generated SSR shells served by FastAPI (`python scripts\build_web.py`
  rebuilds them from `data/pages/`).
- `data/` – cached API responses, NetEase mapping (`nea_mapping.json`), album
  details, the singles catalogue (`exclusives_album.json`), `native.log` and the
  persistent WebView2 profile (`data/webview/`).
- `cache/audio/` – MP3 previews and FLAC masters.
- `cache/tagged/` – tagged FLACs ready for download.
- `cache/zips/` – prepared album ZIPs.
- `cache/covers/` – cached official cover art.
- `cache/nea/` – audio for the seven streaming-catalogue singles.
- `cache/exclusives/` – their NetEase cover art.
- `dist/` – output of `scripts\package.ps1` (not needed to run the app).

First-time album/track downloads need transcoding and can take a few seconds
per track; the results are cached, so subsequent downloads are instant. Signed
CDN URLs expire, and the downloader refreshes them automatically when needed.

## Font and asset cache notes

The original site ships tiny per-page subsets of Source Han Sans that contain
only the glyphs used by its Chinese UI. Because the English translation uses
Latin text, `site/styles/umi.62693412.css` lists the full local `Sans-Bold` /
`Sans-Regular` faces first, with `Microsoft YaHei` as the final fallback, so
translated labels render in one consistent face instead of mixing subset glyphs
with the browser's default serif.

Those bundled subsets also carry only a few dozen Cyrillic glyphs, so Russian
titles used to mix the subset face with the browser's fallback mid-word.
`site/styles/custom.css` adds later `@font-face` rules for the same two
families with a `unicode-range` covering Cyrillic only, sourced from the local
`Segoe UI` face. Russian text therefore renders in one consistent face while
Latin and CJK keep the original bundled fonts.

`scripts/build_web.py` stamps the local CSS and JS URLs with a build-time `?v=`
value, so WebView2 never keeps an old `custom.css` / `custom.js` after an
update. Re-run it after editing anything under `site/styles` or `site/scripts`,
then restart the app.

## Notes

- Four official albums are not present on NetEase (`A Toda Vela`,
  `冉冉升起，直播新星`, `8-bit弹雨与断罪之拳`, `Operation Pine Soot`); those fall back to
  official metadata.
- Deep links such as <http://127.0.0.1:8787/music/461108> and
  <http://127.0.0.1:8787/music/nea-3373534451> are bootstrapped with the correct
  player state so the now-playing column renders immediately. (The full player
  page is not rendered on a direct load; this is pre-existing behaviour for
  official tracks too.)
- `/service-worker.js` and `/manifest.json` are local no-ops to keep the
  console clean. Third-party analytics is stubbed out.

## ZOOT (Zeroth Order Oil Tank)

**ZOOT (Zeroth Order Oil Tank)** is a local-only viewer for an installed
Bilibili/CN **Arknights** client (both **Windows PC** and **Android APK / `assets\AB\Android`**),
with a built-in **emulator-free Android APK Hot-Update engine**. It reads Unity
bundles directly from the game/APK folder, supports on-demand CDN bundle fetching
from `ak.hycdn.cn`, and layers operator, skill, skin, event and story CG metadata
from the community game-data mirrors over them.

- Desktop app: double-click `ZOOT.pyw` or `ZOOT.bat` (`ArknightsAssets.pyw` still
  works), or run `.venv\Scripts\python.exe arknights_native.py`. Browser-only:
  `.venv\Scripts\python.exe arknights_app.py`, then open <http://127.0.0.1:8791>.
- Accepted client paths (`arknights_config.json` / `ARKNIGHTS_DIR` / Setup banner):
  1. Persistent Android AB folder (`D:\A9GameDatacn\Arknights_Android\assets\AB\Android`)
  2. Unpacked Android APK root (`D:\A9GameDatacn\Arknights_Android`) or `.apk` file path
  3. Windows PC client root (`...\Arknights`)
- **Emulator-free Android APK Hot-Update** (`HotUpdate.bat` / `arknights_hotupdate.py`
  or the **Hot Update** button in ZOOT's top bar):
  - Automatically picks the newest `*.apk` placed in `D:\A9GameDatacn\` and merges
    updates incrementally into `D:\A9GameDatacn\Arknights_Android\assets\AB\Android`
    so existing bundles are always reused across updates without typing `--apk` or `--out`.
  ```powershell
  # Inspect APK channel, live resVersion, and missing download sizes per profile
  .\HotUpdate.bat status

  # Sync specific profiles without an Android emulator (ui_icons, gamedata, essential, art, cg, music, spine, zoot, full)
  .\HotUpdate.bat sync --profile ui_icons
  .\HotUpdate.bat sync --profile zoot --clean-stale

  # Fetch specific bundle(s) by name/substring
  .\HotUpdate.bat fetch char_003_kalts
  ```
  When **On-Demand Auto-Fetch** is enabled in ZOOT, any operator splash art, skin,
  individual event CG (`avg/images`), or in-game BGM track (`audio/sound_beta_2/music`)
  not yet present in `assets\AB\Android` is downloaded and extracted automatically
  on first view/playback.
- Tabs: **Operators / Scaling** (skills, level matrices, talents, modules, lore,
  with promoted E2/E1 portraits), **Artwork** (skins, event CGs and original
  illustrations), **Music** (all 600+ event-grouped tracks extracted from the game
  and converted to FLAC), and **Events / Patches** (timeline plus release patch
  operator lists).
- Cached data lives under `cache/arknights/`: `gamedata/` (CN tables plus an
  English overlay), `hotupdate/` (cached CDN version & `hot_update_list`),
  `art/thumbs` and `art/full` (WebP thumbs and PNGs), `art/cg/` (event CG renders
  and thumbs), `art/cg_index.json`, and `music/` (FLAC output).
- Logs are written to `data/arknights_native.log`.


