'use strict';

/* ==========================================================================
   ZOOT · Frontend Application
   Tactical Slate UI — Operators, Artwork (E2/Skins/CG), Master-Detail Music, Events Hub
   ========================================================================== */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const PROFESSIONS = {
  PIONEER: 'Vanguard',
  WARRIOR: 'Guard',
  TANK: 'Defender',
  SNIPER: 'Sniper',
  CASTER: 'Caster',
  MEDIC: 'Medic',
  SUPPORT: 'Supporter',
  SPECIAL: 'Specialist',
};
const PROFESSION_ZH = {
  PIONEER: '先锋',
  WARRIOR: '近卫',
  TANK: '重装',
  SNIPER: '狙击',
  CASTER: '术师',
  MEDIC: '医疗',
  SUPPORT: '辅助',
  SPECIAL: '特种',
};
const PROFESSION_ORDER = ['PIONEER', 'WARRIOR', 'TANK', 'SNIPER', 'CASTER', 'MEDIC', 'SUPPORT', 'SPECIAL'];
const POSITIONS = { MELEE: 'Melee', RANGED: 'Ranged' };
const POSITIONS_ZH = { MELEE: '近战位', RANGED: '远程位' };

const SP_TYPES = {
  INCREASE_WITH_TIME: 'Auto Recovery',
  INCREASE_WHEN_ATTACK: 'Offensive Recovery',
  INCREASE_WHEN_TAKEN_DAMAGE: 'Defensive Recovery',
  INCREASE_WITH_TIME_AND_ATTACK: 'Auto / Offensive',
};
const SKILL_TRIGGERS = { MANUAL: 'Manual', AUTO: 'Auto', PASSIVE: 'Passive' };
const PHASES = { PHASE_0: 'Elite 0', PHASE_1: 'Elite 1', PHASE_2: 'Elite 2' };

const EVENT_CATEGORIES = [
  { key: '', label: 'All Content', labelZh: '全部内容' },
  { key: 'main', label: 'Main Story', labelZh: '主线剧情' },
  { key: 'sidestory', label: 'Side Story', labelZh: '别传 / 插曲' },
  { key: 'ministory', label: 'Story Collection', labelZh: '故事集' },
  { key: 'roguelike', label: 'IS & Sandbox', labelZh: '集成战略 / 生息演算' },
  { key: 'challenge', label: 'Challenge & Modes', labelZh: '危机合约 / 玩法' },
  { key: 'festival', label: 'Crossover & Festival', labelZh: '联动 / 庆典' },
];

const DETAIL_LANG_KEY = 'zoot.lang';
const ART_SIZE_KEY = 'zoot.artSize';

const state = {
  tab: 'operators',
  status: null,
  ready: false,
  operators: null,
  art: null,
  music: null,
  events: null,
  patches: null,

  lang: (() => {
    try { return localStorage.getItem(DETAIL_LANG_KEY) === 'zh' ? 'zh' : 'en'; }
    catch (_) { return 'en'; }
  })(),

  // Operators filters & detail
  opViewMode: 'roster',
  opQuery: '',
  opProfession: '',
  opSubProf: '',
  opSubProfWidth: 0,
  opFaction: '',
  opStars: 0,
  opPos: '',
  opHideMode: true,
  opSort: 'release',
  opFilteredIds: [],
  opActive: '',
  opDetailToken: 0,
  currentDetail: null,
  currentSkills: [],
  currentTalents: [],
  talentElite: null,
  talentPot: 1,
  statElite: null,
  statLevels: {},
  skillTab: 0,
  skillLevels: {},
  detailArtGroup: 'e2',
  detailArtEntry: null,
  detailArtEntryId: '',
  detailTab: 'info',
  detailZoom: { scale: 1, x: 0, y: 0 },

  // Artwork filters
  artSection: 'all',
  artQuery: '',
  artBrand: '',
  artCgGroup: '',
  artSort: 'date',
  artSize: (() => {
    try { return localStorage.getItem(ART_SIZE_KEY) || 'md'; }
    catch (_) { return 'md'; }
  })(),
  artList: [],
  artShown: 0,

  // Music & Events Master-Detail state
  musicMode: 'albums',
  musicEventQuery: '',
  musicCat: '',
  musicYear: '',
  musicQuery: '',
  musicRole: '',
  musicSort: 'date',
  musicNavGroups: [],
  musicSelectedGroupId: '',
  playingId: '',
  loadingTrackId: '',
  currentTrack: null,

  // System & polling
  booted: false,
  statusSeen: false,
  gamedataStamp: '',
  gamedataLoading: false,
  cgStamp: '',
  huRunning: false,
  huModalOpen: false,
  huData: null,

  // Lightbox Zoom/Pan
  lbZoom: { scale: 1, x: 0, y: 0 },
};

const ART_BATCH = 60;

/* ==========================================================================
   Utilities
   ========================================================================== */

function esc(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function markup(raw) {
  return esc(raw || '')
    .replace(/&lt;\/&gt;/g, '</span>')
    .replace(/&lt;([@$])ba\.([a-zA-Z0-9_]+)&gt;/g, '<span class="ba-$2">');
}

function fmtNumber(value) {
  if (value == null || value === '') return '—';
  const number = Number(value);
  if (!Number.isFinite(number)) return esc(value);
  if (Math.abs(number - Math.round(number)) < 1e-9) return String(Math.round(number));
  return String(Number(number.toFixed(4)));
}

function fmtScale(key, entry) {
  if (!entry) return '—';
  if (entry.valueStr != null && entry.valueStr !== '') return esc(entry.valueStr);
  const low = String(key || '').toLowerCase();
  const body = fmtNumber(entry.value);
  return low.includes('scale') ? '×' + body : body;
}

function stars(count) {
  const n = Math.max(0, Math.min(6, Number(count) || 0));
  return n ? '★'.repeat(n) : '';
}

function professionLabel(key) {
  if (state.lang === 'zh') return PROFESSION_ZH[key] || PROFESSIONS[key] || key || 'Unknown';
  return PROFESSIONS[key] || key || 'Unknown';
}

function positionLabel(key) {
  if (state.lang === 'zh') return POSITIONS_ZH[key] || POSITIONS[key] || key || '';
  return POSITIONS[key] || key || '';
}

function locField(obj, key) {
  if (!obj) return '';
  const zhKey = key + 'Zh';
  return state.lang === 'zh'
    ? (obj[zhKey] || obj[key] || '')
    : (obj[key] || obj[zhKey] || '');
}

function localeCompare(a, b) {
  return String(a || '').localeCompare(String(b || ''), state.lang === 'zh' ? 'zh-CN' : 'en');
}

function debounce(fn, delay = 140) {
  let timer = 0;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

function operatorIconUrl(kind, key) {
  if (!kind || !key) return '';
  return `/api/icon/${kind}/${encodeURIComponent(key)}`;
}

function artThumbUrl(entry, size = 420) {
  if (entry.kind === 'cg') {
    const params = new URLSearchParams({ rel: entry.cgRel, texture: entry.cgTexture, size: String(size) });
    return '/api/cg/thumb?' + params.toString();
  }
  const params = new URLSearchParams({ char: entry.charId, variant: entry.variant, size: String(size) });
  if (entry.kind === 'skin' && entry.skinId) params.set('skin', entry.skinId);
  return '/api/art/thumb?' + params.toString();
}

function artFullUrl(entry, download = false) {
  if (entry.kind === 'cg') {
    const params = new URLSearchParams({ rel: entry.cgRel, texture: entry.cgTexture });
    if (download) params.set('download', 'true');
    return '/api/cg/full?' + params.toString();
  }
  const params = new URLSearchParams({ char: entry.charId, variant: entry.variant });
  if (entry.kind === 'skin' && entry.skinId) params.set('skin', entry.skinId);
  if (download) params.set('download', 'true');
  return '/api/art/full?' + params.toString();
}

function artKindLabel(entry) {
  if (entry.kind === 'skin') return 'Skin';
  if (entry.kind === 'cg') return 'Event CG';
  if (entry.kind === 'chibi') return 'Chibi Spine';
  if (entry.variant === 'e2' || entry.variant === 'e2b') return 'Elite 2';
  if (entry.variant === 'e1' || entry.variant === 'e1b') return 'Base Art';
  return 'Base Art';
}

async function api(path, options) {
  const response = await fetch(path, { cache: 'no-store', ...(options || {}) });
  if (!response.ok) {
    let detail = response.statusText || 'Request failed';
    try {
      const body = await response.json();
      if (body && body.detail) detail = body.detail;
    } catch (_) { /* ignore */ }
    throw new Error(detail);
  }
  return response.json();
}

let toastTimer = 0;
function toast(message, isError = false) {
  const el = $('#toast');
  if (!el) return;
  el.textContent = message;
  el.classList.toggle('error', isError);
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), isError ? 5500 : 3000);
}

/* ---------------------------------------------------------------- Clipboard */

function fallbackCopy(value) {
  const field = document.createElement('textarea');
  field.value = value;
  field.setAttribute('readonly', '');
  field.style.position = 'fixed';
  field.style.left = '-9999px';
  document.body.appendChild(field);
  field.select();
  let ok = false;
  try { ok = document.execCommand('copy'); }
  finally { field.remove(); }
  if (!ok) throw new Error('Clipboard unavailable');
}

async function copyText(value, message = 'Copied to clipboard.') {
  const text = String(value == null ? '' : value).trim();
  if (!text) return false;
  try { await navigator.clipboard.writeText(text); }
  catch (_) { fallbackCopy(text); }
  toast(message);
  return true;
}

async function copyImage(url, message = 'Artwork copied to clipboard.') {
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error('Image fetch failed');
    const blob = await response.blob();
    if (!window.ClipboardItem || !navigator.clipboard || !navigator.clipboard.write) {
      throw new Error('ClipboardItem unsupported');
    }
    await navigator.clipboard.write([new ClipboardItem({ [blob.type || 'image/png']: blob })]);
    toast(message);
  } catch (_) {
    const absolute = new URL(url, window.location.href).href;
    await copyText(absolute, 'Image clipboard unavailable; copied image URL instead.');
  }
}

/* ----------------------------------------------------- Interactive Zoom/Pan */

function applyTransform(img, zoomObj, readoutEl) {
  if (!img) return;
  if (zoomObj.scale <= 1.001) {
    zoomObj.scale = 1;
    zoomObj.x = 0;
    zoomObj.y = 0;
    img.style.transform = '';
  } else {
    img.style.transform = `translate(${zoomObj.x}px, ${zoomObj.y}px) scale(${zoomObj.scale})`;
  }
  if (readoutEl) readoutEl.textContent = `${Math.round(zoomObj.scale * 100)}%`;
}

function wireZoomPanStage(stageEl, imgGetter, zoomObj, readoutGetter, onSingleClick) {
  if (!stageEl) return;
  let dragging = false;
  let moved = false;
  let startX = 0;
  let startY = 0;
  let baseX = 0;
  let baseY = 0;

  stageEl.addEventListener('wheel', (event) => {
    const img = imgGetter();
    if (!img || !img.getAttribute('src')) return;
    event.preventDefault();
    const factor = event.deltaY < 0 ? 1.16 : 1 / 1.16;
    const next = Math.max(1, Math.min(5, zoomObj.scale * factor));
    if (next === 1) {
      zoomObj.x = 0;
      zoomObj.y = 0;
    }
    zoomObj.scale = next;
    applyTransform(img, zoomObj, readoutGetter ? readoutGetter() : null);
  }, { passive: false });

  stageEl.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || event.target.closest('button, select, a')) return;
    const img = imgGetter();
    if (!img) return;
    dragging = true;
    moved = false;
    startX = event.clientX;
    startY = event.clientY;
    baseX = zoomObj.x;
    baseY = zoomObj.y;
    stageEl.classList.add('dragging');
    try { stageEl.setPointerCapture(event.pointerId); } catch (_) {}
  });

  stageEl.addEventListener('pointermove', (event) => {
    if (!dragging) return;
    const dx = event.clientX - startX;
    const dy = event.clientY - startY;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) moved = true;
    if (zoomObj.scale > 1) {
      zoomObj.x = baseX + dx;
      zoomObj.y = baseY + dy;
      applyTransform(imgGetter(), zoomObj, readoutGetter ? readoutGetter() : null);
    }
  });

  const stopDrag = (event) => {
    if (!dragging) return;
    dragging = false;
    stageEl.classList.remove('dragging');
    try { stageEl.releasePointerCapture(event.pointerId); } catch (_) {}
    if (!moved && onSingleClick && !event.target.closest('button, select, a')) {
      onSingleClick(event);
    }
  };

  stageEl.addEventListener('pointerup', stopDrag);
  stageEl.addEventListener('pointercancel', stopDrag);
}

/* ==========================================================================
   Header Status & Diagnostics
   ========================================================================== */

function setGlobalLanguage(lang) {
  const next = lang === 'zh' ? 'zh' : 'en';
  if (state.lang === next) return;
  state.lang = next;
  state.opSubProfWidth = 0; // Re-measure max width for new language
  try { localStorage.setItem(DETAIL_LANG_KEY, next); } catch (_) {}
  syncLangButtons();

  if (state.operators) {
    buildProfessionChips();
    populateOperatorDropdowns();
    renderOperators();
  }
  if (state.currentDetail && !$('#opDetail').classList.contains('hidden') && $('#opLayout').classList.contains('show-detail')) {
    renderOperatorDetail();
  }
  if (state.art) resetArt();
  if (state.music) refreshMusicWorkspace();
}

function syncLangButtons() {
  $$('#globalLangSwitch [data-global-lang]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.globalLang === state.lang);
  });
}

function renderStatus(status) {
  const gd = status.gamedata || {};
  const counts = status.counts || {};
  const huJob = status.hotupdate_job || {};
  const cg = status.cg || {};

  // Update clean tab counts in header
  if (counts.operators) $('#tabCount-operators').textContent = counts.operators;
  if (counts.art) $('#tabCount-art').textContent = counts.art;
  if (counts.music) $('#tabCount-music').textContent = counts.music;

  // Update single compact system pill
  const dot = $('#sysDot');
  const label = $('#sysLabel');
  dot.className = 'sys-dot';

  if (!status.game_dir) {
    dot.classList.add('bad');
    label.textContent = 'Client Not Set';
  } else if (huJob.running) {
    const pct = huJob.total ? Math.round((huJob.done * 100) / huJob.total) : 0;
    dot.classList.add('warn');
    label.textContent = `Syncing ${pct}% · ${huJob.speedMBps || 0} MB/s`;
  } else if (gd.loading) {
    dot.classList.add('warn');
    label.textContent = 'Updating Game Data…';
  } else if (cg.indexing) {
    dot.classList.add('warn');
    label.textContent = `Indexing CG ${cg.done || 0}/${cg.total || 0}`;
  } else if (gd.error) {
    dot.classList.add('bad');
    label.textContent = 'Data Error';
  } else {
    dot.classList.add('ok');
    const plat = status.platform || 'Client';
    label.textContent = status.on_demand && plat === 'Android'
      ? `${plat} · On-Demand`
      : `${plat} Ready`;
  }

  // Update Diagnostics cards inside System Modal
  const diag = $('#sysDiagGrid');
  if (diag) {
    const bCount = status.remote_bundle_total
      ? `${status.bundle_count || 0} / ${status.remote_bundle_total}`
      : `${status.bundle_count || 0}`;
    diag.innerHTML = `
      <div class="sys-stat"><span>Client Bundles</span><strong>${esc(status.platform || 'None')} (${esc(bCount)})</strong></div>
      <div class="sys-stat"><span>Game Data Mirror</span><strong>${gd.loading ? 'Refreshing…' : (gd.ready ? 'Ready (CN + EN)' : 'Missing')}</strong></div>
      <div class="sys-stat"><span>Event CG Index</span><strong>${cg.indexing ? `Scanning ${cg.done}/${cg.total}` : `${cg.textures || 0} compiled + live`}</strong></div>
      <div class="sys-stat"><span>Audio Transcoder</span><strong>${status.ffmpeg ? 'FFmpeg Ready' : 'FFmpeg Missing'}</strong></div>
    `;
  }

  const refreshButton = $('#refreshBtn');
  if (refreshButton) {
    refreshButton.disabled = Boolean(gd.loading);
    refreshButton.textContent = gd.loading ? 'Refreshing…' : 'Refresh Game Data';
  }

  const banner = $('#setupBanner');
  banner.classList.toggle('hidden', Boolean(status.game_dir));
  const huPathInput = $('#huPathInput');
  if (huPathInput && !huPathInput.value && status.asset_root) {
    huPathInput.value = status.asset_root;
  }
}

function gamedataStamp(status) {
  const files = (status.gamedata && status.gamedata.files) || {};
  return Object.keys(files).sort().map((name) => {
    const file = files[name] || {};
    return `${name}:${file.size || 0}:${file.modified || ''}`;
  }).join('|');
}

let statusTimer = 0;
let statusInFlight = false;

function pollStatus() {
  clearTimeout(statusTimer);
  if (statusInFlight) return;
  void runStatusPoll();
}

