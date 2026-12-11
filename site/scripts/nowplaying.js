/* Standalone now-playing window. It mirrors the site's player through a
   BroadcastChannel (localStorage is the fallback) and sends control requests
   back to the main window. Audio itself keeps playing in the main window. */
(function () {
  'use strict';

  if (window.__msNowPlayingWindow) return;
  window.__msNowPlayingWindow = true;

  // In the unified window this view is an iframe panel. Its title bar and OS
  // buttons are supplied once by shell.js, so the panel keeps only its own
  // content and the "NOW PLAYING" label lives in the shared top bar.
  var embedded =
    /[?&]embedded=1/.test(location.search) || !!window.__msEmbeddedPanel;
  if (embedded) document.documentElement.classList.add('ms-np-embedded');

  var ICON_DL =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M4 20h16"/></svg>';
  var ICON_PLAY =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 20V4l14 8z"/></svg>';
  var ICON_PAUSE =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4h3v16H8z"/><path d="M14 4h3v16h-3z"/></svg>';
  var ICON_PREV =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4v16"/><path d="M20 5v14L9 12z"/></svg>';
  var ICON_NEXT =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 4v16"/><path d="M4 5v14l11-7z"/></svg>';
  var ICON_PIN =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4v2.3M3 4h6l-1 2 1.4 1.5H2.6L4 6 3 4zM6 7.5V11"/></svg>';
  var ICON_PINNED =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4v2.3M3 4h6l-1 2 1.4 1.5H2.6L4 6 3 4zM6 7.5V11"/><circle cx="6" cy="6" r="5.2"/></svg>';
  var ICON_EXPAND =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="1.4" y="2.2" width="5.4" height="7.6" rx="0.6"/><path d="M8.6 3.4l2 2.6-2 2.6"/></svg>';
  var ICON_COLLAPSE =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="1.4" y="2.2" width="5.4" height="7.6" rx="0.6"/><path d="M10.6 3.4L8.6 6l2 2.6"/></svg>';
  var ICON_CLOSE =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.7 2.7l6.6 6.6M9.3 2.7l-6.6 6.6"/></svg>';
  var ICON_EDIT =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M7.6 2.4l2 2-5.3 5.3H2.3V7.7zM6.9 3.1l2 2"/></svg>';
  var ICON_VOLUME =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z"/><path d="M16.5 9.2a4 4 0 0 1 0 5.6"/></svg>';
  var ICON_VOLUME_OFF =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z"/><path d="M17 9l5 6M22 9l-5 6"/></svg>';

  var CHANNEL = 'monster-siren-nowplaying';
  var STATE_KEY = 'ms-np-state';
  var COMMAND_KEY = 'ms-np-command';

  var player = {
    cid: '',
    albumCid: '',
    title: '',
    artist: '',
    cover: '',
    now: 0,
    max: 0,
    playing: false,
    volume: 1,
    muted: false
  };

  var channel = null;
  var parts = null;
  var pinButton = null;
  var siteButton = null;
  var tab = 'lyrics';

  var titleCid = '';
  var titleInfo = null;
  var titleEditing = false;
  var titleEditingCid = '';
  var titleEditorClose = null;

  var lyricCid = '';
  var lyricRows = [];
  var lyricActive = null;
  var lyricToken = 0;
  var lyricManualUntil = 0;

  var renderedAlbum = '';
  var playlistRows = {};
  var playlistCurrent = '';
  var albumToken = 0;

  try {
    var savedVolume = parseFloat(localStorage.getItem('ms-np-volume'));
    if (isFinite(savedVolume)) player.volume = Math.max(0, Math.min(1, savedVolume));
    player.muted = localStorage.getItem('ms-np-muted') === '1';
  } catch (e) {}

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function fmtTime(value) {
    var seconds = Math.max(0, Math.floor(Number(value) || 0));
    var m = Math.floor(seconds / 60);
    var s = seconds % 60;
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  function applyVolumeUi() {
    if (!parts || !parts.volumeFill) return;
    var vol = Math.max(0, Math.min(1, Number(player.volume) || 0));
    var pct = Math.round(vol * 100);
    var muted = !!player.muted || vol === 0;
    parts.volumeFill.style.width = (muted ? 0 : pct) + '%';
    parts.volumeText.textContent = muted ? 'MUTE' : pct + '%';
    var icon = muted ? ICON_VOLUME_OFF : ICON_VOLUME;
    var label = muted ? 'Unmute' : 'Mute';
    if (parts.mute.dataset.state !== String(muted)) {
      parts.mute.dataset.state = String(muted);
      parts.mute.innerHTML = icon;
      parts.mute.title = label;
      parts.mute.setAttribute('aria-label', label);
      parts.mute.classList.toggle('is-muted', muted);
    }
    parts.volumeTrack.setAttribute('aria-valuenow', String(pct));
  }

  /* The server owns the bracketed original title.  Only the prefix is ever
     editable here, so a rename can never rewrite the source name. */
  function titleUrl(cid) {
    return '/api/local/title/' + encodeURIComponent(cid);
  }

  function renderTitle() {
    if (!parts || !parts.titleText || titleEditing) return;
    var info = titleInfo && titleInfo.cid === player.cid ? titleInfo : null;
    var prefix = info ? info.prefix : (player.title || 'Nothing playing');
    var suffix = info ? info.suffix : '';
    if (parts.titleText.textContent !== prefix) parts.titleText.textContent = prefix;
    if (parts.titleSuffix.textContent !== suffix) parts.titleSuffix.textContent = suffix;
    parts.title.title = player.cid
      ? 'Click to edit song title (leave blank to reset)'
      : 'Nothing to edit';
    parts.titleEdit.style.display = player.cid ? '' : 'none';
  }

  function loadTitleInfo(cid, done) {
    if (!cid) return;
    if (titleCid === cid && titleInfo) {
      if (done) done();
      return;
    }
    titleCid = cid;
    fetch(titleUrl(cid), { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (info) {
        if (titleCid !== cid || !info) return;
        titleInfo = info;
        renderTitle();
        if (done) done();
      })
      .catch(function () {});
  }

  function startTitleEdit() {
    if (!player.cid || titleEditing) return;
    if (!titleInfo || titleInfo.cid !== player.cid) {
      loadTitleInfo(player.cid, startTitleEdit);
      return;
    }
    var editCid = titleInfo.cid;
    titleEditing = true;
    titleEditingCid = editCid;
    parts.title.classList.add('is-editing');
    parts.titleText.style.display = 'none';
    parts.titleEdit.style.display = 'none';

    var input = el('input', 'ms-np-title-input');
    input.type = 'text';
    input.value = titleInfo.prefix || '';
    input.maxLength = 160;
    input.setAttribute('aria-label', 'Edit song title');
    input.addEventListener('mousedown', stop);
    input.addEventListener('click', stop);
    parts.title.insertBefore(input, parts.titleSuffix);

    var done = false;
    var saving = false;
    function close() {
      if (done) return;
      done = true;
      if (input.parentNode) input.parentNode.removeChild(input);
      titleEditing = false;
      titleEditingCid = '';
      titleEditorClose = null;
      parts.title.classList.remove('is-editing');
      parts.titleText.style.display = '';
      renderTitle();
    }
    titleEditorClose = close;
    function save() {
      if (done || saving) return;
      saving = true;
      var value = input.value.trim();
      var cid = editCid;
      input.disabled = true;
      fetch(titleUrl(cid), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: value })
      })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (info) {
          if (info) {
            titleInfo = info;
            player.title = info.display;
            post({ type: 'title', cid: cid, title: info.display });
          }
          close();
        })
        .catch(close);
    }
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        stop(e);
        save();
      } else if (e.key === 'Escape') {
        stop(e);
        close();
      }
    });
    input.addEventListener('blur', save);
    input.focus();
    input.select();
  }

  function api() {
    return (window.pywebview && window.pywebview.api) || null;
  }

  function call(name) {
    var bridge = api();
    if (!bridge || typeof bridge[name] !== 'function') return null;
    try {
      return bridge[name]();
    } catch (e) {
      return null;
    }
  }

  function post(message) {
    var msg = Object.assign(
      {
        source: 'nowplaying',
        id: 'np-' + Date.now() + '-' + Math.random().toString(36).slice(2)
      },
      message
    );
    try {
      if (channel) channel.postMessage(msg);
    } catch (e) {}
    try {
      localStorage.setItem(COMMAND_KEY, JSON.stringify({ t: Date.now(), msg: msg }));
    } catch (e) {}
  }

  function command(action, value) {
    post({ type: 'command', action: action, value: value });
  }

  function handleMessage(message) {
    if (!message || message.source !== 'main' || message.type !== 'state') return;
    applyState(message.state || {});
  }

  function setupChannel() {
    if (typeof BroadcastChannel === 'function') {
      try {
        channel = new BroadcastChannel(CHANNEL);
        channel.onmessage = function (event) {
          handleMessage(event.data);
        };
      } catch (e) {
        channel = null;
      }
    }
    window.addEventListener('storage', function (event) {
      if (event.key !== STATE_KEY || !event.newValue) return;
      try {
        handleMessage(JSON.parse(event.newValue).msg);
      } catch (e) {}
    });
    // A background WebView can throttle BroadcastChannel delivery.  Re-read
    // the mirrored state as soon as this panel is focused again and ask the
    // main window for a fresh snapshot, so playback never looks "set back".
    function resync() {
      try {
        var raw = localStorage.getItem(STATE_KEY);
        if (raw) handleMessage(JSON.parse(raw).msg);
      } catch (e) {}
      post({ type: 'hello' });
    }
    window.addEventListener('focus', resync);
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) resync();
    });
    post({ type: 'hello' });
  }

  function applyState(next) {
    player.cid = String(next.cid || '');
    player.albumCid = String(next.albumCid || '');
    player.title = String(next.title || '');
    player.artist = String(next.artist || '');
    player.cover = String(next.cover || '');
    player.now = Number(next.now) || 0;
    player.max = Number(next.max) || 0;
    player.playing = !!next.playing;
    if (next.volume !== undefined && next.volume !== null) {
      player.volume = Math.max(0, Math.min(1, Number(next.volume) || 0));
    }
    if (next.muted !== undefined && next.muted !== null) player.muted = !!next.muted;

    if (!parts) return;
    if (titleEditing && player.cid !== titleEditingCid && titleEditorClose) {
      titleEditorClose();
    }
    if (parts.cover.dataset.src !== player.cover) {
      parts.cover.dataset.src = player.cover;
      if (player.cover) {
        parts.cover.style.backgroundImage = 'url(\"' + player.cover.replace(/\"/g, '\\\\\"') + '\")';
        parts.cover.classList.add('has-cover');
      } else {
        parts.cover.style.backgroundImage = '';
        parts.cover.classList.remove('has-cover');
      }
    }
    if (player.cid !== titleCid) loadTitleInfo(player.cid);
    else renderTitle();
    var artist = player.artist || (player.cid ? 'Unknown artist' : 'Play a track to begin');
    if (parts.artist.textContent !== artist) parts.artist.textContent = artist;

    var pct = player.max > 0 ? Math.max(0, Math.min(100, (player.now / player.max) * 100)) : 0;
    parts.fill.style.width = pct + '%';
    parts.now.textContent = fmtTime(player.now);
    parts.total.textContent = fmtTime(player.max);
    parts.track.setAttribute('aria-valuenow', String(Math.round(player.now)));
    parts.track.setAttribute('aria-valuemax', String(Math.round(player.max)));

    var icon = player.playing ? ICON_PAUSE : ICON_PLAY;
    var label = player.playing ? 'Pause' : 'Play';
    if (parts.toggle.dataset.state !== String(player.playing)) {
      parts.toggle.dataset.state = String(player.playing);
      parts.toggle.innerHTML = icon;
      parts.toggle.title = label;
      parts.toggle.setAttribute('aria-label', label);
    }
    parts.download.style.display = player.cid.indexOf('nea-') === 0 || !player.cid ? 'none' : '';

    if (player.cid !== lyricCid) renderLyrics(player.cid);
    else updateLyricHighlight(player.now);

    if (player.albumCid !== renderedAlbum) renderPlaylist(player.albumCid);
    else syncPlaylist();
    applyVolumeUi();
  }

  function parseLyricRows(text) {
    var raw = String(text || '').split(/\r?\n/);
    var rows = [];
    for (var i = 0; i < raw.length; i++) {
      var line = raw[i];
      var m = /^\[(\d+):(\d+(?:\.\d+)?)\](.*)$/.exec(line);
      if (m) {
        var body = String(m[3]).replace(/^\s+|\s+$/g, '');
        if (!body) continue;
        var at = parseInt(m[1], 10) * 60 + parseFloat(m[2]);
        var prev = rows.length ? rows[rows.length - 1] : null;
        rows.push({
          t: at,
          text: body,
          tr: !!(prev && Math.abs(prev.t - at) < 0.001)
        });
        continue;
      }
      if (/^\[[a-zA-Z]+:/.test(line)) continue;
      var plain = String(line).replace(/^\s+|\s+$/g, '');
      if (plain) rows.push({ t: -1, text: plain, tr: false });
    }
    return rows;
  }

  function updateLyricHighlight(now) {
    if (!lyricRows.length || !parts) return;
    var activeT = -1;
    for (var i = 0; i < lyricRows.length; i++) {
      var t = lyricRows[i].t;
      if (t >= 0 && t <= now + 0.12) activeT = t;
    }
    if (activeT < 0 || activeT === lyricActive) return;
    lyricActive = activeT;
    var nodes = parts.lyrics.querySelectorAll('.ms-np-lyric');
    var target = null;
    for (var j = 0; j < nodes.length; j++) {
      var row = lyricRows[parseInt(nodes[j].getAttribute('data-i'), 10)];
      if (!row) continue;
      var on = row.t >= 0 && Math.abs(row.t - activeT) < 0.001;
      nodes[j].classList.toggle('is-active', on);
      if (on && !target) target = nodes[j];
    }
    if (target && Date.now() >= lyricManualUntil && parts.lyrics.clientHeight) {
      var top = target.offsetTop - parts.lyrics.clientHeight / 2 + target.offsetHeight / 2;
      try {
        parts.lyrics.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
      } catch (e) {
        parts.lyrics.scrollTop = Math.max(0, top);
      }
    }
  }

  function renderLyrics(cid) {
    lyricCid = cid;
    lyricRows = [];
    lyricActive = null;
    var token = ++lyricToken;
    clear(parts.lyrics);
    if (!cid) {
      parts.lyrics.appendChild(el('div', 'ms-np-lyrics-empty', 'Play a track to see its lyrics.'));
      return;
    }
    parts.lyrics.appendChild(el('div', 'ms-np-lyrics-empty', 'Loading lyrics...'));
    fetch('/api/local/lyric/' + encodeURIComponent(cid) + '.lrc')
      .then(function (r) {
        return r.ok ? r.text() : '';
      })
      .then(function (text) {
        if (token !== lyricToken) return;
        lyricRows = parseLyricRows(text);
        clear(parts.lyrics);
        if (!lyricRows.length) {
          parts.lyrics.appendChild(el('div', 'ms-np-lyrics-empty', 'No lyrics for this track.'));
          return;
        }
        for (var i = 0; i < lyricRows.length; i++) {
          var row = lyricRows[i];
          var node = el(
            'div',
            'ms-np-lyric' + (row.tr ? ' is-translation' : '') + (row.t < 0 ? ' is-untimed' : ''),
            row.text
          );
          node.setAttribute('data-i', String(i));
          parts.lyrics.appendChild(node);
        }
        updateLyricHighlight(player.now);
      })
      .catch(function () {
        if (token !== lyricToken) return;
        lyricRows = [];
        clear(parts.lyrics);
        parts.lyrics.appendChild(el('div', 'ms-np-lyrics-empty', 'No lyrics for this track.'));
      });
  }

  function syncPlaylist() {
    var keys = Object.keys(playlistRows);
    for (var i = 0; i < keys.length; i++) {
      var row = playlistRows[keys[i]];
      if (!row) continue;
      var on = keys[i] === player.cid;
      row.classList.toggle('is-current', on);
      if (on) row.setAttribute('aria-current', 'true');
      else row.removeAttribute('aria-current');
    }
    var changed = player.cid !== playlistCurrent;
    playlistCurrent = player.cid;
    var target = playlistRows[player.cid];
    if ((changed || tab === 'tracks') && target && parts.playlist.clientHeight) {
      var top = target.offsetTop - parts.playlist.clientHeight / 2 + target.offsetHeight / 2;
      parts.playlist.scrollTop = Math.max(0, top);
    }
  }

  function renderPlaylist(cid) {
    renderedAlbum = cid;
    playlistRows = {};
    playlistCurrent = '';
    var token = ++albumToken;
    clear(parts.playlist);
    parts.albumCount.textContent = '';
    parts.albumName.textContent = 'Current album';
    if (!cid) {
      parts.playlist.appendChild(el('div', 'ms-np-list-empty', 'No album for this track.'));
      return;
    }
    parts.playlist.appendChild(el('div', 'ms-np-list-empty', 'Loading tracks...'));
    fetch('/api/local/album/' + encodeURIComponent(cid))
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (data) {
        if (token !== albumToken) return;
        var songs = (data && data.songs) || [];
        clear(parts.playlist);
        playlistRows = {};
        if (!songs.length) {
          parts.playlist.appendChild(el('div', 'ms-np-list-empty', 'No tracks found for this album.'));
          return;
        }
        parts.albumName.textContent = data.name || 'Current album';
        parts.albumCount.textContent = String(songs.length);
        for (var i = 0; i < songs.length; i++) {
          var song = songs[i];
          var songCid = String(song.cid);
          var row = document.createElement('button');
          row.type = 'button';
          row.className = 'ms-np-row';
          row.title = String(song.name || '');
          var no = song.nea && song.nea.track ? String(song.nea.track) : String(i + 1);
          if (no.length < 2) no = '0' + no;
          row.appendChild(el('span', 'ms-np-row-no', no));
          row.appendChild(el('span', 'ms-np-row-title', String(song.name || '')));
          var duration = song.nea && song.nea.duration ? song.nea.duration : song.duration;
          row.appendChild(
            el('span', 'ms-np-row-dur', duration ? fmtTime(Math.round(duration / 1000)) : '')
          );
          (function (selected) {
            row.addEventListener('mousedown', function (e) {
              e.preventDefault();
              e.stopPropagation();
            });
            row.addEventListener('click', function (e) {
              e.preventDefault();
              e.stopPropagation();
              command('select', selected);
            });
          })(songCid);
          playlistRows[songCid] = row;
          parts.playlist.appendChild(row);
        }
        syncPlaylist();
      })
      .catch(function () {
        if (token !== albumToken) return;
        clear(parts.playlist);
        parts.playlist.appendChild(el('div', 'ms-np-list-empty', 'Could not load the album.'));
      });
  }

  function setTab(name) {
    tab = name === 'tracks' ? 'tracks' : 'lyrics';
    var tracks = tab === 'tracks';
    parts.lyricsTab.classList.toggle('is-active', !tracks);
    parts.listTab.classList.toggle('is-active', tracks);
    parts.lyricsTab.setAttribute('aria-selected', String(!tracks));
    parts.listTab.setAttribute('aria-selected', String(tracks));
    parts.lyricsPane.classList.toggle('is-active', !tracks);
    parts.listPane.classList.toggle('is-active', tracks);
    if (tracks) syncPlaylist();
  }

  function stop(e) {
    e.preventDefault();
    e.stopPropagation();
  }

  function build() {
    var bar = null;
    if (!embedded) {
      bar = el('div', 'ms-np-win-bar pywebview-drag-region');
      var title = el('div', 'ms-np-win-title', 'NOW PLAYING');
      var actions = el('div', 'ms-np-win-actions');

      pinButton = el('button', 'ms-np-win-btn');
      pinButton.type = 'button';
      pinButton.innerHTML = ICON_PIN;
      pinButton.title = 'Pin now playing';
      pinButton.addEventListener('click', function (e) {
        stop(e);
        var result = call('toggle_pin');
        if (result && typeof result.then === 'function') {
          result.then(updatePinButton).catch(function () {});
        } else if (typeof result === 'boolean') {
          updatePinButton(result);
        }
      });

      siteButton = el('button', 'ms-np-win-btn');
      siteButton.type = 'button';
      siteButton.innerHTML = ICON_EXPAND;
      siteButton.title = 'Expand Monster Siren';
      siteButton.setAttribute('aria-label', 'Expand Monster Siren');
      siteButton.addEventListener('click', function (e) {
        stop(e);
        var result = call('toggle_site');
        if (result && typeof result.then === 'function') {
          result.then(updateSiteButton).catch(function () {});
        } else if (typeof result === 'boolean') {
          updateSiteButton(result);
        }
      });

      var close = el('button', 'ms-np-win-btn ms-np-win-close');
      close.type = 'button';
      close.innerHTML = ICON_CLOSE;
      close.title = 'Close Monster Siren';
      close.addEventListener('click', function (e) {
        stop(e);
        call('close_app');
      });

      actions.appendChild(pinButton);
      actions.appendChild(siteButton);
      actions.appendChild(close);
      bar.appendChild(title);
      bar.appendChild(actions);

      // The title bar is the drag region; its buttons must not start a drag.
      Array.prototype.forEach.call(actions.querySelectorAll('button'), function (btn) {
        btn.addEventListener('mousedown', function (e) {
          e.stopPropagation();
        });
        btn.addEventListener('dblclick', function (e) {
          e.stopPropagation();
        });
      });
    }

    var panel = el('aside', 'ms-nowplaying is-show');
    panel.setAttribute('role', 'region');
    panel.setAttribute('aria-label', 'Now playing');

    var head = el('div', 'ms-np-head');
    var cover = el('div', 'ms-np-cover');
    cover.setAttribute('role', 'button');
    cover.tabIndex = 0;
    cover.title = 'Open the full player';
    cover.appendChild(el('span', 'ms-np-cover-fallback', 'MSR'));

    var meta = el('div', 'ms-np-meta');
    meta.setAttribute('role', 'button');
    meta.tabIndex = 0;
    meta.title = 'Open the full player';
    meta.appendChild(el('div', 'ms-np-kicker', 'Now playing'));
    var songTitle = el('div', 'ms-np-title');
    var titleText = el('span', 'ms-np-title-text', 'Nothing playing');
    var titleSuffix = el('span', 'ms-np-title-suffix', '');
    var titleEdit = el('button', 'ms-np-title-edit');
    titleEdit.type = 'button';
    titleEdit.innerHTML = ICON_EDIT;
    titleEdit.title = 'Edit song title (leave blank to reset)';
    titleEdit.setAttribute('aria-label', 'Edit song title');
    songTitle.appendChild(titleText);
    songTitle.appendChild(titleSuffix);
    songTitle.appendChild(titleEdit);
    songTitle.addEventListener('click', function (e) {
      stop(e);
      startTitleEdit();
    });
    titleEdit.addEventListener('mousedown', stop);
    titleEdit.addEventListener('click', function (e) {
      stop(e);
      startTitleEdit();
    });
    titleEdit.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') stop(e);
    });
    var artist = el('div', 'ms-np-artist', 'Play a track to begin');
    meta.appendChild(songTitle);
    meta.appendChild(artist);
    head.appendChild(cover);
    head.appendChild(meta);

    function openPlayer(e) {
      stop(e);
      command('open', player.cid);
    }
    function keyOpen(e) {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') openPlayer(e);
    }
    cover.addEventListener('mousedown', stop);
    meta.addEventListener('mousedown', stop);
    cover.addEventListener('click', openPlayer);
    meta.addEventListener('click', openPlayer);
    cover.addEventListener('keydown', keyOpen);
    meta.addEventListener('keydown', keyOpen);

    var progress = el('div', 'ms-np-progress');
    var nowText = el('span', 'ms-np-time', '00:00');
    var track = el('div', 'ms-np-track');
    track.setAttribute('role', 'slider');
    track.setAttribute('aria-label', 'Seek');
    track.tabIndex = 0;
    var fill = el('div', 'ms-np-fill');
    track.appendChild(fill);
    var totalText = el('span', 'ms-np-time', '00:00');
    progress.appendChild(nowText);
    progress.appendChild(track);
    progress.appendChild(totalText);

    track.addEventListener('mousedown', stop);
    track.addEventListener('click', function (e) {
      stop(e);
      if (player.max <= 0) return;
      var rect = track.getBoundingClientRect();
      if (!rect.width) return;
      var x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
      command('seek', (x / rect.width) * player.max);
    });

    var controls = el('div', 'ms-np-controls');
    var prev = el('button', 'ms-np-btn', '');
    prev.type = 'button';
    prev.innerHTML = ICON_PREV;
    prev.title = 'Previous track';
    prev.setAttribute('aria-label', 'Previous track');
    var toggle = el('button', 'ms-np-btn ms-np-toggle');
    toggle.type = 'button';
    toggle.innerHTML = ICON_PLAY;
    toggle.title = 'Play';
    toggle.setAttribute('aria-label', 'Play');
    var next = el('button', 'ms-np-btn');
    next.type = 'button';
    next.innerHTML = ICON_NEXT;
    next.title = 'Next track';
    next.setAttribute('aria-label', 'Next track');
    var download = el('button', 'ms-np-btn ms-np-dl');
    download.type = 'button';
    download.innerHTML = ICON_DL;
    download.title = 'Download FLAC';
    download.setAttribute('aria-label', 'Download FLAC');
    download.style.display = 'none';

    prev.addEventListener('mousedown', stop);
    toggle.addEventListener('mousedown', stop);
    next.addEventListener('mousedown', stop);
    download.addEventListener('mousedown', stop);
    prev.addEventListener('click', function (e) {
      stop(e);
      command('prev');
    });
    toggle.addEventListener('click', function (e) {
      stop(e);
      command('toggle');
    });
    next.addEventListener('click', function (e) {
      stop(e);
      command('next');
    });
    download.addEventListener('click', function (e) {
      stop(e);
      command('download', player.cid);
    });
    controls.appendChild(prev);
    controls.appendChild(toggle);
    controls.appendChild(next);
    controls.appendChild(download);

    var volume = el('div', 'ms-np-volume');
    var muteButton = el('button', 'ms-np-btn ms-np-mute');
    muteButton.type = 'button';
    muteButton.innerHTML = ICON_VOLUME;
    muteButton.title = 'Mute';
    muteButton.setAttribute('aria-label', 'Mute');
    var volumeTrack = el('div', 'ms-np-vtrack');
    volumeTrack.setAttribute('role', 'slider');
    volumeTrack.setAttribute('aria-label', 'Volume');
    volumeTrack.setAttribute('aria-valuemin', '0');
    volumeTrack.setAttribute('aria-valuemax', '100');
    volumeTrack.tabIndex = 0;
    var volumeFill = el('div', 'ms-np-vfill');
    volumeTrack.appendChild(volumeFill);
    var volumeText = el('span', 'ms-np-vtext', '100%');

    muteButton.addEventListener('mousedown', stop);
    volumeTrack.addEventListener('mousedown', stop);
    muteButton.addEventListener('click', function (e) {
      stop(e);
      command('mute');
    });
    volumeTrack.addEventListener('click', function (e) {
      stop(e);
      var rect = volumeTrack.getBoundingClientRect();
      if (!rect.width) return;
      var x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
      command('volume', x / rect.width);
    });
    volumeTrack.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      stop(e);
      var step = e.key === 'ArrowRight' ? 0.05 : -0.05;
      command('volume', Math.max(0, Math.min(1, player.volume + step)));
    });
    volume.appendChild(muteButton);
    volume.appendChild(volumeTrack);
    volume.appendChild(volumeText);

    var tabs = el('div', 'ms-np-tabs');
    var tabbar = el('div', 'ms-np-tabbar');
    tabbar.setAttribute('role', 'tablist');
    tabbar.setAttribute('aria-label', 'Now-playing details');
    var lyricsTab = el('button', 'ms-np-tab is-active');
    lyricsTab.type = 'button';
    lyricsTab.setAttribute('role', 'tab');
    lyricsTab.setAttribute('aria-selected', 'true');
    lyricsTab.appendChild(el('span', '', 'Lyrics'));
    var listTab = el('button', 'ms-np-tab');
    listTab.type = 'button';
    listTab.setAttribute('role', 'tab');
    listTab.setAttribute('aria-selected', 'false');
    listTab.appendChild(el('span', '', 'Tracks'));
    var albumCount = el('span', 'ms-np-tab-count', '');
    listTab.appendChild(albumCount);
    tabbar.appendChild(lyricsTab);
    tabbar.appendChild(listTab);

    var panes = el('div', 'ms-np-panes');
    var lyricsPane = el('div', 'ms-np-pane is-active');
    lyricsPane.setAttribute('role', 'tabpanel');
    var lyrics = el('div', 'ms-np-lyrics');
    lyrics.setAttribute('role', 'log');
    lyrics.appendChild(el('div', 'ms-np-lyrics-empty', 'Play a track to see its lyrics.'));
    lyricsPane.appendChild(lyrics);

    var listPane = el('div', 'ms-np-pane');
    listPane.setAttribute('role', 'tabpanel');
    var listHead = el('div', 'ms-np-list-head');
    var albumName = el('div', 'ms-np-list-album', 'Current album');
    listHead.appendChild(albumName);
    var playlist = el('div', 'ms-np-playlist');
    listPane.appendChild(listHead);
    listPane.appendChild(playlist);

    panes.appendChild(lyricsPane);
    panes.appendChild(listPane);
    tabs.appendChild(tabbar);
    tabs.appendChild(panes);

    panel.appendChild(head);
    panel.appendChild(progress);
    panel.appendChild(controls);
    panel.appendChild(volume);
    panel.appendChild(tabs);

    if (bar) document.body.appendChild(bar);
    document.body.appendChild(panel);

    parts = {
      cover: cover,
      title: songTitle,
      titleText: titleText,
      titleSuffix: titleSuffix,
      titleEdit: titleEdit,
      artist: artist,
      now: nowText,
      total: totalText,
      track: track,
      fill: fill,
      toggle: toggle,
      download: download,
      mute: muteButton,
      volumeTrack: volumeTrack,
      volumeFill: volumeFill,
      volumeText: volumeText,
      lyrics: lyrics,
      playlist: playlist,
      albumName: albumName,
      albumCount: albumCount,
      lyricsTab: lyricsTab,
      listTab: listTab,
      lyricsPane: lyricsPane,
      listPane: listPane
    };

    lyricsTab.addEventListener('mousedown', stop);
    listTab.addEventListener('mousedown', stop);
    lyricsTab.addEventListener('click', function (e) {
      stop(e);
      setTab('lyrics');
    });
    listTab.addEventListener('click', function (e) {
      stop(e);
      setTab('tracks');
    });
    function pauseAutoScroll() {
      lyricManualUntil = Date.now() + 7000;
    }
    lyrics.addEventListener('wheel', pauseAutoScroll, { passive: true });
    lyrics.addEventListener('touchstart', pauseAutoScroll, { passive: true });
    lyrics.addEventListener('pointerdown', pauseAutoScroll);
  }

  function updatePinButton(pinned) {
    if (!pinButton) return;
    pinButton.innerHTML = pinned ? ICON_PINNED : ICON_PIN;
    pinButton.title = pinned ? 'Unpin now playing' : 'Pin now playing';
    pinButton.classList.toggle('is-active', !!pinned);
  }

  function updateSiteButton(expanded) {
    if (!siteButton) return;
    siteButton.innerHTML = expanded ? ICON_COLLAPSE : ICON_EXPAND;
    siteButton.title = expanded ? 'Collapse Monster Siren' : 'Expand Monster Siren';
    siteButton.setAttribute('aria-label', siteButton.title);
    siteButton.classList.toggle('is-active', !!expanded);
  }

  function syncPinButton() {
    var state = call('pin_state');
    if (state && typeof state.then === 'function') {
      state.then(updatePinButton).catch(function () {});
    } else if (typeof state === 'boolean') {
      updatePinButton(state);
    }
  }

  function syncSiteButton() {
    var state = call('site_state');
    if (state && typeof state.then === 'function') {
      state.then(updateSiteButton).catch(function () {});
    } else if (typeof state === 'boolean') {
      updateSiteButton(state);
    }
  }

  function init() {
    build();
    renderTitle();
    applyVolumeUi();
    setupChannel();
    syncPinButton();
    syncSiteButton();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
  // The Python bridge is injected after DOMContentLoaded, so retry the
  // indicators once it is available.
  window.addEventListener('pywebviewready', function () {
    syncPinButton();
    syncSiteButton();
  }, { once: true });
})();