async function runStatusPoll() {
  statusInFlight = true;
  let delay = 15000;
  try {
    const status = await api('/api/status');
    const gd = status.gamedata || {};
    const firstStatus = !state.statusSeen;
    const wasReady = state.ready;
    const wasLoading = state.gamedataLoading;
    const previousStamp = state.gamedataStamp;
    const stamp = gamedataStamp(status);
    const cg = status.cg || {};
    const cgStamp = cg.indexing ? 'scanning' : `${cg.bundles || 0}:${cg.textures || 0}`;
    const cgJustFinished = state.cgStamp === 'scanning' && !cg.indexing && Boolean(cg.bundles);
    const huJob = status.hotupdate_job || {};
    const wasHuRunning = state.huRunning;
    const huJustFinished = wasHuRunning && !huJob.running;

    state.status = status;
    state.statusSeen = true;
    state.ready = Boolean(gd.ready);
    state.gamedataLoading = Boolean(gd.loading);
    state.cgStamp = cgStamp;
    state.huRunning = Boolean(huJob.running);
    renderStatus(status);
    if (state.huModalOpen && (huJob.running || huJustFinished)) {
      void refreshHotUpdateModal(false);
    }

    const becameReady = state.ready && !wasReady;
    const changed = Boolean(state.ready && !gd.loading && previousStamp && stamp && stamp !== previousStamp);
    if (state.booted && !firstStatus && (becameReady || changed || huJustFinished)) {
      resetData();
      ensureCurrentTab();
      toast(huJustFinished
        ? 'Hot-Update sync finished. Reloading library…'
        : 'Game data ready. Refreshing library…');
    } else if (state.booted && !firstStatus && cgJustFinished && state.art) {
      state.art = null;
      if (state.tab === 'art') ensureArt();
    }

    if (!gd.loading || !previousStamp) state.gamedataStamp = stamp;
    if (gd.loading || huJob.running) delay = 1500;
    else if (wasLoading || wasHuRunning) delay = 1000;
    else if (!status.game_dir) delay = 5000;
  } catch (_) {
    delay = 5000;
  } finally {
    statusInFlight = false;
    statusTimer = setTimeout(pollStatus, delay);
  }
}

/* ==========================================================================
   Data Loaders & Navigation
   ========================================================================== */

function resetData() {
  state.operators = null;
  state.art = null;
  state.music = null;
  state.events = null;
  state.patches = null;
  state.opSubProfWidth = 0;
  state.opDetailToken += 1;
  $('#opGrid').innerHTML = '';
  $('#artGrid').innerHTML = '';
  $('#musicList').innerHTML = '';
  $('#musicGroupNav').innerHTML = '';
}

function loadingHTML(label = 'Loading archive…') {
  return `<div class="empty-state">${esc(label)}</div>`;
}

async function ensureOperators() {
  if (state.operators) return state.operators;
  try {
    $('#opGrid').innerHTML = loadingHTML();
    const data = await api('/api/operators');
    state.operators = data.operators || [];
    buildProfessionChips();
    buildRarityChips();
    populateOperatorDropdowns();
    renderOperators();
    return state.operators;
  } catch (error) {
    $('#opGrid').innerHTML = '';
    toast('Could not load operators: ' + error.message, true);
    return [];
  }
}

async function ensureArt() {
  if (state.art) return state.art;
  try {
    $('#artGrid').innerHTML = loadingHTML('Loading artwork gallery…');
    const data = await api('/api/art');
    state.art = data.art || [];
    populateArtDropdowns();
    resetArt();
    return state.art;
  } catch (error) {
    $('#artGrid').innerHTML = '';
    toast('Could not load artwork: ' + error.message, true);
    return [];
  }
}

async function ensurePatches() {
  if (state.patches) return state.patches;
  const res = await api('/api/patches');
  state.patches = res.patches || [];
  return state.patches;
}

async function ensureMusic() {
  if (state.music && state.events) return state.music;
  try {
    $('#musicList').innerHTML = loadingHTML('Loading Event & Audio Archive…');
    const [musicData, eventsData] = await Promise.all([
      state.music ? Promise.resolve(state.music) : api('/api/music'),
      state.events ? Promise.resolve({ events: state.events }) : api('/api/events'),
    ]);
    state.music = musicData;
    state.events = eventsData.events || [];
    // Soft background prefetch of operators & art for debut operator chips & CG jump links
    if (!state.operators) api('/api/operators').then((d) => { state.operators = d.operators || []; if (state.tab === 'music') renderMusicDetailPane(); }).catch(() => {});
    if (!state.art) api('/api/art').then((d) => { state.art = d.art || []; if (state.tab === 'music') renderMusicDetailPane(); }).catch(() => {});
    buildMusicYearStrip();
    refreshMusicWorkspace();
    return state.music;
  } catch (error) {
    $('#musicList').innerHTML = '';
    toast('Could not load music & events: ' + error.message, true);
    return null;
  }
}

function ensureCurrentTab() {
  if (state.tab === 'operators') ensureOperators();
  else if (state.tab === 'art') ensureArt();
  else if (state.tab === 'music') ensureMusic();
}

function setTab(name) {
  state.tab = name;
  $$('#tabBar .tab').forEach((tab) => tab.classList.toggle('active', tab.dataset.tab === name));
  $$('.view').forEach((view) => view.classList.toggle('active', view.id === `view-${name}`));
  ensureCurrentTab();
}

/* ==========================================================================
   Tab 01 — Operators (Krooster & Sanity;Gone Style)
   ========================================================================== */

function activePoolForChips() {
  const ops = state.operators || [];
  return state.opHideMode ? ops.filter((o) => !o.isNotObtainable && !o.modeOnly) : ops;
}

function buildProfessionChips() {
  const pool = activePoolForChips();
  const counts = {};
  pool.forEach((op) => { counts[op.profession] = (counts[op.profession] || 0) + 1; });

  const html = [`<button type="button" class="chip ${state.opProfession === '' ? 'active' : ''}" data-prof="">${state.lang === 'zh' ? '全部' : 'All'} <b>${pool.length}</b></button>`];
  PROFESSION_ORDER.filter((k) => counts[k]).forEach((key) => {
    const iconUrl = operatorIconUrl('profession', key.toLowerCase());
    html.push(
      `<button type="button" class="chip ${state.opProfession === key ? 'active' : ''}" data-prof="${esc(key)}">` +
      `<img class="chip-icon" src="${iconUrl}" alt="" loading="lazy" onerror="this.remove()">` +
      `${esc(professionLabel(key))} <b>${counts[key]}</b></button>`
    );
  });
  $('#opProfessions').innerHTML = html.join('');
}

function buildRarityChips() {
  const html = [`<button type="button" class="chip ${state.opStars === 0 ? 'active' : ''}" data-stars="0">★ All</button>`];
  [6, 5, 4, 3, 2, 1].forEach((s) => {
    html.push(`<button type="button" class="chip ${state.opStars === s ? 'active' : ''}" data-stars="${s}">${s}★</button>`);
  });
  $('#opRarities').innerHTML = html.join('');
}

function populateOperatorDropdowns() {
  const allOps = state.operators || [];
  const pool = activePoolForChips();
  const subSel = $('#opSubProf');
  const defaultSubLabel = state.lang === 'zh' ? '全部分支' : 'All Sub-classes';

  // Measure the exact largest width across ALL sub-classes once and lock it as the standard width!
  if (!state.opSubProfWidth && allOps.length) {
    const allSubMap = new Map();
    allOps.forEach((op) => {
      if (!op.subProfessionId) return;
      const lbl = state.lang === 'zh' ? (op.subProfessionZh || op.subProfession) : (op.subProfession || op.subProfessionZh);
      allSubMap.set(op.subProfessionId, lbl || op.subProfessionId);
    });
    subSel.style.width = '';
    subSel.innerHTML = `<option value="">${esc(defaultSubLabel)}</option>` +
      Array.from(allSubMap.entries()).map(([id, name]) => `<option value="${esc(id)}">${esc(name)}</option>`).join('');
    const measured = Math.ceil(subSel.getBoundingClientRect().width);
    if (measured > 40) {
      state.opSubProfWidth = measured + 4;
    }
  }

  const subFiltered = state.opProfession ? pool.filter((o) => o.profession === state.opProfession) : pool;
  const subMap = new Map();
  subFiltered.forEach((op) => {
    if (!op.subProfessionId) return;
    const label = state.lang === 'zh' ? (op.subProfessionZh || op.subProfession) : (op.subProfession || op.subProfessionZh);
    subMap.set(op.subProfessionId, label || op.subProfessionId);
  });
  const subEntries = Array.from(subMap.entries()).sort((a, b) => localeCompare(a[1], b[1]));
  if (!subMap.has(state.opSubProf)) state.opSubProf = '';
  subSel.innerHTML = `<option value="">${esc(defaultSubLabel)}</option>` +
    subEntries.map(([id, name]) => `<option value="${esc(id)}" ${id === state.opSubProf ? 'selected' : ''}>${esc(name)}</option>`).join('');
  if (state.opSubProfWidth) {
    subSel.style.width = `${state.opSubProfWidth}px`;
  }

  const facSet = new Map();
  pool.forEach((op) => {
    const label = state.lang === 'zh' ? (op.factionZh || op.faction) : (op.faction || op.factionZh);
    if (label) facSet.set(op.faction || label, label);
  });
  const facEntries = Array.from(facSet.entries()).sort((a, b) => localeCompare(a[1], b[1]));
  const facSel = $('#opFaction');
  if (!facSet.has(state.opFaction)) state.opFaction = '';
  facSel.innerHTML = `<option value="">${state.lang === 'zh' ? '全部阵营' : 'All Factions'}</option>` +
    facEntries.map(([key, name]) => `<option value="${esc(key)}" ${key === state.opFaction ? 'selected' : ''}>${esc(name)}</option>`).join('');
}

function hasActiveOpFilters() {
  return Boolean(state.opQuery || state.opProfession || state.opSubProf || state.opFaction || state.opStars || state.opPos || !state.opHideMode);
}

function filterOperators() {
  const operators = state.operators || [];
  const tokens = state.opQuery.toLowerCase().split(/\s+/).filter(Boolean);
  const rows = operators.filter((op) => {
    if (state.opHideMode && (op.isNotObtainable || op.modeOnly)) return false;
    if (state.opProfession && op.profession !== state.opProfession) return false;
    if (state.opSubProf && op.subProfessionId !== state.opSubProf) return false;
    if (state.opFaction && (op.faction || op.factionZh) !== state.opFaction) return false;
    if (state.opStars && op.stars !== state.opStars) return false;
    if (state.opPos && op.position !== state.opPos) return false;
    if (!tokens.length) return true;
    const haystack = `${op.searchText || ''} ${op.name || ''} ${op.nameZh || ''} ${op.id || ''}`.toLowerCase();
    return tokens.every((t) => haystack.includes(t));
  });

  const sort = state.opSort;
  rows.sort((a, b) => {
    const ta = (a.release && a.release.timestamp) || 0;
    const tb = (b.release && b.release.timestamp) || 0;
    if (sort === 'release') return tb - ta || (b.stars || 0) - (a.stars || 0) || localeCompare(a.name, b.name);
    if (sort === 'releaseAsc') return (ta || Infinity) - (tb || Infinity) || localeCompare(a.name, b.name);
    if (sort === 'rarity') return (b.stars || 0) - (a.stars || 0) || tb - ta || localeCompare(a.name, b.name);
    return localeCompare(locField(a, 'name'), locField(b, 'name'));
  });
  return rows;
}

function operatorCard(op) {
  const active = op.id === state.opActive ? ' active' : '';
  const displayName = locField(op, 'name');
  const subProf = state.lang === 'zh' ? (op.subProfessionZh || op.subProfession) : (op.subProfession || '');
  const altName = state.lang === 'zh'
    ? (op.appellation || op.name)
    : (op.nameZh && op.nameZh !== op.name ? op.nameZh : '');
  const classIcon = operatorIconUrl('profession', String(op.profession || '').toLowerCase());

  return `
    <div class="op-card${active}" data-id="${esc(op.id)}" data-rarity="${op.stars || 3}" role="button" tabindex="0">
      <div class="op-avatar">
        <span class="op-class-badge" title="${esc(professionLabel(op.profession))}">
          <img src="${classIcon}" alt="" loading="lazy" onerror="this.parentElement.remove()">
        </span>
        <img class="portrait" loading="lazy" decoding="async" src="/api/avatar/${encodeURIComponent(op.id)}" alt=""
             onload="this.classList.add('loaded')" onerror="this.remove()">
        <div class="rarity-bar"></div>
        ${(op.modeOnly || op.isNotObtainable) ? '<span class="mode-badge">MODE</span>' : ''}
      </div>
      <div class="op-caption">
        <div class="op-stars">${stars(op.stars)}</div>
        <div class="op-name" title="${esc(displayName + (altName ? ' · ' + altName : ''))}">${esc(displayName)}</div>
        <div class="op-sub">
          <span>${esc(subProf || professionLabel(op.profession))}</span>
          ${altName ? `<span>${esc(altName)}</span>` : ''}
        </div>
      </div>
    </div>`;
}

function renderOperators() {
  const isPatches = state.opViewMode === 'patches';
  const grid = $('#opGrid');
  grid.classList.toggle('patches-mode', isPatches);
  $('#opSubFilterRow').classList.toggle('hidden', isPatches);
  $('#opSubProf').classList.toggle('hidden', isPatches);
  $('#opFaction').classList.toggle('hidden', isPatches);
  $('#opSort').classList.toggle('hidden', isPatches);
  $('#opHideModeWrap').classList.toggle('hidden', isPatches);

  if (isPatches) {
    if (!state.patches) {
      grid.innerHTML = loadingHTML('Loading operator release patches…');
      ensurePatches().then(() => renderOperators()).catch(() => {});
      return;
    }
    const q = state.opQuery.toLowerCase();
    const patches = (state.patches || []).filter((p) => {
      if (!q) return true;
      return (
        String(p.patch || '').toLowerCase().includes(q) ||
        String(p.date || '').toLowerCase().includes(q) ||
        (p.operators || []).some((op) => String(op.name || '').toLowerCase().includes(q))
      );
    });
    grid.innerHTML = patches.map((patch) => `
      <div class="patch-card">
        <div class="patch-head">
          <h3>${esc(patch.patch || 'Release Batch')}</h3>
          <span>${esc(patch.date || '')}</span>
          <span class="chip"><b>${patch.count || (patch.operators || []).length}</b> operators</span>
        </div>
        <div class="patch-ops">
          ${(patch.operators || []).map((op) => `
            <button type="button" class="patch-op-btn" data-op="${esc(op.id)}" data-stars="${op.stars || 3}">
              <img src="/api/avatar/${encodeURIComponent(op.id)}" alt="" loading="lazy" onerror="this.remove()">
              <i>${stars(op.stars)}</i>
              <span>${esc(op.name)}</span>
            </button>`).join('')}
        </div>
      </div>`).join('');
    $('#opEmpty').classList.toggle('hidden', patches.length > 0);
    $('#opResetBtn').classList.toggle('hidden', !state.opQuery);
    return;
  }

  const rows = filterOperators();
  state.opFilteredIds = rows.map((r) => r.id);
  grid.innerHTML = rows.map(operatorCard).join('');
  $('#opEmpty').classList.toggle('hidden', rows.length > 0);
  $('#opResetBtn').classList.toggle('hidden', !hasActiveOpFilters());
  $('#opMeta').innerHTML = `<b>${rows.length}</b> ${state.lang === 'zh' ? '名干员' : 'operators'}`;
}

/* ==========================================================================
   Operator Detail Dashboard (Stats, Skills, Talents, Modules, Zoom/Pan)
   ========================================================================== */

const STAT_LABELS = {
  maxHp: ['HP', '生命值'],
  atk: ['ATK', '攻击力'],
  def: ['DEF', '防御力'],
  magicResistance: ['RES', '法术抗性'],
  cost: ['DP Cost', '部署费用'],
  respawnTime: ['Redeploy', '再部署'],
  blockCnt: ['Block', '阻挡数'],
  baseAttackTime: ['Attack Interval', '攻击间隔'],
};
const STAT_KEYS = ['maxHp', 'atk', 'def', 'magicResistance', 'cost', 'respawnTime', 'blockCnt', 'baseAttackTime'];

function statLabel(key) {
  const pair = STAT_LABELS[key];
  return pair ? (state.lang === 'zh' ? pair[1] : pair[0]) : key;
}

function statFrames(entry) {
  const frames = (entry.frames || []).slice().sort((a, b) => a.level - b.level);
  if (!frames.length && entry.values) frames.push({ level: entry.maxLevel || 1, values: entry.values });
  return frames;
}

function interpolateStat(frames, level, key) {
  if (!frames.length) return null;
  if (level <= frames[0].level) return frames[0].values[key];
  const last = frames[frames.length - 1];
  if (level >= last.level) return last.values[key];
  for (let i = 0; i < frames.length - 1; i += 1) {
    const low = frames[i];
    const high = frames[i + 1];
    if (level < low.level || level > high.level) continue;
    const lv = Number(low.values[key]);
    const hv = Number(high.values[key]);
    if (!Number.isFinite(lv) || !Number.isFinite(hv)) return high.values[key];
    return lv + ((hv - lv) * (level - low.level)) / (high.level - low.level || 1);
  }
  return last.values[key];
}

function statDisplayValue(key, value) {
  if (value == null) return '—';
  const num = Number(value);
  if (!Number.isFinite(num)) return esc(value);
  if (key === 'baseAttackTime') return fmtNumber(Number(num.toFixed(2))) + 's';
  return fmtNumber(Math.round(num)) + (key === 'respawnTime' ? 's' : '');
}

function renderRangeGrid(range, label) {
  if (!range) return '';
  const cells = new Set(range.cells || []);
  const squares = [];
  for (let y = 0; y < range.height; y += 1) {
    for (let x = 0; x < range.width; x += 1) {
      const key = `${x},${y}`;
      const cls = ['range-cell'];
      if (cells.has(key)) cls.push('on');
      if (range.origin === key) cls.push('char');
      squares.push(`<span class="${cls.join(' ')}"></span>`);
    }
  }
  return `
    <div class="range-block">
      <div class="range-label">${esc(label)}</div>
      <div class="range-grid" style="--cols:${range.width}">${squares.join('')}</div>
    </div>`;
}

function renderStatBody(entry, level) {
  const frames = statFrames(entry);
  const cells = STAT_KEYS.map((key) => `
    <div class="stat-item">
      <span>${esc(statLabel(key))}</span>
      <b>${esc(statDisplayValue(key, interpolateStat(frames, level, key)))}</b>
    </div>`).join('');
  const range = entry.range
    ? renderRangeGrid(entry.range, `${state.lang === 'zh' ? '攻击范围' : 'Range'} · E${entry.phase}`)
    : '';
  return `<div class="stat-grid">${cells}</div>${range ? `<div class="stat-range">${range}</div>` : ''}`;
}

function statPanelInner(detail) {
  const stats = (detail.stats || []).filter((e) => e && (e.frames || []).length);
  if (!stats.length) return '';
  const phases = stats.map((e) => e.phase);
  if (!phases.includes(Number(state.statElite))) state.statElite = phases[phases.length - 1];
  const entry = stats.find((e) => e.phase === Number(state.statElite)) || stats[0];
  const maxLevel = Math.max(1, Number(entry.maxLevel) || 1);
  let level = Number(state.statLevels[entry.phase]);
  if (!Number.isFinite(level)) level = maxLevel;
  level = Math.max(1, Math.min(maxLevel, Math.round(level)));
  state.statLevels[entry.phase] = level;

  return `
    <div class="stat-top">
      <div class="segmented stat-elites">
        ${stats.map((item) => `<button type="button" data-stat-elite="${item.phase}" class="${item.phase === entry.phase ? 'active' : ''}">Elite ${item.phase}</button>`).join('')}
      </div>
      <div class="stat-level-label">
        <span>${state.lang === 'zh' ? '等级' : 'Level'}</span>
        <b id="statLevelValue">${level}</b>
        <em>/ ${maxLevel}</em>
      </div>
    </div>
    <input type="range" class="stat-slider" id="statLevelRange" min="1" max="${maxLevel}" step="1" value="${level}">
    <div class="stat-readout" id="statReadout">${renderStatBody(entry, level)}</div>
    <div class="stat-note">${state.lang === 'zh' ? '基础属性按等级线性插值（信赖与潜能加成单列于下方）。' : 'Base attributes interpolated by level (Trust & Potential bonuses listed separately below).'}</div>`;
}

function renderStatsPanel(detail) {
  const stats = (detail.stats || []).filter((e) => e && (e.frames || []).length);
  if (!stats.length) return '';
  return `<div class="section-title">${state.lang === 'zh' ? '属性与攻击范围' : 'Attributes & Attack Range'}</div><div class="stat-panel" id="statPanel">${statPanelInner(detail)}</div>`;
}

function updateStatReadout(detail) {
  const panel = $('#statPanel');
  if (!panel) return;
  const stats = (detail.stats || []).filter((e) => e && (e.frames || []).length);
  const entry = stats.find((e) => e.phase === Number(state.statElite));
  if (!entry) return;
  const maxLevel = Math.max(1, Number(entry.maxLevel) || 1);
  const level = Math.max(1, Math.min(maxLevel, Math.round(Number(state.statLevels[entry.phase]) || maxLevel)));
  state.statLevels[entry.phase] = level;
  const valEl = $('#statLevelValue', panel);
  if (valEl) valEl.textContent = level;
  const readout = $('#statReadout', panel);
  if (readout) readout.innerHTML = renderStatBody(entry, level);
}

function spChips(level) {
  const sp = level.spData || {};
  const chips = [];
  if (sp.spType) chips.push(`<span class="chip">${esc(SP_TYPES[sp.spType] || sp.spType)}</span>`);
  if (level.skillType) chips.push(`<span class="chip">${esc(SKILL_TRIGGERS[level.skillType] || level.skillType)}</span>`);
  if (sp.spCost != null) chips.push(`<span class="chip">SP Cost <b>${esc(sp.spCost)}</b></span>`);
  if (sp.initSp != null) chips.push(`<span class="chip">Initial <b>${esc(sp.initSp)}</b></span>`);
  if (level.duration != null && Number(level.duration) > 0) chips.push(`<span class="chip">Duration <b>${fmtNumber(level.duration)}s</b></span>`);
  return chips.join('');
}

function materialChips(cost, emptyText) {
  const rows = cost || [];
  if (!rows.length) return emptyText ? `<div class="req-empty">${esc(emptyText)}</div>` : '';
  return `<div class="req-list">${rows.map((item) => `
    <span class="req-item" title="${esc(locField(item, 'name'))}">
      <img src="/api/item-icon/${encodeURIComponent(item.iconId || item.id)}" alt="" loading="lazy" onerror="this.remove()">
      <span>${esc(locField(item, 'name'))}</span>
      <b>×${esc(item.count)}</b>
    </span>`).join('')}</div>`;
}

function matrixTable(skill, selectedIndex) {
  const levels = skill.levels || [];
  const matrix = skill.matrix || [];
  if (!matrix.length) return '<div class="req-empty">No internal blackboard parameters.</div>';
  const head = levels.map((lv, idx) => `<th data-col="${idx}" class="${idx === selectedIndex ? 'active' : ''}">${esc(lv.label)}</th>`).join('');
  const rows = matrix.map((row) => {
    const cells = (row.values || []).map((val, idx) => `<td data-col="${idx}" class="${idx === selectedIndex ? 'active' : ''}">${fmtScale(row.key, { value: val })}</td>`).join('');
    return `<tr><td>${esc(row.key)}</td>${cells}</tr>`;
  }).join('');
  return `<div class="matrix-wrap"><table class="scale-table"><thead><tr><th>Parameter</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

function skillLevelIndex(skillIndex, levels) {
  const saved = state.skillLevels[skillIndex];
  if (Number.isInteger(saved) && saved >= 0 && saved < levels.length) return saved;
  return levels.length - 1; // Default to max level / M3 so players immediately see peak performance!
}

function renderSkillTabs(skills) {
  if (!skills.length) return '';
  const active = Math.max(0, Math.min(skills.length - 1, Number(state.skillTab) || 0));
  state.skillTab = active;
  return `<div class="segmented skill-tabs" id="skillTabs">${skills.map((skill, idx) => `
    <button type="button" data-skill-tab="${idx}" class="${idx === active ? 'active' : ''}">
      ${skill.iconId ? `<img src="/api/icon/skill/${encodeURIComponent(skill.iconId)}" alt="" loading="lazy" onerror="this.remove()">` : ''}
      <span>S${idx + 1}: ${esc(skill.name || `Skill ${idx + 1}`)}</span>
    </button>`).join('')}</div>`;
}

function renderSkillPanel(skillIndex) {
  const skill = (state.currentSkills || [])[skillIndex];
  if (!skill || !(skill.levels || []).length) return '';
  const levels = skill.levels;
  const levelIndex = skillLevelIndex(skillIndex, levels);
  const level = levels[levelIndex] || {};
  const prevReq = level.cost && level.cost.length ? level : (levels[levelIndex + 1] || null);
  const reqLabel = level.cost && level.cost.length ? level.label : (levels[levelIndex + 1] ? levels[levelIndex + 1].label : '');

  return `
    <div class="skill-panel" data-skill-panel="${skillIndex}">
      <div class="skill-panel-head">
        ${skill.iconId ? `<img class="skill-icon" src="/api/icon/skill/${encodeURIComponent(skill.iconId)}" alt="" loading="lazy" onerror="this.remove()">` : ''}
        <div class="skill-panel-title"><strong>${esc(skill.name || 'Skill')}</strong></div>
        <span class="skill-level-badge" id="skillLevelBadge">Rank ${esc(level.label || '')}</span>
      </div>
      <div class="skill-slider-wrap">
        <input class="skill-slider" id="skillSlider" type="range" min="0" max="${levels.length - 1}" step="1" value="${levelIndex}">
        <div class="slider-ticks">
          ${levels.map((item, idx) => `<button type="button" class="slider-tick ${idx === levelIndex ? 'active' : ''}" data-skill-level="${idx}">${esc(item.label)}</button>`).join('')}
        </div>
      </div>
      <div class="sp-line" id="skillSp">${spChips(level)}</div>
      <div class="skill-desc" id="skillDesc">${level.description_html || esc(level.description_text || '')}</div>
      <div class="req-block">
        <div class="req-title" id="skillReqTitle">${state.lang === 'zh' ? '专精 / 升级材料' : 'Upgrade Materials'}${reqLabel ? ` <span>(${esc(reqLabel)})</span>` : ''}</div>
        <div id="skillReq">${prevReq ? materialChips(prevReq.cost, state.lang === 'zh' ? '无需材料' : 'No materials required') : `<div class="req-empty">${state.lang === 'zh' ? '初始等级' : 'Base level'}</div>`}</div>
      </div>
      <details class="skill-scale">
        <summary>${state.lang === 'zh' ? '展开全等级数值矩阵 (Blackboard)' : 'Blackboard Scaling Matrix'}</summary>
        ${matrixTable(skill, levelIndex)}
      </details>
    </div>`;
}

function updateSkillPanel(skillIndex, levelIndex) {
  const skill = (state.currentSkills || [])[skillIndex];
  if (!skill || !(skill.levels || [])[levelIndex]) return;
  state.skillLevels[skillIndex] = levelIndex;
  const panel = $('#opDetail .skill-panel');
  if (panel) panel.outerHTML = renderSkillPanel(skillIndex);
}

/* ----------------------------------------------------------------- Talents */

function talentCandidates(talent) {
  return (talent.candidates || []).filter((item) => item.name && item.name !== '？？？');
}
function talentPhase(item) {
  const phase = (item.unlockCondition || {}).phase || item.phase || '';
  const m = /PHASE_(\d+)/.exec(phase);
  return m ? Number(m[1]) : 0;
}
function talentRank(item) {
  const cond = item.unlockCondition || {};
  return Number(cond.requiredPotentialRank != null ? cond.requiredPotentialRank : (item.requiredPotentialRank || 0));
}
function pickTalentCandidate(candidates, elite, potential) {
  const maxRank = Math.max(0, potential - 1);
  let best = null;
  candidates.forEach((item) => {
    if (talentPhase(item) > elite) return;
    const rank = talentRank(item);
    if (rank > maxRank) return;
    if (!best || talentPhase(item) > talentPhase(best) || (talentPhase(item) === talentPhase(best) && rank > talentRank(best))) {
      best = item;
    }
  });
  return best;
}

function renderTalentPanels(talents, elite, potential) {
  const zh = state.lang === 'zh';
  return talents.map((talent) => {
    const candidates = talentCandidates(talent);
    const current = pickTalentCandidate(candidates, elite, potential);
    if (!current) {
      const name = (candidates[0] || {}).name || (zh ? '天赋' : 'Talent');
      return `<div class="talent-line talent-locked"><div class="talent-head"><strong>${esc(name)}</strong><small>${zh ? '未解锁' : 'Locked at'} E${elite}</small></div></div>`;
    }
    const html = current.description_html || esc(current.description_text || '');
    return `
      <div class="talent-line">
        <div class="talent-head">
          <strong>${esc(current.name || '')}</strong>
          <small>E${talentPhase(current)} · Pot ${talentRank(current) + 1}</small>
        </div>
        <div class="talent-desc">${html}</div>
      </div>`;
  }).join('');
}

function renderTalentSection(talents) {
  const usable = (talents || []).filter((t) => talentCandidates(t).length);
  if (!usable.length) return '';
  const zh = state.lang === 'zh';
  let maxElite = 0;
  let maxPot = 5;
  usable.forEach((t) => talentCandidates(t).forEach((c) => {
    maxElite = Math.max(maxElite, talentPhase(c));
    maxPot = Math.max(maxPot, talentRank(c) + 1);
  }));
  maxPot = Math.max(5, Math.min(6, maxPot));
  if (state.talentElite == null) state.talentElite = maxElite;

  return `
    <div class="section-title">${zh ? '天赋' : 'Talents'}</div>
    <div class="talent-box">
      <div class="talent-toolbar">
        <div class="talent-group">
          <span class="talent-group-label">Elite</span>
          <div class="talent-seg">${[0, 1, 2].map((p) => `<button type="button" data-talent-elite="${p}" class="${p === state.talentElite ? 'active' : ''}">E${p}</button>`).join('')}</div>
        </div>
        <div class="talent-group">
          <span class="talent-group-label">${zh ? '潜能' : 'Pot'}</span>
          <div class="talent-seg">${Array.from({ length: maxPot }, (_, i) => i + 1).map((r) => `<button type="button" data-talent-pot="${r}" class="${r === state.talentPot ? 'active' : ''}">${r}</button>`).join('')}</div>
        </div>
      </div>
      <div id="talentPanels">${renderTalentPanels(usable, state.talentElite, state.talentPot)}</div>
    </div>`;
}

function updateTalentPanels() {
  $$('[data-talent-elite]').forEach((b) => b.classList.toggle('active', Number(b.dataset.talentElite) === state.talentElite));
  $$('[data-talent-pot]').forEach((b) => b.classList.toggle('active', Number(b.dataset.talentPot) === state.talentPot));
  const panel = $('#talentPanels');
  if (!panel) return;
  const usable = (state.currentTalents || []).filter((t) => talentCandidates(t).length);
  panel.innerHTML = renderTalentPanels(usable, state.talentElite, state.talentPot);
}

/* ------------------------------------------- Modules, Sigils, Summons, Lore */

function renderOperatorSigils(detail) {
  const zh = state.lang === 'zh';
  const items = [];
  if (detail.profession) {
    items.push({ url: operatorIconUrl('profession', detail.profession.toLowerCase()), label: professionLabel(detail.profession), sub: zh ? '职业' : 'Class' });
  }
  const subProf = locField(detail, 'subProfession');
  if (detail.subProfessionId) {
    items.push({ url: operatorIconUrl('subclass', detail.subProfessionId), label: subProf || detail.subProfessionId, sub: zh ? '分支' : 'Branch' });
  }
  const faction = locField(detail, 'faction');
  if (detail.factionId) {
    items.push({ url: operatorIconUrl('faction', detail.factionId), label: faction || detail.factionId, sub: zh ? '阵营' : 'Faction' });
  }
  if (!items.length) return '';
  return `<div class="detail-sigils">${items.map((it) => `
    <div class="detail-sigil">
      <img src="${it.url}" alt="" loading="lazy" onerror="this.remove()">
      <span><em>${esc(it.sub)}</em>${esc(it.label)}</span>
    </div>`).join('')}</div>`;
}

function renderPotentials(detail) {
  const pots = detail.potentials || [];
  if (!pots.length) return '';
  return `<div class="section-title">${state.lang === 'zh' ? '潜能提升' : 'Potentials'}</div>
    <ol class="pot-list">${pots.map((it) => `
      <li>
        <img class="pot-icon" src="/api/icon/potential/${encodeURIComponent(it.index)}" alt="" loading="lazy" onerror="this.remove()">
        <span class="pot-badge">${esc(it.index)}</span>
        <span>${esc(locField(it, 'description'))}</span>
      </li>`).join('')}</ol>`;
}

function renderTrust(detail) {
  const bonuses = (detail.trust && detail.trust.bonuses) || [];
  if (!bonuses.length) return '';
  return `<div class="section-title">${state.lang === 'zh' ? '满信赖加成' : 'Trust Bonus'}</div>
    <div class="bonus-chips">${bonuses.map((it) => `<span class="chip"><b>${esc(locField(it, 'label'))}</b> ${esc(it.value)}</span>`).join('')}</div>`;
}

function moduleStageHtml(stage, index) {
  const trait = state.lang === 'zh' ? (stage.trait_html_zh || stage.trait_html) : (stage.trait_html || stage.trait_html_zh);
  const bonuses = (stage.bonuses || []).map((it) => `<span class="chip"><b>${esc(locField(it, 'label'))}</b> ${esc(it.value)}</span>`).join('');
  return `
    <div class="module-stage ${index === 0 ? 'active' : ''}" data-module-stage="${index}">
      ${trait ? `<div class="module-trait">${trait}</div>` : ''}
      ${bonuses ? `<div class="bonus-chips">${bonuses}</div>` : ''}
      <div class="req-block">
        <div class="req-title">${state.lang === 'zh' ? '解锁材料' : 'Unlock Materials'}</div>
        ${materialChips(stage.cost, state.lang === 'zh' ? '无需材料' : 'No materials required')}
      </div>
    </div>`;
}

function renderModules(detail) {
  const modules = detail.modules || [];
  if (!modules.length) return '';
  const blocks = modules.map((mod, idx) => {
    const stages = mod.stages || [];
    const tabs = stages.map((st, sIdx) => `<button type="button" class="chip ${sIdx === 0 ? 'active' : ''}" data-module-stage-tab="${sIdx}">Stage ${esc(st.level)}</button>`).join('');
    const missions = (mod.missions || []).map((m) => `<li>${esc(locField(m, 'text'))}</li>`).join('');
    const showIcon = String(mod.type || '').toUpperCase() !== 'ORIGINAL';
    return `
      <div class="module-block ${idx === 0 && stages.length ? 'open' : ''}" data-module="${idx}">
        <div class="module-head">
          ${showIcon ? `<img class="module-icon" src="/api/module-icon/${encodeURIComponent(mod.id)}" alt="" onerror="this.remove()">` : ''}
          <span class="module-type">${esc(locField(mod, 'type'))}</span>
          <span class="module-name">${esc(locField(mod, 'name'))}</span>
          <span class="skill-caret">▸</span>
        </div>
        <div class="module-body">
          ${stages.length ? `<div class="chips module-stage-tabs">${tabs}</div>${stages.map(moduleStageHtml).join('')}` : ''}
          ${missions ? `<div class="module-missions"><strong>${state.lang === 'zh' ? '模组任务' : 'Unlock Missions'}</strong><ol>${missions}</ol></div>` : ''}
          ${locField(mod, 'description') ? `<details class="skill-scale"><summary>${state.lang === 'zh' ? '模组文本' : 'Module Lore'}</summary><div class="module-desc">${esc(locField(mod, 'description')).replace(/\n/g, '<br>')}</div></details>` : ''}
        </div>
      </div>`;
  }).join('');
  return `<div class="section-title">${state.lang === 'zh' ? '干员模组' : 'Modules'}</div>${blocks}`;
}

function renderSummons(detail) {
  const summons = detail.summons || [];
  if (!summons.length) return '';
  return `<div class="section-title">${state.lang === 'zh' ? '召唤物 / 装置' : 'Summons & Tokens'}</div>
    <div class="summon-list">${summons.map((it) => `
      <div class="summon-card">
        <div class="summon-icon"><img src="${operatorIconUrl('token', it.id)}" alt="" loading="lazy" onerror="this.remove()"></div>
        <div class="summon-name">
          <strong>${esc(locField(it, 'name'))}</strong>
          <em>HP ${fmtNumber((it.stats || {}).maxHp)} · ATK ${fmtNumber((it.stats || {}).atk)} · DEF ${fmtNumber((it.stats || {}).def)}</em>
        </div>
      </div>`).join('')}</div>`;
}

function renderProfile(detail) {
  const profile = detail.profile || [];
  if (!profile.length) return '';
  return `<div class="profile-list">${profile.map((sec, idx) => `
    <details class="profile-item" ${idx < 2 ? 'open' : ''}>
      <summary>${esc(locField(sec, 'title'))}</summary>
      <div class="profile-text">${(state.lang === 'zh' ? (sec.htmlZh || sec.html) : (sec.html || sec.htmlZh)) || ''}</div>
    </details>`).join('')}</div>`;
}

function bindModuleBlocks(panel) {
  $$('.module-block', panel).forEach((block) => {
    const head = $('.module-head', block);
    if (head) head.addEventListener('click', () => block.classList.toggle('open'));
    const tabs = $$('[data-module-stage-tab]', block);
    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const idx = tab.dataset.moduleStageTab;
        tabs.forEach((t) => t.classList.toggle('active', t === tab));
        $$('[data-module-stage]', block).forEach((p) => p.classList.toggle('active', p.dataset.moduleStage === idx));
      });
    });
  });
}

function localizeSkill(skill) {
  if (state.lang !== 'zh') return skill;
  return {
    ...skill,
    name: skill.nameZh || skill.name,
    levels: (skill.levels || []).map((lv) => ({
      ...lv,
      name: lv.nameZh || lv.name,
      description_html: lv.description_html_zh || lv.description_html,
      description_text: lv.description_text_zh || lv.description_text,
    })),
  };
}

function localizeTalent(talent) {
  if (state.lang !== 'zh') return talent;
  return {
    ...talent,
    candidates: (talent.candidates || []).map((c) => ({
      ...c,
      name: c.nameZh || c.name,
      description_html: c.description_html_zh || c.description_html,
      description_text: c.description_text_zh || c.description_text,
    })),
  };
}

function localizedDetail(detail) {
  if (!detail || state.lang !== 'zh') return detail;
  return {
    ...detail,
    name: detail.nameZh || detail.name,
    description: detail.descriptionZh || detail.description,
    tags: (detail.tagsZh && detail.tagsZh.length) ? detail.tagsZh : detail.tags,
    skills: (detail.skills || []).map(localizeSkill),
    talents: (detail.talents || []).map(localizeTalent),
  };
}

function stepOperator(delta) {
  const ids = state.opFilteredIds.length ? state.opFilteredIds : (state.operators || []).map((o) => o.id);
  if (!ids.length) return;
  const idx = ids.indexOf(state.opActive);
  const nextIdx = idx < 0 ? 0 : (idx + delta + ids.length) % ids.length;
  openOperator(ids[nextIdx]);
}

function closeOperatorDetail() {
  $('#opLayout').classList.remove('show-detail');
  $('#view-operators').classList.remove('detail-open');
  state.opActive = '';
  $$('#opGrid .op-card').forEach((c) => c.classList.remove('active'));
}

function renderOperatorDetail() {
  const detail = state.currentDetail;
  if (!detail) return;
  const panel = $('#opDetail');
  const zh = state.lang === 'zh';
  const display = localizedDetail(detail);
  const release = detail.release || {};
  const skills = (display.skills || []).filter((s) => !s.hidden);
  state.currentSkills = skills;
  state.currentTalents = display.talents || [];
  const talentSection = renderTalentSection(display.talents || []);

  const secondary = [zh ? detail.name : detail.nameZh, detail.appellation]
    .filter((p, i, a) => p && p !== display.name && a.indexOf(p) === i)
    .join(' · ');

  const voiceRows = (detail.voiceActors || [])
    .map((v) => ({ lang: v.lang, name: locField(v, 'name') }))
    .filter((v) => v.name);

  const ids = state.opFilteredIds;
  const posIdx = ids.indexOf(detail.id);
  const posText = posIdx >= 0 ? `${posIdx + 1} / ${ids.length}` : '';

  panel.innerHTML = `
    <div class="detail-stage">
      <section class="detail-visual" id="detailVisual">
        <img class="detail-visual-backdrop" id="detailArtBackdrop" alt="" aria-hidden="true">
        <div class="detail-faction-mark" aria-hidden="true">${esc(locField(detail, 'faction') || professionLabel(detail.profession))}</div>

        <div class="detail-nav-bar">
          <div class="detail-nav-left">
            <button type="button" class="btn ghost small" id="detailBackBtn">← ${zh ? '干员列表' : 'Roster'}</button>
            <button type="button" class="btn ghost small" id="detailPrevOp" title="Previous Operator">‹</button>
            <button type="button" class="btn ghost small" id="detailNextOp" title="Next Operator">›</button>
            ${posText ? `<span class="dim-note">${esc(posText)}</span>` : ''}
          </div>
          <div class="detail-nav-right">
            <button type="button" class="btn ghost small" id="detailZoomReset" title="Scroll wheel to zoom · Drag to pan">100%</button>
            <button type="button" class="btn ghost small" id="detailExpandLb" title="Open Fullscreen Lightbox">⛶ Fullscreen</button>
          </div>
        </div>

        <div class="detail-art" id="detailArt">
          <div class="detail-art-top">
            <div class="segmented detail-art-tabs" id="detailArtTabs"></div>
            <select class="select detail-skin-select hidden" id="detailSkinSelect"></select>
          </div>
          <div class="detail-art-frame" id="detailArtFrame" title="Scroll to zoom · Drag to pan · Click for Lightbox">
            <img id="detailArtImage" alt="" draggable="false">
            <span class="detail-art-empty hidden" id="detailArtEmpty">No artwork available</span>
          </div>
          <div class="detail-art-meta">
            <strong id="detailArtLabel"></strong>
            <span id="detailArtDate"></span>
          </div>
        </div>
      </section>

      <aside class="detail-sidebar" id="detailSidebar">
        <div class="detail-head">
          <div class="detail-top">
            <div class="detail-avatar">
              <img src="/api/avatar/${encodeURIComponent(detail.id)}" alt="" onerror="this.remove()">
            </div>
            <div class="detail-title">
              <div class="stars" style="color:var(--r${detail.stars || 3})">${stars(detail.stars)}</div>
              <h2>${esc(display.name)}</h2>
              <div class="en">${esc(secondary || detail.id)}</div>
              <div class="detail-tags">
                <span class="chip">${esc(positionLabel(detail.position))}</span>
                ${(display.tags || []).map((t) => `<span class="chip">${esc(t)}</span>`).join('')}
              </div>
            </div>
          </div>

          ${renderOperatorSigils(detail)}

          <div class="detail-facts">
            <div><span>${zh ? '画师' : 'Illustrator'}</span><b>${esc(detail.artist || '—')}</b></div>
            <div><span>${zh ? '实装日期' : 'Released'}</span><b>${esc(release.date || '—')}</b></div>
            <div><span>${zh ? '编号' : 'Code'}</span><b>${esc(detail.displayNumber || detail.id)}</b></div>
            <div><span>${zh ? '性别' : 'Gender'}</span><b>${esc(locField(detail, 'gender') || '—')}</b></div>
          </div>

          ${voiceRows.length ? `
            <div class="detail-cv">
              <div class="cv-title">${zh ? '配音 (CV)' : 'Voice Actors'}</div>
              <div class="cv-list">${voiceRows.map((v) => `<div class="cv-row"><span>${esc(v.lang)}</span><b>${esc(v.name)}</b></div>`).join('')}</div>
            </div>` : ''}

          ${(detail.variants || []).length ? `
            <div class="detail-variants">
              <div class="variant-title">${zh ? '异格 / 升变干员' : 'Alternate Forms'}</div>
              <div class="variant-list">${detail.variants.map((v) => `
                <button type="button" class="variant-chip" data-variant="${esc(v.id)}">
                  <img src="/api/avatar/${encodeURIComponent(v.id)}" alt="" loading="lazy" onerror="this.remove()">
                  <div><span>${esc(locField(v, 'name'))}</span><em>${esc(professionLabel(v.profession))}</em></div>
                </button>`).join('')}</div>
            </div>` : ''}
        </div>

        <div class="detail-body">
          <div class="segmented detail-page-tabs" id="detailPageTabs">
            <button type="button" data-detail-tab="info" class="${state.detailTab === 'info' ? 'active' : ''}">${zh ? '作战数据' : 'Combat & Skills'}</button>
            <button type="button" data-detail-tab="profile" class="${state.detailTab === 'profile' ? 'active' : ''}">${zh ? '干员档案' : 'Archive Lore'}</button>
          </div>

          <div class="detail-tab-page ${state.detailTab === 'info' ? 'active' : ''}" data-detail-page="info">
            ${display.description ? `<div class="section-title">${zh ? '职业特性' : 'Trait'}</div><div class="trait-box">${markup(display.description)}</div>` : ''}
            ${renderStatsPanel(detail)}
            ${talentSection}
            <div class="section-title">${zh ? '技能' : 'Skills'}</div>
            ${skills.length ? `${renderSkillTabs(skills)}<div id="skillPanel">${renderSkillPanel(state.skillTab)}</div>` : '<div class="req-empty">No active skills.</div>'}
            ${renderModules(detail)}
            ${renderSummons(detail)}
            ${renderPotentials(detail)}
            ${renderTrust(detail)}
          </div>

          <div class="detail-tab-page ${state.detailTab === 'profile' ? 'active' : ''}" data-detail-page="profile">
            ${renderProfile(detail) || '<div class="req-empty">No archive records available.</div>'}
          </div>
        </div>
      </aside>
    </div>`;

  renderDetailArt();
  bindModuleBlocks(panel);
  wireZoomPanStage(
    $('#detailArtFrame'),
    () => $('#detailArtImage'),
    state.detailZoom,
    () => $('#detailZoomReset'),
    () => { if (state.detailArtEntry) openLightbox(state.detailArtEntry, detailArtEntries()); }
  );
}

async function openOperator(charId) {
  state.opActive = charId;
  state.talentElite = null;
  state.talentPot = 1;
  state.statElite = null;
  state.statLevels = {};
  state.skillTab = 0;
  state.skillLevels = {};
  state.detailArtGroup = 'e2'; // Prefer Elite 2 splash art immediately!
  state.detailArtEntryId = '';
  state.detailArtEntry = null;
  state.detailZoom = { scale: 1, x: 0, y: 0 };

  $$('#opGrid .op-card').forEach((c) => c.classList.toggle('active', c.dataset.id === charId));
  $('#opLayout').classList.add('show-detail');
  $('#view-operators').classList.add('detail-open');
  $('#opDetail').innerHTML = loadingHTML(`Loading ${charId}…`);

  const token = ++state.opDetailToken;
  try {
    const detail = await api('/api/operator/' + encodeURIComponent(charId));
    if (token !== state.opDetailToken) return;
    state.currentDetail = detail;
    renderOperatorDetail();
  } catch (error) {
    if (token !== state.opDetailToken) return;
    $('#opDetail').innerHTML = `<div class="empty-state">Failed to load operator: ${esc(error.message)}</div>`;
  }
}

function detailArtEntries() {
  return (state.currentDetail && state.currentDetail.art) || [];
}

function detailArtGroups() {
  const entries = detailArtEntries();
  return {
    e2: entries.filter((e) => e.kind === 'default' && e.variant === 'e2'),
    skin: entries.filter((e) => e.kind === 'skin'),
    e1: entries.filter((e) => e.kind === 'default' && (e.variant === 'e1' || e.variant === 'e0')),
  };
}

function renderDetailArt() {
  const holder = $('#detailArt');
  if (!holder) return;
  const groups = detailArtGroups();
  const labels = state.lang === 'zh'
    ? { e2: '精英二', skin: '时装', e1: '初始立绘' }
    : { e2: 'Elite 2', skin: 'Skins', e1: 'Base Art' };
  const available = ['e2', 'skin', 'e1'].filter((k) => groups[k].length);
  holder.classList.toggle('hidden', available.length === 0);
  if (!available.length) return;
  $('#detailArtTabs').innerHTML = available.map((k) => `<button type="button" data-detail-art="${k}">${labels[k]}${k === 'skin' ? ` (${groups.skin.length})` : ''}</button>`).join('');
  if (!available.includes(state.detailArtGroup)) state.detailArtGroup = available[0];
  syncDetailArt();
}

function syncDetailArt() {
  const groups = detailArtGroups();
  const active = state.detailArtGroup;
  $$('#detailArtTabs button').forEach((b) => b.classList.toggle('active', b.dataset.detailArt === active));
  const select = $('#detailSkinSelect');
  if (active === 'skin') {
    const skins = groups.skin;
    select.classList.toggle('hidden', skins.length < 2);
    select.innerHTML = skins.map((e) => `<option value="${esc(e.id)}">${esc(e.skinName || e.label)}${e.skinGroupName ? ` · ${esc(e.skinGroupName)}` : ''}</option>`).join('');
    const chosen = skins.find((e) => e.id === state.detailArtEntryId) || skins[0];
    if (chosen) select.value = chosen.id;
    setDetailArtEntry(chosen || null);
  } else {
    select.classList.add('hidden');
    setDetailArtEntry(groups[active][0] || null);
  }
}

function setDetailArtEntry(entry) {
  state.detailArtEntry = entry || null;
  state.detailArtEntryId = entry ? entry.id : '';
  state.detailZoom = { scale: 1, x: 0, y: 0 };
  const img = $('#detailArtImage');
  const backdrop = $('#detailArtBackdrop');
  const empty = $('#detailArtEmpty');
  applyTransform(img, state.detailZoom, $('#detailZoomReset'));

  if (!entry) {
    if (img) { img.removeAttribute('src'); img.classList.remove('loaded'); }
    if (empty) empty.classList.remove('hidden');
    return;
  }
  if (empty) empty.classList.add('hidden');
  img.classList.remove('loaded');
  img.onload = () => img.classList.add('loaded');
  img.onerror = () => {
    // If E2 doesn't exist for a 1-3★ operator, gracefully fall back to Base Art!
    if (state.detailArtGroup === 'e2') {
      const groups = detailArtGroups();
      if (groups.e1.length) {
        state.detailArtGroup = 'e1';
        syncDetailArt();
        return;
      }
    }
    if (empty) { empty.textContent = 'Illustration unavailable'; empty.classList.remove('hidden'); }
  };
  const full = artFullUrl(entry);
  img.src = full;
  if (backdrop) backdrop.src = artThumbUrl(entry, 480);
  $('#detailArtLabel').textContent = entry.kind === 'skin'
    ? `${entry.skinName || entry.label}${entry.skinGroupName ? ` [${entry.skinGroupName}]` : ''}`
    : entry.label;
  $('#detailArtDate').textContent = [entry.artist ? `Illust: ${entry.artist}` : '', entry.dateText].filter(Boolean).join(' · ');
}

/* ==========================================================================
   Tab 02 — Artwork & Event CG Gallery (Rhodes Style & AKGallery)
   ========================================================================== */

function populateArtDropdowns() {
  const entries = state.art || [];
  const brands = new Map();
  const cgGroups = new Map();

  entries.forEach((e) => {
    if (e.kind === 'skin' && e.skinGroupName) {
      brands.set(e.skinGroupName, (brands.get(e.skinGroupName) || 0) + 1);
    }
    if (e.kind === 'cg' && e.charName) {
      cgGroups.set(e.charName, (cgGroups.get(e.charName) || 0) + 1);
    }
  });

  const brandSorted = Array.from(brands.entries()).sort((a, b) => b[1] - a[1] || localeCompare(a[0], b[0]));
  $('#artBrandFilter').innerHTML = `<option value="">All Outfit Brands (${brandSorted.length})</option>` +
    brandSorted.map(([b, c]) => `<option value="${esc(b)}" ${b === state.artBrand ? 'selected' : ''}>${esc(b)} (${c})</option>`).join('');

  const cgSorted = Array.from(cgGroups.entries()).sort((a, b) => b[1] - a[1] || localeCompare(a[0], b[0]));
  $('#artCgGroupFilter').innerHTML = `<option value="">All Story Events (${cgSorted.length})</option>` +
    cgSorted.map(([g, c]) => `<option value="${esc(g)}" ${g === state.artCgGroup ? 'selected' : ''}>${esc(g)} (${c})</option>`).join('');
}

function artSectionAllows(entry) {
  if (state.artSection === 'e2') return entry.kind === 'default' && entry.variant === 'e2' && (entry.stars || 0) >= 4;
  if (state.artSection === 'skins') return entry.kind === 'skin';
  if (state.artSection === 'cg') return entry.kind === 'cg';
  if (state.artSection === 'base') return entry.kind === 'default' && entry.variant === 'e1';
  if (state.artSection === 'chibi') return entry.kind === 'chibi';
  // 'all': skip internal duplicate background layers e1b/e2b and raw chibi sheets
  if (entry.kind === 'chibi') return false;
  if (entry.kind === 'default' && (entry.variant === 'e1b' || entry.variant === 'e2b')) return false;
  if (entry.kind === 'default' && entry.variant === 'e2' && (entry.stars || 0) < 4) return false;
  return true;
}

function syncArtToolbarVisibility() {
  const isSkins = state.artSection === 'skins' || state.artSection === 'all';
  const isCg = state.artSection === 'cg';
  $('#artBrandFilter').classList.toggle('hidden', !isSkins);
  $('#artCgGroupFilter').classList.toggle('hidden', !isCg);

  const grid = $('#artGrid');
  grid.classList.remove('size-sm', 'size-md', 'size-lg');
  grid.classList.add(`size-${state.artSize}`);
  grid.classList.toggle('cg-mode', isCg);
  $$('#artSizeSwitch button').forEach((b) => b.classList.toggle('active', b.dataset.size === state.artSize));

  const hasFilter = Boolean(state.artQuery || state.artBrand || state.artCgGroup);
  $('#artResetBtn').classList.toggle('hidden', !hasFilter);
}

function filterArt() {
  const entries = state.art || [];
  const q = state.artQuery.toLowerCase();
  const rows = entries.filter((entry) => {
    if (!artSectionAllows(entry)) return false;
    if (state.artBrand && state.artSection !== 'cg' && entry.skinGroupName !== state.artBrand) return false;
    if (state.artCgGroup && state.artSection === 'cg' && entry.charName !== state.artCgGroup) return false;
    if (!q) return true;
    return (
      String(entry.charName || '').toLowerCase().includes(q) ||
      String(entry.charNameZh || '').toLowerCase().includes(q) ||
      String(entry.charId || '').toLowerCase().includes(q) ||
      String(entry.label || '').toLowerCase().includes(q) ||
      String(entry.skinName || '').toLowerCase().includes(q) ||
      String(entry.skinGroupName || '').toLowerCase().includes(q) ||
      String(entry.artist || '').toLowerCase().includes(q) ||
      String(entry.cgRel || '').toLowerCase().includes(q)
    );
  });

  if (state.artSort === 'date') {
    rows.sort((a, b) => (b.date || 0) - (a.date || 0) || (b.stars || 0) - (a.stars || 0) || localeCompare(a.charName, b.charName));
  } else if (state.artSort === 'dateAsc') {
    rows.sort((a, b) => (a.date || Infinity) - (b.date || Infinity) || localeCompare(a.charName, b.charName));
  } else if (state.artSort === 'artist') {
    rows.sort((a, b) => {
      const aa = String(a.artist || '').trim();
      const bb = String(b.artist || '').trim();
      if (!aa && bb) return 1;
      if (aa && !bb) return -1;
      return localeCompare(aa, bb) || localeCompare(a.charName, b.charName) || (b.date || 0) - (a.date || 0);
    });
  } else if (state.artSort === 'rarity') {
    rows.sort((a, b) => (b.stars || 0) - (a.stars || 0) || (b.date || 0) - (a.date || 0) || localeCompare(a.charName, b.charName));
  } else {
    rows.sort((a, b) => localeCompare(a.charName, b.charName) || localeCompare(a.label, b.label));
  }
  return rows;
}

function artCard(entry) {
  const badge = artKindLabel(entry);
  const badgeCls = entry.kind === 'skin' ? 'skin' : entry.kind === 'cg' ? 'cg' : entry.kind === 'chibi' ? 'chibi' : (entry.variant === 'e2' ? 'e2' : '');
  const opName = state.lang === 'zh' ? (entry.charNameZh || entry.charName) : entry.charName;
  const title = entry.kind === 'cg'
    ? entry.label
    : (entry.kind === 'skin' ? `${opName} · ${entry.label}` : opName);
  const subLeft = entry.kind === 'skin'
    ? [entry.skinGroupName, entry.artist].filter(Boolean).join(' · ')
    : (entry.kind === 'cg' ? entry.charName : (entry.artist || badge));
  const thumbSize = state.artSize === 'lg' ? 560 : 420;

  return `
    <div class="art-card ${entry.kind === 'cg' ? 'cg' : ''}" data-art-id="${esc(entry.id)}" role="button" tabindex="0">
      <span class="kind-badge ${badgeCls}">${esc(badge)}</span>
      <div class="art-frame">
        <div class="spinner"></div>
        <img loading="lazy" decoding="async" src="${artThumbUrl(entry, thumbSize)}" alt=""
             onload="this.classList.add('loaded');const s=this.parentElement.querySelector('.spinner');if(s)s.remove()"
             onerror="const card=this.closest('.art-card');if(card)card.classList.add('failed');this.remove()">
      </div>
      <div class="art-cap">
        <strong title="${esc(title)}">${esc(title)}</strong>
        <div class="art-cap-meta">
          <span class="brand-link" title="${esc(subLeft)}">${esc(subLeft || '—')}</span>
          <span class="date">${esc(entry.dateText || '')}</span>
        </div>
      </div>
    </div>`;
}

function resetArt() {
  syncArtToolbarVisibility();
  state.artList = filterArt();
  state.artShown = 0;
  $('#artGrid').innerHTML = '';
  $('#artEmpty').classList.toggle('hidden', state.artList.length > 0);
  appendArtBatch();
}

function appendArtBatch() {
  if (state.artShown >= state.artList.length) {
    $('#artMeta').innerHTML = `<b>${state.artList.length}</b> artworks`;
    return;
  }
  const end = Math.min(state.artShown + ART_BATCH, state.artList.length);
  const chunk = state.artList.slice(state.artShown, end);
  $('#artGrid').insertAdjacentHTML('beforeend', chunk.map(artCard).join(''));
  state.artShown = end;
  $('#artMeta').innerHTML = `<b>${state.artList.length}</b> artworks`;
  if (state.artShown < state.artList.length && nearBottom($('#artGrid'))) {
    requestAnimationFrame(appendArtBatch);
  }
}

function nearBottom(el) {
  return el.scrollTop + el.clientHeight >= el.scrollHeight - 700;
}

/* ==========================================================================
   Lightbox (Zoom/Pan, Background Swatches & Operator Profile Jump)
   ========================================================================== */

let lightboxEntry = null;
let lightboxToken = 0;
let lightboxList = null;

function openLightbox(entry, list = null) {
  lightboxEntry = entry;
  lightboxList = Array.isArray(list) && list.length ? list : state.artList;
  const token = ++lightboxToken;
  state.lbZoom = { scale: 1, x: 0, y: 0 };

  const lb = $('#lightbox');
  const img = $('#lbImage');
  const loading = $('#lbLoading');
  lb.classList.remove('hidden');
  img.classList.add('hidden');
  applyTransform(img, state.lbZoom, $('#lbZoomReset'));
  loading.textContent = 'Loading full-resolution PNG…';
  loading.classList.remove('hidden');

  const listRef = lightboxList || [];
  const idx = listRef.findIndex((it) => it.id === entry.id);
  const opName = state.lang === 'zh' ? (entry.charNameZh || entry.charName) : entry.charName;
  $('#lbTitle').textContent = entry.kind === 'cg' ? `${entry.charName} · ${entry.label}` : `${opName} · ${entry.label}`;

  const metaParts = [
    artKindLabel(entry),
    entry.skinGroupName ? `Brand: ${entry.skinGroupName}` : '',
    entry.artist ? `Illustrator: ${entry.artist}` : '',
    entry.dateText || '',
    idx >= 0 ? `${idx + 1} / ${listRef.length}` : '',
  ].filter(Boolean);
  $('#lbSub').textContent = metaParts.join(' · ');

  const openOpBtn = $('#lbOpenOp');
  openOpBtn.classList.toggle('hidden', !entry.charId);
  openOpBtn.dataset.charId = entry.charId || '';

  const canStep = idx >= 0 && listRef.length > 1;
  $('#lbPrev').classList.toggle('hidden', !canStep);
  $('#lbNext').classList.toggle('hidden', !canStep);

  const url = artFullUrl(entry);
  img.onload = () => {
    if (token !== lightboxToken) return;
    loading.classList.add('hidden');
    img.classList.remove('hidden');
  };
  img.onerror = () => {
    if (token !== lightboxToken) return;
    loading.textContent = 'Could not load full-resolution artwork.';
  };
  img.src = url;

  const dl = $('#lbDownload');
  dl.href = artFullUrl(entry, true);
  dl.setAttribute('download', `${entry.charName}_${entry.label}.png`);
}

function stepLightbox(delta) {
  if (!lightboxEntry || !lightboxList || lightboxList.length < 2) return;
  const idx = lightboxList.findIndex((it) => it.id === lightboxEntry.id);
  if (idx < 0) return;
  openLightbox(lightboxList[(idx + delta + lightboxList.length) % lightboxList.length], lightboxList);
}

function closeLightbox() {
  lightboxToken += 1;
  const img = $('#lbImage');
  img.onload = null;
  img.onerror = null;
  img.removeAttribute('src');
  $('#lightbox').classList.add('hidden');
  lightboxEntry = null;
}

/* ==========================================================================
   Tab 03 — Music (2-Column Master–Detail Navigator)
   ========================================================================== */

function allMusicGroups() {
  return (state.music && state.music.groups) || [];
}

function buildMusicYearStrip() {
  const years = Array.from(new Set(allMusicGroups().map((g) => g.year).filter(Boolean))).sort().reverse();
  const html = [`<button type="button" class="year-btn ${state.musicYear === '' ? 'active' : ''}" data-myear="">All</button>`];
  years.forEach((y) => {
    html.push(`<button type="button" class="year-btn ${state.musicYear === y ? 'active' : ''}" data-myear="${esc(y)}">${esc(y)}</button>`);
  });
  $('#musicYears').innerHTML = html.join('');
}

function filteredSidebarGroups() {
  const q = state.musicEventQuery.toLowerCase();
  const groups = allMusicGroups().filter((g) => {
    if (state.musicCat && g.category !== state.musicCat) return false;
    if (state.musicYear && g.year !== state.musicYear) return false;
    if (!q) return true;
    return (
      String(g.name || '').toLowerCase().includes(q) ||
      String(g.id || '').toLowerCase().includes(q) ||
      String(g.folder || '').toLowerCase().includes(q)
    );
  });

  if (state.musicSort === 'dateAsc') {
    groups.sort((a, b) => (a.date || Infinity) - (b.date || Infinity) || localeCompare(a.name, b.name));
  } else if (state.musicSort === 'event') {
    groups.sort((a, b) => localeCompare(a.name, b.name));
  } else {
    groups.sort((a, b) => (b.date || 0) - (a.date || 0) || localeCompare(a.name, b.name));
  }
  return groups;
}

function renderMusicSidebar() {
  const groups = filteredSidebarGroups();
  state.musicNavGroups = groups;

  if (!groups.some((g) => g.id === state.musicSelectedGroupId)) {
    state.musicSelectedGroupId = groups.length ? groups[0].id : '';
  }

  const playingGroupId = state.currentTrack ? (state.currentTrack.eventId || state.currentTrack.folder) : '';
  const nav = $('#musicGroupNav');
  if (!groups.length) {
    nav.innerHTML = '<div class="empty-state">No matching events</div>';
    return;
  }

  nav.innerHTML = groups.map((g) => {
    const active = g.id === state.musicSelectedGroupId && !state.musicQuery && !state.musicRole ? ' active' : '';
    const playingCls = g.id === playingGroupId ? ' playing-group' : '';
    return `
      <button type="button" class="mnav-item${active}${playingCls}" data-mgroup="${esc(g.id)}">
        <div class="mnav-main">
          <strong title="${esc(g.name)}">${esc(g.name)}</strong>
          <small><span>${esc(g.dateText || g.year || 'Archive')}</span> · <span>${esc(g.categoryLabel || '')}</span></small>
        </div>
        <span class="mnav-count">${(g.tracks || []).length}</span>
      </button>`;
  }).join('');
}

function trackRowHTML(track, index, showEventSub = false) {
  const isPlaying = track.id === state.playingId;
  const isLoading = track.id === state.loadingTrackId;
  const role = track.role || 'BGM';
  const sub = showEventSub
    ? `${track.eventName || track.folder} · ${track.base}`
    : `${track.folder}/${track.base}`;

  return `
    <div class="track${isPlaying ? ' playing' : ''}" data-track-id="${esc(track.id)}">
      <span class="track-idx">${String(index + 1).padStart(2, '0')}</span>
      <button type="button" class="play-btn${isLoading ? ' loading' : ''}" data-play="${esc(track.id)}" title="Play track">${isPlaying ? '❚❚' : '▶'}</button>
      <div class="track-main">
        <div class="track-title-row">
          <strong title="${esc(track.name)}">${esc(track.name)}</strong>
          <span class="role-tag role-${esc(role)}">${esc(role)}</span>
        </div>
        <small>${esc(sub)}</small>
      </div>
      <div class="track-actions">
        <a class="btn ghost small" href="/api/music/download/${encodeURIComponent(track.id)}" download title="Download Lossless FLAC">FLAC ↓</a>
      </div>
    </div>`;
}

function findEventRecordForGroup(group) {
  const events = state.events || [];
  if (!events.length || !group) return null;
  const gid = String(group.id || '').toLowerCase();
  const gfolder = String(group.folder || '').toLowerCase();
  const gname = String(group.name || '').toLowerCase();
  return events.find((e) => {
    const eid = String(e.id || '').toLowerCase();
    return eid === gid || eid === gfolder || (gname && String(e.name || '').toLowerCase() === gname);
  }) || null;
}

function findDebutOperatorsForWindow(startTs, endTs) {
  const ops = state.operators || [];
  if (!ops.length || !startTs) return [];
  // Operators debuted within [-2 days, +5 days] of event launch
  const winStart = startTs - 2 * 86400;
  const winEnd = Math.max(startTs + 5 * 86400, endTs ? Math.min(endTs, startTs + 7 * 86400) : startTs + 5 * 86400);
  return ops
    .filter((o) => !o.isNotObtainable && !o.modeOnly && o.release && o.release.timestamp >= winStart && o.release.timestamp <= winEnd)
    .sort((a, b) => (b.stars || 0) - (a.stars || 0) || localeCompare(a.name, b.name))
    .slice(0, 8);
}

function findMatchingMusicGroup(event) {
  const groups = allMusicGroups();
  if (!groups.length) return null;
  const eid = String(event.id || '').toLowerCase();
  const ename = String(event.name || '').toLowerCase();
  return groups.find((g) => String(g.id || '').toLowerCase() === eid || String(g.folder || '').toLowerCase() === eid || (ename && String(g.name || '').toLowerCase() === ename)) || null;
}

function findMatchingCgGroup(nameEn, nameZh = '') {
  const arts = state.art || [];
  if (!arts.length) return null;
  const ename = String(nameEn || '').toLowerCase();
  const ezh = String(nameZh || '').toLowerCase();
  if (!ename && !ezh) return null;
  const hit = arts.find((a) => a.kind === 'cg' && a.charName && (
    (ename && a.charName.toLowerCase() === ename) ||
    (ezh && a.charName.toLowerCase() === ezh) ||
    (ename.length > 5 && a.charName.toLowerCase().includes(ename))
  ));
  return hit ? hit.charName : null;
}

function renderAllEventsInMusicStage() {
  const stage = $('#musicList');
  const q = (state.musicQuery || state.musicEventQuery).toLowerCase();
  const catMap = { cc: 'challenge' };
  const targetCat = catMap[state.musicCat] || state.musicCat;

  const events = (state.events || []).filter((ev) => {
    if (ev.isMinor) return false;
    if (targetCat && targetCat !== 'system' && ev.category !== targetCat) return false;
    if (state.musicYear && ev.year !== state.musicYear) return false;
    if (!q) return true;
    return (
      String(ev.name || '').toLowerCase().includes(q) ||
      String(ev.nameZh || '').toLowerCase().includes(q) ||
      String(ev.id || '').toLowerCase().includes(q)
    );
  });

  if (state.musicSort === 'dateAsc') events.sort((a, b) => (a.start || 0) - (b.start || 0));
  else if (state.musicSort === 'event') events.sort((a, b) => localeCompare(a.name, b.name));

  const now = Date.now() / 1000;
  const byYear = new Map();
  events.forEach((ev) => {
    const y = ev.year || 'Archive';
    if (!byYear.has(y)) byYear.set(y, []);
    byYear.get(y).push(ev);
  });

  const sections = [];
  byYear.forEach((list, year) => {
    const cards = list.map((ev) => {
      const ongoing = ev.start <= now && ev.end && ev.end > now;
      const title = state.lang === 'zh' ? (ev.nameZh || ev.name) : ev.name;
      const sub = state.lang === 'zh'
        ? (ev.name && ev.name !== title ? ev.name : '')
        : (ev.nameZh && ev.nameZh !== title ? ev.nameZh : '');
      const mGroup = findMatchingMusicGroup(ev);
      const cgGroup = findMatchingCgGroup(ev.name, ev.nameZh);
      const debutOps = findDebutOperatorsForWindow(ev.start, ev.end);
      const dur = ev.durationDays ? ` · ${ev.durationDays}d` : '';
      const coverUrl = `/api/event-cover?name=${encodeURIComponent(ev.name || '')}&alt=${encodeURIComponent(ev.nameZh || '')}&id=${encodeURIComponent(ev.id || '')}`;

      return `
        <div class="event-card${ongoing ? ' ongoing' : ''}">
          <img class="event-card-bg" src="${coverUrl}" alt="" loading="lazy" onerror="this.remove()">
          <div class="event-card-top">
            <div>
              <h3>${esc(title || ev.id)}</h3>
              ${sub ? `<p class="event-subname">${esc(sub)}</p>` : ''}
            </div>
            <div class="event-badges">
              ${ongoing ? '<span class="chip ok">Live</span>' : ''}
              <span class="cat-pill cat-${esc(ev.category || 'sidestory')}">${esc(ev.categoryLabel || 'Event')}</span>
            </div>
          </div>
          ${debutOps.length ? `
            <div class="patch-ops">
              ${debutOps.map((op) => `
                <button type="button" class="patch-op-btn" data-op="${esc(op.id)}" data-stars="${op.stars || 3}">
                  <img src="/api/avatar/${encodeURIComponent(op.id)}" alt="" loading="lazy" onerror="this.remove()">
                  <i>${stars(op.stars)}</i>
                  <span>${esc(locField(op, 'name'))}</span>
                </button>`).join('')}
            </div>` : ''}
          <div class="event-card-foot">
            <span class="event-dates">${esc(ev.startText || 'Unknown')}${ev.endText ? ` → ${esc(ev.endText)}` : ''}${esc(dur)}</span>
            <div class="event-links">
              ${mGroup ? `<button type="button" class="btn ghost small" data-select-album="${esc(mGroup.id)}">🎵 OST (${(mGroup.tracks || []).length})</button>` : ''}
              ${cgGroup ? `<button type="button" class="btn ghost small" data-jump-cg="${esc(cgGroup)}">🖼 CG</button>` : ''}
            </div>
          </div>
        </div>`;
    }).join('');
    sections.push(`<div class="year-divider">${esc(year)}</div><div class="event-grid">${cards}</div>`);
  });

  stage.innerHTML = sections.join('');
  $('#musicEmpty').classList.toggle('hidden', events.length > 0);
  $('#musicMeta').innerHTML = `<b>${events.length}</b> content events`;
}

function renderMusicDetailPane() {
  const stage = $('#musicList');
  $('#musicRoleFilter').classList.toggle('hidden', state.musicMode === 'timeline');

  if (state.musicMode === 'timeline') {
    renderAllEventsInMusicStage();
    return;
  }

  const q = state.musicQuery.toLowerCase();
  const roleFilter = state.musicRole;

  // Global Track Search / Role Filter mode
  if (q || roleFilter) {
    let tracks = allMusicGroups().flatMap((g) => g.tracks || []).filter((t) => {
      if (state.musicCat && t.category !== state.musicCat) return false;
      if (state.musicYear && t.year !== state.musicYear) return false;
      if (roleFilter && t.role !== roleFilter) return false;
      if (!q) return true;
      return (
        String(t.name || '').toLowerCase().includes(q) ||
        String(t.base || '').toLowerCase().includes(q) ||
        String(t.eventName || '').toLowerCase().includes(q) ||
        String(t.folder || '').toLowerCase().includes(q)
      );
    });

    if (state.musicSort === 'name') tracks.sort((a, b) => localeCompare(a.name, b.name));
    else if (state.musicSort === 'dateAsc') tracks.sort((a, b) => (a.date || 0) - (b.date || 0));

    $('#musicMeta').innerHTML = `<b>${tracks.length}</b> matching tracks`;
    $('#musicEmpty').classList.toggle('hidden', tracks.length > 0);
    stage.innerHTML = tracks.length
      ? `<div class="track-grid">${tracks.slice(0, 250).map((t, idx) => trackRowHTML(t, idx, true)).join('')}</div>`
      : '';
    return;
  }

  // Selected Single Event Album View (Enriched with Event Dates, Debut Operators & CG Link!)
  const group = state.musicNavGroups.find((g) => g.id === state.musicSelectedGroupId) || state.musicNavGroups[0];
  if (!group) {
    stage.innerHTML = '';
    $('#musicEmpty').classList.remove('hidden');
    $('#musicMeta').textContent = '0 tracks';
    return;
  }
  $('#musicEmpty').classList.add('hidden');
  const tracks = (group.tracks || []).slice();
  if (state.musicSort === 'name') tracks.sort((a, b) => localeCompare(a.name, b.name));

  const totalNavTracks = state.musicNavGroups.reduce((s, g) => s + (g.tracks || []).length, 0);
  $('#musicMeta').innerHTML = `<b>${state.musicNavGroups.length}</b> albums · <b>${totalNavTracks}</b> tracks`;

  const evRec = findEventRecordForGroup(group);
  const startTs = (evRec && evRec.start) || group.date || 0;
  const endTs = (evRec && evRec.end) || 0;
  const dateRange = evRec
    ? `${evRec.startText || group.dateText}${evRec.endText ? ` → ${evRec.endText}` : ''}${evRec.durationDays ? ` (${evRec.durationDays}d)` : ''}`
    : (group.dateText || 'Archive');
  const zhSub = evRec && evRec.nameZh && evRec.nameZh !== group.name ? evRec.nameZh : '';
  const debutOps = group.category !== 'system' ? findDebutOperatorsForWindow(startTs, endTs) : [];
  const cgGroup = findMatchingCgGroup(group.name, zhSub);
  const coverUrl = `/api/event-cover?name=${encodeURIComponent(group.name || '')}&alt=${encodeURIComponent((evRec && evRec.nameZh) || zhSub || '')}&id=${encodeURIComponent(group.id || '')}`;

  stage.innerHTML = `
    <div class="album-hero">
      <img class="album-hero-bg" src="${coverUrl}" alt="" onerror="this.remove()">
      <div class="album-hero-info">
        <span class="cat-pill cat-${esc(group.category === 'cc' ? 'challenge' : (group.category === 'system' ? 'minor' : group.category))}">${esc(group.categoryLabel || 'OST')}</span>
        <h2>${esc(group.name)}${zhSub ? ` <small style="color:var(--muted);font-weight:500;font-size:14px">· ${esc(zhSub)}</small>` : ''}</h2>
        <div class="album-hero-meta">
          <span>${esc(dateRange)}</span>
          <span>·</span>
          <span><b>${tracks.length}</b> BGM tracks</span>
          <span>·</span>
          <code>${esc(group.folder || group.id)}</code>
        </div>
        ${debutOps.length ? `
          <div class="album-hero-ops">
            <span class="ops-label">${state.lang === 'zh' ? '同期实装干员:' : 'Debut Operators:'}</span>
            ${debutOps.map((op) => `
              <button type="button" class="patch-op-btn" data-op="${esc(op.id)}" data-stars="${op.stars || 3}">
                <img src="/api/avatar/${encodeURIComponent(op.id)}" alt="" loading="lazy" onerror="this.remove()">
                <i>${stars(op.stars)}</i>
                <span>${esc(locField(op, 'name'))}</span>
              </button>`).join('')}
          </div>` : ''}
      </div>
      <div class="album-hero-actions">
        ${cgGroup ? `<button type="button" class="btn ghost" data-jump-cg="${esc(cgGroup)}">🖼 View Event CGs</button>` : ''}
        <button type="button" class="btn primary" id="playAlbumBtn">▶ Play Album</button>
      </div>
    </div>
    <div class="track-grid">${tracks.map((t, idx) => trackRowHTML(t, idx, false)).join('')}</div>
  `;
}

function refreshMusicWorkspace() {
  renderMusicSidebar();
  renderMusicDetailPane();
}

function activePlaybackList() {
  const q = state.musicQuery.toLowerCase();
  if (q || state.musicRole) {
    return allMusicGroups().flatMap((g) => g.tracks || []).filter((t) => {
      if (state.musicRole && t.role !== state.musicRole) return false;
      if (!q) return true;
      return String(t.name || '').toLowerCase().includes(q) || String(t.eventName || '').toLowerCase().includes(q);
    });
  }
  const group = allMusicGroups().find((g) => g.id === state.musicSelectedGroupId);
  return group ? (group.tracks || []) : allMusicGroups().flatMap((g) => g.tracks || []);
}

function stepTrack(delta) {
  const list = activePlaybackList();
  if (!list.length) return;
  let idx = state.currentTrack ? list.findIndex((t) => t.id === state.currentTrack.id) : -1;
  if (idx < 0) idx = delta > 0 ? -1 : 0;
  playTrack(list[(idx + delta + list.length) % list.length]);
}

function playTrack(track) {
  const audio = $('#playerAudio');
  // Toggle pause/resume if clicking the same playing track
  if (state.playingId === track.id && audio.getAttribute('src')) {
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
    return;
  }

  $('#playerBar').classList.remove('hidden');
  $('#playerName').textContent = track.name || track.base;
  $('#playerSub').textContent = `${track.eventName || track.folder}${track.dateText ? ' · ' + track.dateText : ''} (preparing FLAC…)`;
  const dl = $('#playerDownload');
  dl.href = '/api/music/download/' + encodeURIComponent(track.id);
  dl.setAttribute('download', `${track.name || track.id}.flac`);

  state.currentTrack = track;
  state.playingId = track.id;
  state.loadingTrackId = track.id;
  renderMusicSidebar();
  renderMusicDetailPane();

  audio.src = '/api/music/stream/' + encodeURIComponent(track.id);
  audio.play().catch(() => {});
}

function stopPlayer() {
  const audio = $('#playerAudio');
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
  state.playingId = '';
  state.loadingTrackId = '';
  state.currentTrack = null;
  $('#playerBar').classList.add('hidden');
  if (state.music) refreshMusicWorkspace();
}

/* ==========================================================================
   System Diagnostics & Hot-Update Modal
   ========================================================================== */

function fmtBytes(bytes) {
  const n = Number(bytes || 0);
  if (n >= 1024 ** 3) return (n / (1024 ** 3)).toFixed(2) + ' GB';
  return (n / (1024 ** 2)).toFixed(2) + ' MB';
}

function openHotUpdateModal() {
  state.huModalOpen = true;
  $('#huModal').classList.remove('hidden');
  void refreshHotUpdateModal(false);
}

function closeHotUpdateModal() {
  state.huModalOpen = false;
  $('#huModal').classList.add('hidden');
}

async function refreshHotUpdateModal(forceRemote = false) {
  const endpoint = forceRemote ? '/api/hotupdate/check' : '/api/hotupdate/status';
  const method = forceRemote ? 'POST' : 'GET';
  const data = await api(endpoint, { method });
  state.huData = data;
  renderHotUpdateModal(data);
  return data;
}

function renderHotUpdateModal(data) {
  if (!data) return;
  const apk = data.apk || {};
  $('#huOnDemandToggle').checked = Boolean(data.on_demand);

  $('#huMeta').innerHTML = [
    `<div>Platform: <strong>${esc(data.platform || 'Android')} (${esc(apk.channel || 'bilibili')})</strong></div>`,
    `<div>Client Ver: <strong>${esc(data.remote_client_version || '2.8.01')}</strong></div>`,
    `<div>Local Res: <strong>${esc(data.local_res_version || 'base')}</strong></div>`,
    `<div>Remote Res: <strong>${esc(data.remote_res_version || 'Click Check CDN')}</strong></div>`,
    `<div>AB Folder: <strong title="${esc(data.asset_root || '')}">${esc(data.asset_root ? data.asset_root.split(/[\\/]/).slice(-3).join('/') : 'Not set')}</strong></div>`,
    `<div>Stale Old-Hash Files: <strong>${Number(data.stale_count || 0)}</strong></div>`,
  ].join('');

  const job = data.job || {};
  const box = $('#huProgressBox');
  if (job.running || (job.phase && job.phase !== 'idle')) {
    box.classList.remove('hidden');
    const pct = job.total ? Math.min(100, Math.round((job.done * 100) / job.total)) : (job.running ? 5 : 100);
    $('#huProgressPhase').textContent = `[${job.phase || 'sync'}] Profile: ${job.profile || '—'}`;
    $('#huProgressStats').textContent = `${job.done || 0}/${job.total || 0} (${pct}%) · ${fmtBytes(job.bytesDownloaded)} / ${fmtBytes(job.bytesTotal)} · ${job.speedMBps || 0} MB/s`;
    $('#huProgressFill').style.width = `${pct}%`;
    $('#huProgressFile').textContent = job.currentFile || (job.errors && job.errors.length ? `Errors: ${job.errors.length}` : 'Done');
    $('#huCancelBtn').classList.toggle('hidden', !job.running);
  } else {
    box.classList.add('hidden');
  }

  const profiles = data.profiles || {};
  const keys = Object.keys(profiles);
  if (!keys.length) {
    $('#huProfiles').innerHTML = '<div class="empty-state">Click "Check CDN" to load live Hypergryph Android hot-update profiles.</div>';
    return;
  }
  $('#huProfiles').innerHTML = keys.map((key) => {
    const item = profiles[key];
    const doneAll = item.missingCount === 0;
    return `
      <div class="hu-card">
        <div>
          <div class="hu-card-top">
            <strong>${esc(key)}</strong>
            <span>${item.presentCount} / ${item.targetCount}</span>
          </div>
          <p>${esc(item.description || '')}</p>
        </div>
        <div class="hu-card-foot">
          <span>${doneAll ? 'Up to date' : `${item.missingCount} missing (${fmtBytes(item.downloadBytes)})`}</span>
          <button class="btn small ${doneAll ? 'ghost' : 'primary'}" data-hu-profile="${esc(key)}" ${job.running ? 'disabled' : ''}>
            ${doneAll ? 'Verify' : 'Sync'}
          </button>
        </div>
      </div>`;
  }).join('');
}

/* ==========================================================================
   Event Wiring
   ========================================================================== */

function wireEvents() {
  // Header Navigation & Language
  $('#tabBar').addEventListener('click', (ev) => {
    const tab = ev.target.closest('.tab');
    if (tab) setTab(tab.dataset.tab);
  });

  $('#globalLangSwitch').addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-global-lang]');
    if (btn) setGlobalLanguage(btn.dataset.globalLang);
  });

  // Operators Filters & View Mode
  $('#opViewMode').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-opmode]');
    if (!btn) return;
    state.opViewMode = btn.dataset.opmode;
    $$('#opViewMode button').forEach((b) => b.classList.toggle('active', b === btn));
    renderOperators();
  });

  $('#opSearch').addEventListener('input', debounce((ev) => {
    state.opQuery = ev.target.value.trim();
    renderOperators();
  }));
  $('#opSubProf').addEventListener('change', (ev) => {
    state.opSubProf = ev.target.value;
    renderOperators();
  });
  $('#opFaction').addEventListener('change', (ev) => {
    state.opFaction = ev.target.value;
    renderOperators();
  });
  $('#opSort').addEventListener('change', (ev) => {
    state.opSort = ev.target.value;
    renderOperators();
  });
  $('#opHideMode').addEventListener('change', (ev) => {
    state.opHideMode = Boolean(ev.target.checked);
    buildProfessionChips();
    populateOperatorDropdowns();
    renderOperators();
  });
  $('#opProfessions').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-prof]');
    if (!btn) return;
    state.opProfession = btn.dataset.prof;
    state.opSubProf = '';
    buildProfessionChips();
    populateOperatorDropdowns();
    renderOperators();
  });
  $('#opRarities').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-stars]');
    if (!btn) return;
    const next = Number(btn.dataset.stars) || 0;
    state.opStars = state.opStars === next ? 0 : next;
    buildRarityChips();
    renderOperators();
  });
  $('#opPositions').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-pos]');
    if (!btn) return;
    state.opPos = btn.dataset.pos;
    $$('#opPositions button').forEach((b) => b.classList.toggle('active', b === btn));
    renderOperators();
  });
  $('#opResetBtn').addEventListener('click', () => {
    state.opQuery = '';
    state.opProfession = '';
    state.opSubProf = '';
    state.opFaction = '';
    state.opStars = 0;
    state.opPos = '';
    state.opHideMode = true;
    $('#opSearch').value = '';
    $('#opHideMode').checked = true;
    $$('#opPositions button').forEach((b) => b.classList.toggle('active', b.dataset.pos === ''));
    buildProfessionChips();
    buildRarityChips();
    populateOperatorDropdowns();
    renderOperators();
  });

  $('#opGrid').addEventListener('click', (ev) => {
    const patchOp = ev.target.closest('[data-op]');
    if (patchOp) {
      openOperator(patchOp.dataset.op);
      return;
    }
    const card = ev.target.closest('.op-card');
    if (card) openOperator(card.dataset.id);
  });

  // Operator Detail Interactions
  $('#opDetail').addEventListener('click', (ev) => {
    if (ev.target.closest('#detailBackBtn')) { closeOperatorDetail(); return; }
    if (ev.target.closest('#detailPrevOp')) { stepOperator(-1); return; }
    if (ev.target.closest('#detailNextOp')) { stepOperator(1); return; }
    if (ev.target.closest('#detailZoomReset')) {
      state.detailZoom = { scale: 1, x: 0, y: 0 };
      applyTransform($('#detailArtImage'), state.detailZoom, $('#detailZoomReset'));
      return;
    }
    if (ev.target.closest('#detailExpandLb')) {
      if (state.detailArtEntry) openLightbox(state.detailArtEntry, detailArtEntries());
      return;
    }
    const variant = ev.target.closest('[data-variant]');
    if (variant) { openOperator(variant.dataset.variant); return; }

    const statElite = ev.target.closest('[data-stat-elite]');
    if (statElite && state.currentDetail) {
      state.statElite = Number(statElite.dataset.statElite);
      const panel = $('#statPanel');
      if (panel) panel.innerHTML = statPanelInner(state.currentDetail);
      return;
    }
    const skillTab = ev.target.closest('[data-skill-tab]');
    if (skillTab) {
      state.skillTab = Number(skillTab.dataset.skillTab) || 0;
      $$('#skillTabs [data-skill-tab]').forEach((b) => b.classList.toggle('active', Number(b.dataset.skillTab) === state.skillTab));
      const panel = $('#skillPanel');
      if (panel) panel.innerHTML = renderSkillPanel(state.skillTab);
      return;
    }
    const skillLevel = ev.target.closest('[data-skill-level]');
    if (skillLevel) {
      const panel = skillLevel.closest('.skill-panel');
      if (panel) updateSkillPanel(Number(panel.dataset.skillPanel), Number(skillLevel.dataset.skillLevel));
      return;
    }
    const tElite = ev.target.closest('[data-talent-elite]');
    if (tElite) { state.talentElite = Number(tElite.dataset.talentElite) || 0; updateTalentPanels(); return; }
    const tPot = ev.target.closest('[data-talent-pot]');
    if (tPot) { state.talentPot = Number(tPot.dataset.talentPot) || 1; updateTalentPanels(); return; }

    const pageTab = ev.target.closest('[data-detail-tab]');
    if (pageTab) {
      state.detailTab = pageTab.dataset.detailTab;
      $$('#detailPageTabs [data-detail-tab]').forEach((b) => b.classList.toggle('active', b.dataset.detailTab === state.detailTab));
      $$('.detail-tab-page', $('#opDetail')).forEach((p) => p.classList.toggle('active', p.dataset.detailPage === state.detailTab));
      return;
    }
    const artTab = ev.target.closest('[data-detail-art]');
    if (artTab) {
      state.detailArtGroup = artTab.dataset.detailArt;
      state.detailArtEntryId = '';
      syncDetailArt();
    }
  });

  $('#opDetail').addEventListener('input', (ev) => {
    if (ev.target.id === 'statLevelRange' && state.currentDetail) {
      const entry = (state.currentDetail.stats || []).find((s) => s.phase === Number(state.statElite));
      if (entry) {
        state.statLevels[entry.phase] = Number(ev.target.value);
        updateStatReadout(state.currentDetail);
      }
      return;
    }
    if (ev.target.classList.contains('skill-slider')) {
      const panel = ev.target.closest('.skill-panel');
      if (panel) updateSkillPanel(Number(panel.dataset.skillPanel), Number(ev.target.value));
    }
  });

  $('#opDetail').addEventListener('change', (ev) => {
    if (ev.target.id === 'detailSkinSelect') {
      const entry = detailArtGroups().skin.find((s) => s.id === ev.target.value);
      if (entry) setDetailArtEntry(entry);
    }
  });

  $('#opDetail').addEventListener('contextmenu', (ev) => {
    if (ev.target.closest('#detailArtFrame') && state.detailArtEntry) {
      ev.preventDefault();
      copyImage(artFullUrl(state.detailArtEntry));
    }
  });

  // Artwork Gallery
  $('#artSections').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-section]');
    if (!btn) return;
    state.artSection = btn.dataset.section;
    $$('#artSections button').forEach((b) => b.classList.toggle('active', b === btn));
    resetArt();
  });
  $('#artSearch').addEventListener('input', debounce((ev) => {
    state.artQuery = ev.target.value.trim();
    resetArt();
  }));
  $('#artBrandFilter').addEventListener('change', (ev) => {
    state.artBrand = ev.target.value;
    resetArt();
  });
  $('#artCgGroupFilter').addEventListener('change', (ev) => {
    state.artCgGroup = ev.target.value;
    resetArt();
  });
  $('#artSort').addEventListener('change', (ev) => {
    state.artSort = ev.target.value;
    resetArt();
  });
  $('#artSizeSwitch').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-size]');
    if (!btn) return;
    state.artSize = btn.dataset.size;
    try { localStorage.setItem(ART_SIZE_KEY, state.artSize); } catch (_) {}
    resetArt();
  });
  $('#artResetBtn').addEventListener('click', () => {
    state.artQuery = '';
    state.artBrand = '';
    state.artCgGroup = '';
    $('#artSearch').value = '';
    $('#artBrandFilter').value = '';
    $('#artCgGroupFilter').value = '';
    resetArt();
  });

  $('#artGrid').addEventListener('click', (ev) => {
    const card = ev.target.closest('.art-card');
    if (!card) return;
    const entry = state.artList.find((it) => it.id === card.dataset.artId) || (state.art || []).find((it) => it.id === card.dataset.artId);
    if (!entry) return;
    if (entry.kind === 'chibi') {
      const opName = state.lang === 'zh' ? (entry.charNameZh || entry.charName) : entry.charName;
      openSpineViewer(entry.charId, opName);
      return;
    }
    openLightbox(entry, state.artList);
  });
  $('#artGrid').addEventListener('contextmenu', (ev) => {
    const card = ev.target.closest('.art-card');
    if (!card) return;
    const entry = (state.art || []).find((it) => it.id === card.dataset.artId);
    if (entry) { ev.preventDefault(); copyImage(artFullUrl(entry)); }
  });
  $('#artGrid').addEventListener('scroll', () => {
    if (nearBottom($('#artGrid'))) appendArtBatch();
  });

  // Lightbox Controls + Zoom/Pan
  wireZoomPanStage($('#lbStage'), () => $('#lbImage'), state.lbZoom, () => $('#lbZoomReset'));

  $('#lbZoomIn').addEventListener('click', () => {
    state.lbZoom.scale = Math.min(5, state.lbZoom.scale * 1.25);
    applyTransform($('#lbImage'), state.lbZoom, $('#lbZoomReset'));
  });
  $('#lbZoomOut').addEventListener('click', () => {
    state.lbZoom.scale = Math.max(1, state.lbZoom.scale / 1.25);
    applyTransform($('#lbImage'), state.lbZoom, $('#lbZoomReset'));
  });
  $('#lbZoomReset').addEventListener('click', () => {
    state.lbZoom = { scale: 1, x: 0, y: 0 };
    applyTransform($('#lbImage'), state.lbZoom, $('#lbZoomReset'));
  });
  $('#lbOpenOp').addEventListener('click', (ev) => {
    const charId = ev.currentTarget.dataset.charId;
    if (!charId) return;
    closeLightbox();
    setTab('operators');
    ensureOperators().then(() => openOperator(charId));
  });
  $('#lbCopyBtn').addEventListener('click', () => {
    if (lightboxEntry) copyImage(artFullUrl(lightboxEntry));
  });
  $('#lbClose').addEventListener('click', closeLightbox);
  $('#lbPrev').addEventListener('click', () => stepLightbox(-1));
  $('#lbNext').addEventListener('click', () => stepLightbox(1));
  $('#lightbox').addEventListener('contextmenu', (ev) => {
    if (lightboxEntry) { ev.preventDefault(); copyImage(artFullUrl(lightboxEntry)); }
  });

  // Music Master-Detail Controls
  $('#musicEventSearch').addEventListener('input', debounce((ev) => {
    state.musicEventQuery = ev.target.value.trim();
    refreshMusicWorkspace();
  }, 100));
  $('#musicCats').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-mcat]');
    if (!btn) return;
    state.musicCat = btn.dataset.mcat;
    $$('#musicCats button').forEach((b) => b.classList.toggle('active', b === btn));
    refreshMusicWorkspace();
  });
  $('#musicYears').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-myear]');
    if (!btn) return;
    state.musicYear = btn.dataset.myear;
    $$('#musicYears button').forEach((b) => b.classList.toggle('active', b === btn));
    refreshMusicWorkspace();
  });
  $('#musicGroupNav').addEventListener('click', (ev) => {
    const item = ev.target.closest('[data-mgroup]');
    if (!item) return;
    state.musicSelectedGroupId = item.dataset.mgroup;
    if (state.musicMode !== 'albums') {
      state.musicMode = 'albums';
      $$('#musicModeSwitch button').forEach((b) => b.classList.toggle('active', b.dataset.mmode === 'albums'));
    }
    if (state.musicQuery || state.musicRole) {
      state.musicQuery = '';
      state.musicRole = '';
      $('#musicSearch').value = '';
      $('#musicRoleFilter').value = '';
    }
    refreshMusicWorkspace();
    $('#musicList').scrollTop = 0;
  });

  $('#musicModeSwitch').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-mmode]');
    if (!btn) return;
    state.musicMode = btn.dataset.mmode;
    $$('#musicModeSwitch button').forEach((b) => b.classList.toggle('active', b === btn));
    renderMusicDetailPane();
  });

  $('#musicSearch').addEventListener('input', debounce((ev) => {
    state.musicQuery = ev.target.value.trim();
    renderMusicSidebar();
    renderMusicDetailPane();
  }));
  $('#musicRoleFilter').addEventListener('change', (ev) => {
    state.musicRole = ev.target.value;
    renderMusicSidebar();
    renderMusicDetailPane();
  });
  $('#musicSort').addEventListener('change', (ev) => {
    state.musicSort = ev.target.value;
    refreshMusicWorkspace();
  });

  $('#musicList').addEventListener('click', (ev) => {
    if (ev.target.closest('#playAlbumBtn')) {
      const list = activePlaybackList();
      if (list.length) playTrack(list[0]);
      return;
    }
    const opBtn = ev.target.closest('[data-op]');
    if (opBtn) {
      const charId = opBtn.dataset.op;
      setTab('operators');
      ensureOperators().then(() => openOperator(charId));
      return;
    }
    const selAlbum = ev.target.closest('[data-select-album]');
    if (selAlbum) {
      state.musicSelectedGroupId = selAlbum.dataset.selectAlbum;
      state.musicMode = 'albums';
      $$('#musicModeSwitch button').forEach((b) => b.classList.toggle('active', b.dataset.mmode === 'albums'));
      refreshMusicWorkspace();
      $('#musicList').scrollTop = 0;
      return;
    }
    const jumpCg = ev.target.closest('[data-jump-cg]');
    if (jumpCg) {
      const cgName = jumpCg.dataset.jumpCg;
      setTab('art');
      ensureArt().then(() => {
        state.artSection = 'cg';
        state.artCgGroup = cgName;
        $$('#artSections button').forEach((b) => b.classList.toggle('active', b.dataset.section === 'cg'));
        populateArtDropdowns();
        resetArt();
      });
      return;
    }
    const playBtn = ev.target.closest('[data-play]');
    if (!playBtn) return;
    const track = allMusicGroups().flatMap((g) => g.tracks || []).find((t) => t.id === playBtn.dataset.play);
    if (track) playTrack(track);
  });

  const audio = $('#playerAudio');
  audio.addEventListener('playing', () => {
    state.loadingTrackId = '';
    if (state.currentTrack) {
      $('#playerSub').textContent = `${state.currentTrack.eventName || state.currentTrack.folder}${state.currentTrack.dateText ? ' · ' + state.currentTrack.dateText : ''}`;
    }
    $$('#musicList .play-btn.loading').forEach((b) => b.classList.remove('loading'));
  });
  audio.addEventListener('error', () => {
    state.loadingTrackId = '';
    $$('#musicList .play-btn.loading').forEach((b) => b.classList.remove('loading'));
    if (audio.getAttribute('src')) toast('Audio extraction failed. Check FFmpeg / CDN connection.', true);
  });
  audio.addEventListener('ended', () => stepTrack(1));
  $('#playerPrev').addEventListener('click', () => stepTrack(-1));
  $('#playerNext').addEventListener('click', () => stepTrack(1));
  $('#playerClose').addEventListener('click', stopPlayer);

  // System & Hot-Update Modal Controls
  $('#huBtn').addEventListener('click', openHotUpdateModal);
  $('#huCloseBtn').addEventListener('click', closeHotUpdateModal);
  $('#huModal').addEventListener('click', (ev) => {
    if (ev.target === $('#huModal')) closeHotUpdateModal();
  });
  $('#huCheckBtn').addEventListener('click', async () => {
    const btn = $('#huCheckBtn');
    btn.disabled = true;
    btn.textContent = 'Checking…';
    try {
      await refreshHotUpdateModal(true);
      toast('Fetched latest CDN hot-update manifest.');
      pollStatus();
    } catch (err) {
      toast('CDN check failed: ' + err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Check CDN';
    }
  });
  $('#huOnDemandToggle').addEventListener('change', async (ev) => {
    try {
      const res = await api('/api/hotupdate/ondemand', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: Boolean(ev.target.checked) }),
      });
      toast(res.on_demand ? 'On-Demand CDN auto-fetch enabled.' : 'On-Demand CDN auto-fetch disabled.');
      resetData();
      ensureCurrentTab();
      pollStatus();
    } catch (err) {
      toast('Failed to update setting: ' + err.message, true);
    }
  });
  $('#huCancelBtn').addEventListener('click', async () => {
    try {
      await api('/api/hotupdate/cancel', { method: 'POST' });
      toast('Cancelling hot-update sync…');
      pollStatus();
    } catch (err) {
      toast('Cancel failed: ' + err.message, true);
    }
  });
  $('#huProfiles').addEventListener('click', async (ev) => {
    const btn = ev.target.closest('button[data-hu-profile]');
    if (!btn) return;
    const profile = btn.dataset.huProfile;
    const cleanStale = Boolean($('#huCleanStaleToggle').checked);
    btn.disabled = true;
    try {
      const res = await api('/api/hotupdate/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile, clean_stale: cleanStale, workers: 12 }),
      });
      toast(res.started ? `Started '${profile}' hot-update sync.` : 'A sync job is already running.');
      await refreshHotUpdateModal(false);
      pollStatus();
    } catch (err) {
      btn.disabled = false;
      toast('Could not start hot-update: ' + err.message, true);
    }
  });

  $('#refreshBtn').addEventListener('click', async () => {
    const btn = $('#refreshBtn');
    btn.disabled = true;
    try {
      const res = await api('/api/gamedata/refresh', { method: 'POST' });
      toast(res.started ? 'Refreshing community game data…' : 'Refresh already running.');
      pollStatus();
    } catch (err) {
      btn.disabled = false;
      toast('Refresh failed: ' + err.message, true);
    }
  });

  const saveGamePath = async (rawPath) => {
    const path = (rawPath || '').trim();
    if (!path) { toast('Enter the game / AB folder path first.', true); return; }
    try {
      const res = await api('/api/setup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ game_dir: path }),
      });
      toast('Saved client path: ' + res.game_dir);
      resetData();
      ensureCurrentTab();
      pollStatus();
    } catch (err) {
      toast('Could not save folder: ' + err.message, true);
    }
  };

  $('#setupBtn').addEventListener('click', () => saveGamePath($('#setupPath').value));
  $('#huPathSaveBtn').addEventListener('click', () => saveGamePath($('#huPathInput').value));

  $('#clearArtCacheBtn').addEventListener('click', async () => {
    await api('/api/art/clear', { method: 'POST' });
    toast('Cleared rendered artwork cache.');
  });
  $('#clearMusicCacheBtn').addEventListener('click', async () => {
    await api('/api/music/clear', { method: 'POST' });
    toast('Cleared transcoded FLAC cache.');
  });

  // Spine Chibi Assembler & Animation Viewer Controls
  wireSpineViewerControls();

  // Global Keyboard Shortcuts
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      if (!$('#spineModal').classList.contains('hidden')) { closeSpineViewer(); return; }
      if (!$('#huModal').classList.contains('hidden')) { closeHotUpdateModal(); return; }
      if (!$('#lightbox').classList.contains('hidden')) { closeLightbox(); return; }
      if (state.tab === 'operators' && $('#opLayout').classList.contains('show-detail')) {
        closeOperatorDetail();
        return;
      }
    }
    if (!$('#lightbox').classList.contains('hidden')) {
      if (ev.key === 'ArrowLeft') { ev.preventDefault(); stepLightbox(-1); }
      else if (ev.key === 'ArrowRight') { ev.preventDefault(); stepLightbox(1); }
    }
  });
}

/* ==========================================================================
   Spine 3.8 Chibi Assembler & Animation Viewer
   ========================================================================== */

const spineCtx = {
  runtimePromise: null,
  charId: '',
  charName: '',
  models: [],
  activeModel: null,
  token: 0,
  rafId: 0,
  lastTime: 0,
  gl: null,
  shader: null,
  batcher: null,
  mvp: null,
  renderer: null,
  assetManager: null,
  skeleton: null,
  animState: null,
  bounds: { x: 0, y: 0, w: 300, h: 300 },
  playing: true,
  loop: true,
  speed: 1,
  flipX: false,
  zoom: 1,
  panX: 0,
  panY: 0,
  viewMode: 'spine',
  activeAnim: '',
  dragging: false,
  dragX: 0,
  dragY: 0,
};

function ensureSpineRuntime() {
  if (window.spine && window.spine.webgl) return Promise.resolve(window.spine);
  if (spineCtx.runtimePromise) return spineCtx.runtimePromise;
  spineCtx.runtimePromise = new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = '/api/spine/runtime.js';
    s.async = true;
    s.onload = () => {
      if (window.spine && window.spine.webgl) resolve(window.spine);
      else reject(new Error('Spine WebGL runtime did not initialize'));
    };
    s.onerror = () => {
      spineCtx.runtimePromise = null;
      reject(new Error('Failed to load /api/spine/runtime.js'));
    };
    document.head.appendChild(s);
  });
  return spineCtx.runtimePromise;
}

function setSpineOverlay(msg) {
  const el = $('#spineOverlay');
  if (!el) return;
  if (msg) {
    el.textContent = msg;
    el.classList.remove('hidden');
  } else {
    el.classList.add('hidden');
  }
}

function stopSpineLoop() {
  if (spineCtx.rafId) {
    cancelAnimationFrame(spineCtx.rafId);
    spineCtx.rafId = 0;
  }
}

function disposeSpineAssets() {
  stopSpineLoop();
  spineCtx.layers = [];
  spineCtx.skeleton = null;
  spineCtx.animState = null;
  if (spineCtx.assetManager) {
    try { spineCtx.assetManager.dispose(); } catch (_) { /* ignore */ }
    spineCtx.assetManager = null;
  }
}

function ensureSpineGL() {
  const canvas = $('#spineCanvas');
  if (!spineCtx.gl) {
    const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: false })
      || canvas.getContext('experimental-webgl', { alpha: true, premultipliedAlpha: false });
    if (!gl) throw new Error('WebGL is not supported in this browser.');
    spineCtx.gl = gl;
    spineCtx.shader = spine.webgl.Shader.newTwoColoredTextured(gl);
    spineCtx.batcher = new spine.webgl.PolygonBatcher(gl);
    spineCtx.mvp = new spine.webgl.Matrix4();
    spineCtx.renderer = new spine.webgl.SkeletonRenderer(gl);
    spineCtx.renderer.premultipliedAlpha = false;
  }
  return spineCtx.gl;
}

function pickDefaultSpineAnim(names) {
  if (!names.length) return '';
  const prefs = ['Idle', 'Relax', 'Default', 'Start', 'Move', 'Attack', 'Sit', 'Interact'];
  for (const p of prefs) {
    const hit = names.find((n) => n.toLowerCase() === p.toLowerCase());
    if (hit) return hit;
  }
  const partial = names.find((n) => /idle|relax/i.test(n));
  return partial || names[0];
}

function playSpineAnimation(name) {
  const layers = spineCtx.layers || [];
  if (!layers.length || !name) return;
  spineCtx.activeAnim = name;
  const lowName = name.toLowerCase();
  layers.forEach((layer) => {
    const anims = (layer.skeleton.data && layer.skeleton.data.animations) || [];
    const hit = anims.find((a) => a.name.toLowerCase() === lowName)
      || anims.find((a) => a.name.toLowerCase() === 'idle' || a.name.toLowerCase() === 'relax')
      || anims[0];
    if (hit) {
      layer.skeleton.setToSetupPose();
      layer.animState.setAnimation(0, hit.name, spineCtx.loop);
    }
  });
  $$('#spineAnimList .spine-anim-btn').forEach((b) => {
    b.classList.toggle('active', b.dataset.anim === name);
  });
}

function syncSpineViewMode() {
  const isSheet = spineCtx.viewMode === 'sheet';
  $('#spineCanvas').classList.toggle('hidden', isSheet);
  $('#spineSheetImg').classList.toggle('hidden', !isSheet);
  $$('#spineViewMode button').forEach((b) => b.classList.toggle('active', b.dataset.sview === spineCtx.viewMode));
}

function updateSpineZoomBadge() {
  const btn = $('#spineZoomReset');
  if (btn) btn.textContent = Math.round(spineCtx.zoom * 100) + '%';
}

function renderSpineFrame(now) {
  if ($('#spineModal').classList.contains('hidden')) {
    spineCtx.rafId = 0;
    return;
  }
  const dt = spineCtx.lastTime ? Math.min(0.05, (now - spineCtx.lastTime) / 1000) : 0;
  spineCtx.lastTime = now;

  const layers = spineCtx.layers || [];
  if (spineCtx.viewMode === 'spine' && spineCtx.gl && layers.length) {
    const canvas = $('#spineCanvas');
    const stage = $('#spineStage');
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.floor(stage.clientWidth * dpr));
    const h = Math.max(1, Math.floor(stage.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }

    const gl = spineCtx.gl;
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);

    layers.forEach((layer) => {
      if (spineCtx.playing) {
        layer.animState.update(dt * spineCtx.speed);
      }
      layer.animState.apply(layer.skeleton);
      layer.skeleton.scaleX = spineCtx.flipX ? -1 : 1;
      layer.skeleton.updateWorldTransform();
    });

    const b = spineCtx.bounds;
    const centerX = b.x + b.w / 2;
    const centerY = b.y + b.h / 2;
    const padW = Math.max(b.w, 120) * 1.45;
    const padH = Math.max(b.h, 120) * 1.45;
    const aspect = w / h;
    let viewW = padW;
    let viewH = padH;
    if (viewW / viewH < aspect) viewW = viewH * aspect;
    else viewH = viewW / aspect;
    viewW /= spineCtx.zoom;
    viewH /= spineCtx.zoom;

    const worldPanX = (spineCtx.panX * dpr / w) * viewW;
    const worldPanY = -(spineCtx.panY * dpr / h) * viewH;
    spineCtx.mvp.ortho2d(
      centerX - viewW / 2 - worldPanX,
      centerY - viewH / 2 - worldPanY,
      viewW,
      viewH,
    );

    spineCtx.shader.bind();
    spineCtx.shader.setUniformi(spine.webgl.Shader.SAMPLER, 0);
    spineCtx.shader.setUniform4x4f(spine.webgl.Shader.MVP_MATRIX, spineCtx.mvp.values);

    spineCtx.batcher.begin(spineCtx.shader);
    layers.forEach((layer) => {
      spineCtx.renderer.draw(spineCtx.batcher, layer.skeleton);
    });
    spineCtx.batcher.end();
    spineCtx.shader.unbind();
  }

  spineCtx.rafId = requestAnimationFrame(renderSpineFrame);
}

async function loadSpineModels(modelList) {
  const models = Array.isArray(modelList) ? modelList.filter(Boolean) : [modelList].filter(Boolean);
  if (!models.length) return;
  const token = ++spineCtx.token;
  spineCtx.activeModel = models[0];
  disposeSpineAssets();
  spineCtx.zoom = 1;
  spineCtx.panX = 0;
  spineCtx.panY = 0;
  spineCtx.flipX = false;
  updateSpineZoomBadge();

  const totalParts = models.reduce((s, m) => s + (m.partCount || 0), 0);
  const metaLabel = models.length > 1
    ? `${totalParts} sprite parts · ${models.length} layers combined`
    : `${models[0].partCount || 0} sprite parts · ${models[0].label}`;
  const sheetModel = models.find((m) => m.layerOrder === 1) || models[0];
  $('#spinePartsMeta').textContent = metaLabel;
  $('#spineSheetImg').src = sheetModel.textureUrl || '';
  $('#spineAnimList').innerHTML = '';
  $('#spineAnimCount').textContent = '0';
  setSpineOverlay(models.length > 1 ? `Assembling ${models.length} Live2D layers…` : `Assembling ${models[0].label}…`);

  try {
    await ensureSpineRuntime();
    if (token !== spineCtx.token) return;
    const gl = ensureSpineGL();
    const am = new spine.webgl.AssetManager(gl);
    spineCtx.assetManager = am;
    models.forEach((m) => {
      am.loadBinary(m.skelUrl);
      am.loadTextureAtlas(m.atlasUrl);
    });

    await new Promise((resolve, reject) => {
      const check = () => {
        if (token !== spineCtx.token) { resolve(); return; }
        if (am.isLoadingComplete()) {
          if (am.hasErrors()) reject(new Error(JSON.stringify(am.getErrors())));
          else resolve();
          return;
        }
        requestAnimationFrame(check);
      };
      requestAnimationFrame(check);
    });
    if (token !== spineCtx.token) return;

    const layers = [];
    const isL2d = models.some((m) => m.isL2d);
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;

    for (const m of models) {
      const atlas = am.get(m.atlasUrl);
      const skelBytes = am.get(m.skelUrl);
      if (!atlas || !skelBytes) continue;
      const atlasLoader = new spine.AtlasAttachmentLoader(atlas);
      const skelBin = new spine.SkeletonBinary(atlasLoader);
      const skelData = skelBin.readSkeletonData(skelBytes);
      const skeleton = new spine.Skeleton(skelData);
      skeleton.setToSetupPose();
      skeleton.updateWorldTransform();

      const offset = new spine.Vector2();
      const size = new spine.Vector2();
      skeleton.getBounds(offset, size, []);
      if (size.x > 10 && size.y > 10 && Number.isFinite(offset.x) && Number.isFinite(offset.y)) {
        minX = Math.min(minX, offset.x);
        minY = Math.min(minY, offset.y);
        maxX = Math.max(maxX, offset.x + size.x);
        maxY = Math.max(maxY, offset.y + size.y);
      }

      const stateData = new spine.AnimationStateData(skelData);
      stateData.defaultMix = 0.25;
      const animState = new spine.AnimationState(stateData);
      layers.push({ model: m, skeleton, animState });
    }
    if (!layers.length) throw new Error('Incomplete Spine skeleton or atlas data.');

    let bw = Number.isFinite(maxX - minX) && (maxX - minX) > 10 ? (maxX - minX) : (isL2d ? 1800 : 300);
    let bh = Number.isFinite(maxY - minY) && (maxY - minY) > 10 ? (maxY - minY) : (isL2d ? 1800 : 300);
    let bx = Number.isFinite(minX) ? minX : -bw / 2;
    let by = Number.isFinite(minY) ? minY : (isL2d ? -bh / 2 : 0);
    if (isL2d && (bw > 2800 || bh > 2800)) {
      const cx = bx + bw / 2;
      const cy = by + bh / 2;
      bw = Math.min(bw, 2200);
      bh = Math.min(bh, 2200);
      bx = cx - bw / 2;
      by = cy - bh / 2;
    }
    spineCtx.bounds = { x: bx, y: by, w: bw, h: bh };
    spineCtx.layers = layers;
    const primaryLayer = layers.find((l) => l.model.layerOrder === 1) || layers[0];
    spineCtx.skeleton = primaryLayer.skeleton;
    spineCtx.animState = primaryLayer.animState;

    const animMap = new Map();
    const orderedLayers = [primaryLayer, ...layers.filter((l) => l !== primaryLayer)];
    orderedLayers.forEach((l) => {
      ((l.skeleton.data && l.skeleton.data.animations) || []).forEach((a) => {
        if (!animMap.has(a.name)) animMap.set(a.name, Number(a.duration || 0));
      });
    });
    const anims = Array.from(animMap.entries()).map(([name, duration]) => ({ name, duration }));
    $('#spineAnimCount').textContent = String(anims.length);
    $('#spineAnimList').innerHTML = anims.map((a) => `
      <button type="button" class="spine-anim-btn" data-anim="${esc(a.name)}">
        <span>${esc(a.name)}</span>
        <small>${a.duration.toFixed(2)}s</small>
      </button>
    `).join('');

    const animNames = anims.map((a) => a.name);
    const startAnim = isL2d ? animNames.find((n) => n.toLowerCase() === 'start') : null;
    const idleAnim = animNames.find((n) => n.toLowerCase() === 'idle');
    if (startAnim && idleAnim) {
      spineCtx.activeAnim = idleAnim;
      layers.forEach((layer) => {
        const lAnims = (layer.skeleton.data && layer.skeleton.data.animations) || [];
        const lStart = lAnims.find((a) => a.name.toLowerCase() === 'start');
        const lIdle = lAnims.find((a) => a.name.toLowerCase() === 'idle') || lAnims[0];
        layer.skeleton.setToSetupPose();
        if (lStart && lIdle) {
          layer.animState.setAnimation(0, lStart.name, false);
          layer.animState.addAnimation(0, lIdle.name, true, 0);
        } else if (lIdle) {
          layer.animState.setAnimation(0, lIdle.name, true);
        }
      });
      $$('#spineAnimList .spine-anim-btn').forEach((b) => {
        b.classList.toggle('active', b.dataset.anim === idleAnim);
      });
    } else {
      const defAnim = pickDefaultSpineAnim(animNames);
      if (defAnim) playSpineAnimation(defAnim);
    }

    setSpineOverlay('');
    spineCtx.lastTime = 0;
    spineCtx.rafId = requestAnimationFrame(renderSpineFrame);
  } catch (err) {
    if (token !== spineCtx.token) return;
    setSpineOverlay('Spine load error: ' + err.message);
  }
}

async function loadSpineModel(model) {
  return loadSpineModels([model]);
}

async function openSpineViewer(charId, charName = '') {
  spineCtx.charId = charId;
  spineCtx.charName = charName || charId;
  spineCtx.viewMode = 'spine';
  spineCtx.playing = true;
  $('#spinePlayPauseBtn').textContent = '⏸ Pause';
  $('#spineTitle').textContent = `${spineCtx.charName} · Chibi Spine`;
  $('#spinePartsMeta').textContent = 'Loading…';
  $('#spineModelSelect').innerHTML = '';
  $('#spineAnimList').innerHTML = '';
  $('#spineAnimCount').textContent = '0';
  $('#spineOpenOp').classList.toggle('hidden', !charId);
  $('#spineModal').classList.remove('hidden');
  syncSpineViewMode();
  setSpineOverlay('Extracting Spine skeleton & sprite parts…');

  const token = ++spineCtx.token;
  try {
    const data = await api('/api/spine/models/' + encodeURIComponent(charId));
    if (token !== spineCtx.token) return;
    spineCtx.models = data.models || [];
    if (!spineCtx.models.length) {
      setSpineOverlay('No Spine 3.8 chibi skeleton found in local/CDN bundles for this operator.');
      return;
    }
    $('#spineModelSelect').innerHTML = spineCtx.models.map((m, i) => `
      <option value="${i}">${esc(m.label)} (${m.partCount || 0} parts)</option>
    `).join('');
    await loadSpineModel(spineCtx.models[0]);
  } catch (err) {
    if (token !== spineCtx.token) return;
    setSpineOverlay('Could not load Spine models: ' + err.message);
  }
}

function closeSpineViewer() {
  spineCtx.token++;
  disposeSpineAssets();
  $('#spineModal').classList.add('hidden');
}

function wireSpineViewerControls() {
  $('#spineCloseBtn').addEventListener('click', closeSpineViewer);
  $('#spineModal').addEventListener('click', (ev) => {
    if (ev.target === $('#spineModal')) closeSpineViewer();
  });
  $('#spineOpenOp').addEventListener('click', () => {
    const cid = spineCtx.charId;
    if (!cid) return;
    closeSpineViewer();
    setTab('operators');
    ensureOperators().then(() => openOperator(cid));
  });
  $('#spineModelSelect').addEventListener('change', (ev) => {
    const val = ev.target.value;
    if (val === 'all') {
      loadSpineModels(spineCtx.models);
      return;
    }
    const idx = Number(val);
    const model = spineCtx.models[idx];
    if (model) loadSpineModel(model);
  });
  $('#spineViewMode').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-sview]');
    if (!btn) return;
    spineCtx.viewMode = btn.dataset.sview;
    syncSpineViewMode();
  });
  $('#spineAnimList').addEventListener('click', (ev) => {
    const btn = ev.target.closest('.spine-anim-btn');
    if (!btn) return;
    playSpineAnimation(btn.dataset.anim);
  });
  $('#spinePlayPauseBtn').addEventListener('click', () => {
    spineCtx.playing = !spineCtx.playing;
    $('#spinePlayPauseBtn').textContent = spineCtx.playing ? '⏸ Pause' : '▶ Play';
  });
  $('#spineLoopToggle').addEventListener('change', (ev) => {
    spineCtx.loop = ev.target.checked;
    if (spineCtx.activeAnim) playSpineAnimation(spineCtx.activeAnim);
  });
  $('#spineSpeedRange').addEventListener('input', (ev) => {
    spineCtx.speed = Number(ev.target.value) || 1;
    $('#spineSpeedVal').textContent = spineCtx.speed.toFixed(2) + 'x';
  });
  $('#spineFlipBtn').addEventListener('click', () => {
    spineCtx.flipX = !spineCtx.flipX;
  });
  $('#spineZoomIn').addEventListener('click', () => {
    spineCtx.zoom = Math.min(3.5, spineCtx.zoom * 1.2);
    updateSpineZoomBadge();
  });
  $('#spineZoomOut').addEventListener('click', () => {
    spineCtx.zoom = Math.max(0.35, spineCtx.zoom / 1.2);
    updateSpineZoomBadge();
  });
  $('#spineZoomReset').addEventListener('click', () => {
    spineCtx.zoom = 1;
    spineCtx.panX = 0;
    spineCtx.panY = 0;
    updateSpineZoomBadge();
  });
  $('#spineBgSwatches').addEventListener('click', (ev) => {
    const btn = ev.target.closest('button[data-sbg]');
    if (!btn) return;
    const stage = $('#spineStage');
    stage.classList.remove('bg-checker', 'bg-dark', 'bg-green');
    stage.classList.add('bg-' + btn.dataset.sbg);
    $$('#spineBgSwatches button').forEach((b) => b.classList.toggle('active', b === btn));
  });

  const stage = $('#spineStage');
  stage.addEventListener('wheel', (ev) => {
    if (spineCtx.viewMode !== 'spine') return;
    ev.preventDefault();
    const factor = ev.deltaY < 0 ? 1.12 : 1 / 1.12;
    spineCtx.zoom = Math.max(0.35, Math.min(3.5, spineCtx.zoom * factor));
    updateSpineZoomBadge();
  }, { passive: false });
  stage.addEventListener('pointerdown', (ev) => {
    if (spineCtx.viewMode !== 'spine' || ev.target.closest('.spine-stage-bar')) return;
    spineCtx.dragging = true;
    spineCtx.dragX = ev.clientX;
    spineCtx.dragY = ev.clientY;
    spineCtx.downX = ev.clientX;
    spineCtx.downY = ev.clientY;
    stage.setPointerCapture(ev.pointerId);
  });
  stage.addEventListener('pointermove', (ev) => {
    if (!spineCtx.dragging) return;
    spineCtx.panX += ev.clientX - spineCtx.dragX;
    spineCtx.panY += ev.clientY - spineCtx.dragY;
    spineCtx.dragX = ev.clientX;
    spineCtx.dragY = ev.clientY;
  });
  stage.addEventListener('pointerup', (ev) => {
    const moved = Math.hypot((ev.clientX - (spineCtx.downX || 0)), (ev.clientY - (spineCtx.downY || 0)));
    spineCtx.dragging = false;
    // Tap-to-Interact on Live2D / Spine across all active layers
    const layers = spineCtx.layers || [];
    if (moved < 6 && spineCtx.viewMode === 'spine' && layers.length) {
      layers.forEach((layer) => {
        const anims = (layer.skeleton.data && layer.skeleton.data.animations) || [];
        const interact = anims.find((a) => a.name.toLowerCase() === 'interact');
        const idle = anims.find((a) => a.name.toLowerCase() === 'idle' || a.name.toLowerCase() === 'relax');
        if (interact) {
          layer.animState.setAnimation(0, interact.name, false);
          if (idle) layer.animState.addAnimation(0, idle.name, true, 0);
        }
      });
    }
  });
  stage.addEventListener('pointercancel', () => { spineCtx.dragging = false; });
}

/* ==========================================================================
   Boot
   ========================================================================== */

function boot() {
  syncLangButtons();
  wireEvents();
  state.booted = true;
  pollStatus();
  ensureCurrentTab();
}

document.addEventListener('DOMContentLoaded', boot);
