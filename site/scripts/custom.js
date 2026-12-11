/* Local additions: download archive, English UI and now-playing dock. */
(function () {
  'use strict';

  var ICON_DL =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M4 20h16"/></svg>';
  var ICON_SEARCH =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M16.5 16.5L21 21"/></svg>';
  var ICON_CLOSE =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14"/><path d="M19 5L5 19"/></svg>';
  var ICON_CARET =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
  var ICON_PLAY =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 20V4l14 8z"/></svg>';
  var ICON_PAUSE =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4h3v16H8z"/><path d="M14 4h3v16h-3z"/></svg>';
  var ICON_PREV =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4v16"/><path d="M20 5v14L9 12z"/></svg>';
  var ICON_NEXT =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 4v16"/><path d="M4 5v14l11-7z"/></svg>';
  var ICON_NP_COLLAPSE =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
  var ICON_NP_EXPAND =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>';
  var ICON_VOLUME =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z"/><path d="M16.5 9.2a4 4 0 0 1 0 5.6"/></svg>';
  var ICON_VOLUME_OFF =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z"/><path d="M17 9l5 6M22 9l-5 6"/></svg>';

  var NEA_ARTIST = 'https://music.163.com/#/artist?id=32540734';
  var OFFICIAL = 'https://monster-siren.hypergryph.com';

  // The official API still ships the old Chinese label. Normalise it for the
  // UI and for every piece of embedded metadata.
  // Source: https://music.163.com/#/artist/album?id=32540734 ("塞壬唱片-MSR",
  // alias "Arknights"); the English name is "Monster Siren Records".
  var ARTIST_NAME = 'Monster Siren Records';
  var ARTIST_ALIASES = ['塞壬唱片-MSR', '塞壬唱片MSR', '塞壬唱片', '明日方舟', 'Arknights'];
  // Romanised display names for Chinese and Japanese contributors.
  var ARTIST_TRANSLATIONS = {
    "ADÀI宋黛霆": "ADÀI",
    "AIYUE blessed : 理名": "AIYUE blessed : Rina",
    "CA红唐": "CA",
    "EUROPA木卫二": "EUROPA",
    "F.L.O.A.T (白羽）": "F.L.O.A.T",
    "MeLo_绿萝组": "MeLo",
    "Ruǐ蕊": "Rui",
    "Taiga乐队": "Taiga",
    "TerryZhong钟天利": "Terry Zhong",
    "VANTA万塔": "VANTA",
    "大五度Major_Fifth": "Major Fifth",
    "宗立Zongli": "Zongli",
    "星幂Elroy": "Elroy",
    "颜沐宸Ace": "Ace",
    "清源Kiyo": "Kiyo",
    "乃工 Milkman@WS Music": "Milkman@WS Music",
    "タイナカ彩智": "Sachi Tainaka",
    "ユリカリパブリック": "Yurika Republic",
    "中迫酒菜": "Sakina Nakasako",
    "二宮愛": "Ai Ninomiya",
    "北村友香": "Yuka Kitamura",
    "原田夏樹": "Natsuki Harada",
    "原田萌喜": "Moeki Harada",
    "土屋裕一": "Yuichi Tsuchiya",
    "大和": "Yamato",
    "山川恵津子": "Etsuko Yamakawa",
    "工藤吉三": "Yoshimi Kudo",
    "平林佑人": "Yuto Hirabayashi",
    "松林凜": "Rin Matsubayashi",
    "林ゆうき": "Yuki Hayashi",
    "柳川和樹": "Kazuki Yanagawa",
    "椎名豪": "Go Shiina",
    "横山克": "Masaru Yokoyama",
    "櫻木咲子": "Sakiko Sakuragi",
    "永塚健登": "Kento Nagatsuka",
    "永島光": "Hikaru Nagashima",
    "浅見武男": "Takeo Asami",
    "澤田かおり": "Kaori Sawada",
    "真名辺あや": "Aya Manabe",
    "秋田真典": "Masanori Akita",
    "糸奇はな": "Hana Itoki",
    "藤井トシ": "Toshi Fujii",
    "辻原": "Tsujihara",
    "遠山明孝": "Akitaka Tohyama",
    "金子麻友美": "Mayumi Kaneko",
    "青木征洋": "Masahiro Aoki",
    "一罐盐": "Yiguan Yan",
    "付小远": "Fu Xiaoyuan",
    "何美臻 (Min He)": "Min He",
    "刘伃芳": "Liu Yufang",
    "刘雯": "Liu Wen",
    "刘颖": "Liu Ying",
    "动点": "Dong Dian",
    "十音": "Shi Yin",
    "吴奕妤": "Wu Yiyu",
    "孟煜川": "Meng Yuchuan",
    "宋柏": "Song Bo",
    "封炫宇": "Feng Xuanyu",
    "左乙": "Zuo Yi",
    "张振坤": "Zhang Zhenkun",
    "张晶": "Zhang Jing",
    "拾贰 12": "Shi'er 12",
    "无糖宁宁子": "Ningningzi",
    "星团音乐": "Xingtuan Music",
    "星熊南巫": "Xingxiong Nanwu",
    "普阿山": "Pu Ashan",
    "李化禹": "Li Huayu",
    "李吉吉": "Li Jiji",
    "杨含奇": "Yang Hanqi",
    "杭州爱乐乐团": "Hangzhou Philharmonic Orchestra",
    "林昱": "Lin Yu",
    "桃子假象": "Peach Illusion",
    "橘猫烧鲷鱼": "Jumao Shaodiaoyu",
    "理名": "Rina",
    "留声音乐": "Liusheng Music",
    "祝文越": "Zhu Wenyue",
    "王令翔": "Wang Lingxiang",
    "肥宝": "Fei Bao",
    "蔡一琛": "Cai Yichen",
    "解伟苓": "Xie Weiling",
    "赵可": "Zhao Ke",
    "越": "Yue",
    "迪悗": "Di Man",
    "郭放东": "Guo Fangdong",
    "金小鱼": "Jin Xiaoyu",
    "陈珩": "Chen Heng",
    "陈雪燃": "Chen Xueran",
    "顾忠山": "Lawrence Ku",
    "靖": "Jing",
    "骅翎": "Hua Ling",
    "黎明鑫（阿火）": "Li Mingxin (Ahuo)",
    "黑金雨": "Hei Jinyu",
    "ヒグチアイ": "Ai Higuchi",
    "倉木麻衣": "Mai Kuraki"
  };

  var ARTIST_RX = /塞壬唱片(?:\s*-\s*MSR|MSR)?/g;
  var DUP_RX = /Monster[\s\u00a0]+Siren[\s\u00a0]+Records\s*\(\s*Monster[\s\u00a0]+Siren[\s\u00a0]+Records\s*\)/g;

  var I18N = {
    '首页': 'Home',
    '音乐': 'Music',
    '动向': 'News',
    '关于': 'About',
    '联系': 'Contact',
    '联系我们': 'Contact us',
    '登录': 'Log in',
    '登出': 'Log out',
    '注册账号': 'Create account',
    '手机号': 'Phone number',
    '密码': 'Password',
    '验证码': 'Code',
    '使用密码登录': 'Sign in with password',
    '使用验证码登录': 'Sign in with code',
    '发送验证码': 'Send code',
    '请输入手机号': 'Enter your phone number',
    '请输入正确的手机号码': 'Enter a valid phone number',
    '请输入密码': 'Enter your password',
    '请输入登录密码': 'Enter your password',
    '请输入正确的登录密码': 'Incorrect password',
    '请输入短信验证码': 'Enter the SMS code',
    '请输入正确的短信验证码': 'Incorrect SMS code',
    '请输入您的身份信息': 'Enter your account details',
    '_请输入手机号码': 'Enter your phone number',
    '_请输入正确的手机号码': 'Enter a valid phone number',
    '_请输入登录密码': 'Enter your password',
    '_请输入正确的登录密码': 'Incorrect password',
    '_请输入短信验证码': 'Enter the SMS code',
    '_请输入正确的短信验证码': 'Incorrect SMS code',
    '搜索曲目': 'Search tracks',
    '专辑陈列': 'ALBUMS',
    '新歌发布': 'New releases',
    '合作新闻': 'Partnerships',
    '周边情报': 'Merchandise',
    '艺人专访': 'Interviews',
    '艺人近况': 'Artist updates',
    '粉丝互动': 'Fan zone',
    '资讯速递': 'Latest news',
    '特别电台': 'Featured radio',
    '专辑循环': 'Repeat album',
    '列表循环': 'Repeat queue',
    '单曲循环': 'Repeat one',
    '随机播放': 'Shuffle',
    '静音': 'Mute',
    '取消静音': 'Unmute',
    '音量：': 'Volume: ',
    '未找到相关专辑': 'No matching albums',
    '未找到相关新闻': 'No matching news',
    '网络错误': 'Network error',
    '版权信息': 'Copyright',
    '彩蛋内容': 'Extras',
    '上线致辞': 'Launch message',
    '电话：': 'Tel: ',
    '上海鹰角网络科技有限公司': 'Shanghai Hypergryph Network Technology Co., Ltd.',
    '一个已知或未知的世界': 'A known or unknown world',
    '一 个 已 知 或 未 知 的 世 界': 'A KNOWN OR UNKNOWN WORLD',
    '当前环境不支持AudioContext': 'AudioContext is not available in this environment',
    '人机': 'Verification',
    '塞壬唱片': ARTIST_NAME,
    '塞壬唱片-MSR': ARTIST_NAME,
    '塞壬唱片MSR': ARTIST_NAME,
    '塞壬唱片 - A WORLD FAMILIARLY UNKNOWN': ARTIST_NAME + ' - A WORLD FAMILIARLY UNKNOWN'
  };

  var I18N_RULES = [
    [/^(\d+)\s*秒后可重试$/, '$1s to resend'],
    [/^共\s*(\d+)\s*张专辑$/, '$1 albums'],
    [/^(\d+)\s*首曲目$/, '$1 tracks']
  ];

  var state = {
    catalog: null,
    loading: false,
    error: null,
    view: 'albums',
    query: '',
    expanded: {},
    songLimit: 150
  };

  var albumById = {};
  var songById = {};
  var panel = null;
  var dzPanel = null;
  var dzDoc = null;
  var dzLoading = false;
  var dzError = null;
  var dzAlbum = null;
  var dzStream = null;
  var toastEl = null;
  var toastTimer = null;
  var songMapCache = {};
  var lastAlbumCid = null;
  var lastHref = location.href;
  var lastSongCid = null;
  var npBar = null;
  var npReopen = null;
  var npParts = null;
  var albumTracksCache = {};
  var npAlbumCid = '';
  var npAlbumToken = 0;
  var npPlaylistRows = {};
  var npPlaylistCurrent = '';
  var npLyricCid = '';
  var npLyricToken = 0;
  var npLyricRows = [];
  var npLyricActive = null;
  var npLyricManualUntil = 0;
  var npNow = 0;
  var npTab = 'lyrics';
  var npMainHidden = false;

  // The docked now-playing window lives in a second WebView2 process. Its
  // state is mirrored over BroadcastChannel, with localStorage as a fallback.
  var NP_CHANNEL = 'monster-siren-nowplaying';
  var NP_STATE_KEY = 'ms-np-state';
  var NP_COMMAND_KEY = 'ms-np-command';
  var npRemoteChannel = null;
  var npLastBroadcast = 0;
  var npSeenCommands = Object.create(null);
  var npVolume = 1;
  var npMuted = false;
  var npTitleOverride = null;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function tidy(text) {
    return (text || '').replace(/^\s+|\s+$/g, '');
  }

  function normArtist(name) {
    var n = tidy(name);
    if (ARTIST_ALIASES.indexOf(n) >= 0) return ARTIST_NAME;
    return ARTIST_TRANSLATIONS[n] || n;
  }

  function normArtists(list) {
    if (!list) return [ARTIST_NAME];
    if (typeof list === 'string') list = [list];
    var out = [];
    for (var i = 0; i < list.length; i++) {
      var n = normArtist(list[i]);
      if (n && out.indexOf(n) < 0) out.push(n);
    }
    return out.length ? out : [ARTIST_NAME];
  }

  function fmtArtists(list) {
    return normArtists(list).join(' / ');
  }

  function toast(message, kind) {
    if (!toastEl) {
      toastEl = el('div', 'ms-dl-toast');
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = message;
    toastEl.className = 'ms-dl-toast is-show' + (kind === 'error' ? ' is-error' : '');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.className = 'ms-dl-toast' + (kind === 'error' ? ' is-error' : '');
    }, 4200);
  }

  function nativeApi() {
    return (window.pywebview && window.pywebview.api) || null;
  }

  function triggerDownload(url, filename) {
    var api = nativeApi();
    if (api && typeof api.save_download === 'function') {
      var absolute = url;
      try {
        absolute = new URL(url, location.href).href;
      } catch (e) {}
      toast('Saving' + (filename ? ' "' + filename + '"' : '') + '...');
      api
        .save_download(absolute, filename || '')
        .then(function (result) {
          if (result && result.ok) {
            toast('Saved to ' + result.path);
          } else if (result && result.cancelled) {
            toast('Download cancelled');
          } else {
            toast((result && result.error) || 'Download failed', 'error');
          }
        })
        .catch(function () {
          toast('Download failed', 'error');
        });
      return;
    }

    var a = document.createElement('a');
    a.href = url;
    a.download = filename || '';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      if (a.parentNode) a.parentNode.removeChild(a);
    }, 1500);
  }

  /* ------------------------------------------------------------------ */
  /* Site UI translation                                                */
  /* ------------------------------------------------------------------ */

  function tr(text) {
    var t = tidy(text);
    if (!t) return null;
    if (Object.prototype.hasOwnProperty.call(I18N, t)) return I18N[t];
    for (var i = 0; i < I18N_RULES.length; i++) {
      if (I18N_RULES[i][0].test(t)) return t.replace(I18N_RULES[i][0], I18N_RULES[i][1]);
    }
    // Old artist label can be embedded in otherwise untranslated copy (for
    // example About descriptions). Normalise it without touching other words.
    if (t.indexOf('塞壬唱片') >= 0) {
      var replaced = t.replace(ARTIST_RX, ARTIST_NAME);
      // Some copy already spells the English name right next to the old one.
      replaced = replaced.replace(DUP_RX, ARTIST_NAME);
      if (replaced !== t) return replaced;
    }
    return null;
  }

  function skipTranslate(node) {
    return !!(
      node &&
      node.closest &&
      node.closest(
        '.ms-dl-overlay, .ms-nowplaying, .ms-native-bar, [class*="container___2LPgB"], script, style, noscript, textarea'
      )
    );
  }

  function collapseArtistDuplicate(node) {
    // About copy is written as <span>塞壬唱片</span><span> (Monster Siren Records)…</span>.
    // Once the first span is translated, drop the now-redundant parenthetical.
    if (!node || node.nodeType !== 3) return;
    if (tidy(node.nodeValue) !== ARTIST_NAME) return;
    var prefix = /^\s*\(\s*Monster[\s\u00a0]+Siren[\s\u00a0]+Records\s*\)/;
    function strip(target) {
      if (!target) return;
      var value = target.nodeValue || '';
      var stripped = value.replace(prefix, '');
      if (stripped !== value) target.nodeValue = stripped;
    }
    var next = node.nextSibling;
    if (next && next.nodeType === 3) {
      strip(next);
      return;
    }
    var host = node.parentElement;
    var sibling = host && host.nextElementSibling;
    if (sibling) strip(sibling.firstChild);
  }

  function translateTextNode(node) {
    if (!node || node.nodeType !== 3) return;
    var parent = node.parentElement;
    if (!parent || skipTranslate(parent)) return;
    var raw = node.nodeValue || '';
    var out = tr(raw);
    if (out === null || out === raw) return;
    var lead = (raw.match(/^\s*/) || [''])[0];
    var trail = (raw.match(/\s*$/) || [''])[0];
    node.nodeValue = lead + out + trail;
    if (raw.indexOf('塞壬唱片') >= 0) collapseArtistDuplicate(node);
  }

  function walkTranslate(root) {
    if (!root) return;
    if (root.nodeType === 3) {
      translateTextNode(root);
      return;
    }
    if (root.nodeType !== 1) return;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var node;
    while ((node = walker.nextNode())) translateTextNode(node);
    translateAttrs(root);
  }

  function translateAttrs(root) {
    if (!root || root.nodeType !== 1) return;
    var nodes = [root];
    if (root.querySelectorAll) {
      nodes = nodes.concat([].slice.call(root.querySelectorAll('[placeholder],[title],[aria-label]')));
    }
    var attrs = ['placeholder', 'title', 'aria-label'];
    for (var i = 0; i < nodes.length; i++) {
      for (var j = 0; j < attrs.length; j++) {
        var value = nodes[i].getAttribute(attrs[j]);
        if (!value) continue;
        var out = tr(value);
        if (out !== null && out !== value) nodes[i].setAttribute(attrs[j], out);
      }
    }
  }

  function translateTitle() {
    var out = tr(document.title);
    if (out !== null && out !== document.title) document.title = out;
  }

  function installI18n() {
    if (document.body) walkTranslate(document.body);
    translateTitle();
    if (window.__msI18nObserver) return;
    var observer = new MutationObserver(function (records) {
      for (var i = 0; i < records.length; i++) {
        var record = records[i];
        if (record.type === 'characterData') {
          translateTextNode(record.target);
        } else {
          for (var j = 0; j < record.addedNodes.length; j++) {
            walkTranslate(record.addedNodes[j]);
          }
        }
      }
      translateTitle();
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    window.__msI18nObserver = observer;
  }

  /* ------------------------------------------------------------------ */
  /* Panel                                                              */
  /* ------------------------------------------------------------------ */

  function downloadAlbum(cid, btn, albumName) {
    if (!cid || btn.dataset.busy === '1') return;
    btn.dataset.busy = '1';
    var textNode = btn.querySelector('span') || btn;
    var original = textNode.textContent;

    function setText(t) {
      textNode.textContent = t;
      btn.classList.add('is-busy');
    }
    function finish(url) {
      triggerDownload(url, (albumName || 'album') + '.zip');
      btn.dataset.busy = '';
      btn.classList.remove('is-busy');
      btn.classList.add('is-done');
      textNode.textContent = 'Ready';
      toast('Packaging complete');
      setTimeout(function () {
        btn.classList.remove('is-done');
        textNode.textContent = original;
      }, 5000);
    }
    function fail(message) {
      btn.dataset.busy = '';
      btn.classList.remove('is-busy');
      textNode.textContent = original;
      toast(message || 'Packaging failed, please try again', 'error');
    }

    setText('Preparing');
    fetch('/api/local/album/' + encodeURIComponent(cid) + '/prepare', { method: 'POST' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (job) {
        if (job && job.state === 'done' && job.url) return finish(job.url);
        poll();
      })
      .catch(function () {
        fail('Cannot reach the local service');
      });

    function poll() {
      fetch('/api/local/album/' + encodeURIComponent(cid) + '/status')
        .then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        })
        .then(function (job) {
          if (job.state === 'done' && job.url) return finish(job.url);
          if (job.state === 'error') return fail(job.error);
          if (job.total) {
            setText(job.done + '/' + job.total);
          } else {
            setText('Preparing');
          }
          setTimeout(poll, 900);
        })
        .catch(function () {
          fail('Could not get packaging progress');
        });
    }
  }

  function downloadSong(cid, songName) {
    if (!cid) return;
    var name = tidy(songName) || 'track';
    toast('Preparing "' + name + '"... the first download needs transcoding, please wait');
    triggerDownload('/download/song/' + encodeURIComponent(cid) + '.flac', name + '.flac');
  }

  function buildPanel() {
    var overlay = el('div', 'ms-dl-overlay');
    var wrap = el('div', 'ms-dl-panel');

    var head = el('div', 'ms-dl-head');
    var titleBox = el('div', 'ms-dl-title');
    titleBox.appendChild(el('div', 'ms-dl-kicker', 'MONSTER SIREN // LOCAL ARCHIVE'));
    titleBox.appendChild(el('h2', 'ms-dl-h1', 'Monster Siren - Download Center'));
    var sub = el('p', 'ms-dl-sub');
    sub.innerHTML = 'Audio from the official site. Metadata from NetEase Cloud Music <b>Monster Siren Records</b>';
    titleBox.appendChild(sub);
    head.appendChild(titleBox);

    var close = el('button', 'ms-dl-close');
    close.type = 'button';
    close.setAttribute('aria-label', 'Close');
    close.innerHTML = ICON_CLOSE;
    close.addEventListener('click', closePanel);
    head.appendChild(close);
    wrap.appendChild(head);

    var toolbar = el('div', 'ms-dl-toolbar');
    var tabs = el('div', 'ms-dl-tabs');
    var tabAlbums = el('button', 'ms-dl-tab is-active', 'Albums');
    var tabSongs = el('button', 'ms-dl-tab', 'Tracks');
    tabAlbums.type = tabSongs.type = 'button';
    tabAlbums.addEventListener('click', function () {
      switchView('albums');
    });
    tabSongs.addEventListener('click', function () {
      switchView('songs');
    });
    tabs.appendChild(tabAlbums);
    tabs.appendChild(tabSongs);
    toolbar.appendChild(tabs);

    var search = el('div', 'ms-dl-search');
    var input = el('input');
    input.type = 'search';
    input.placeholder = 'Search albums, tracks or artists...';
    input.setAttribute('autocomplete', 'off');
    input.addEventListener('input', function () {
      state.query = input.value.trim().toLowerCase();
      clearTimeout(input._t);
      input._t = setTimeout(render, 120);
    });
    search.appendChild(input);
    search.insertAdjacentHTML('beforeend', ICON_SEARCH);
    toolbar.appendChild(search);
    wrap.appendChild(toolbar);

    var body = el('div', 'ms-dl-body');
    body.setAttribute('data-ms-dl-body', '1');
    wrap.appendChild(body);

    var foot = el('div', 'ms-dl-foot');
    var stats = el('span', '', 'Loading library...');
    stats.setAttribute('data-ms-dl-stats', '1');
    foot.appendChild(stats);
    var links = el('span', '');
    links.innerHTML =
      '<a href="' + OFFICIAL + '" target="_blank" rel="noopener">Official site</a> / ' +
      '<a href="' + NEA_ARTIST + '" target="_blank" rel="noopener">NetEase artist</a>';
    foot.appendChild(links);
    wrap.appendChild(foot);

    overlay.appendChild(wrap);
    overlay.addEventListener('mousedown', function (e) {
      if (e.target === overlay) closePanel();
    });
    panel = { overlay: overlay, body: body, stats: stats, tabAlbums: tabAlbums, tabSongs: tabSongs, input: input };
    document.body.appendChild(overlay);
  }

  function switchView(view) {
    if (state.view === view) return;
    state.view = view;
    state.songLimit = 150;
    panel.tabAlbums.classList.toggle('is-active', view === 'albums');
    panel.tabSongs.classList.toggle('is-active', view === 'songs');
    render();
  }

  function openPanel() {
    if (!panel) buildPanel();
    panel.overlay.classList.add('is-open');
    if (!state.catalog && !state.loading) loadCatalog();
    else render();
    setTimeout(function () {
      if (panel && panel.input) panel.input.focus();
    }, 320);
  }

  function closePanel() {
    if (!panel) return;
    panel.overlay.classList.remove('is-open');
  }

  /* ------------------------------------------------------------------ */
  /* Deezer streaming exclusives                                        */
  /* ------------------------------------------------------------------ */

  function buildDeezerPanel() {
    var overlay = el('div', 'ms-dl-overlay ms-dz-overlay');
    var wrap = el('div', 'ms-dl-panel ms-dz-panel');

    var head = el('div', 'ms-dl-head');
    var titleBox = el('div', 'ms-dl-title');
    titleBox.appendChild(el('div', 'ms-dl-kicker', 'MONSTER SIREN // NETEASE SINGLES'));
    titleBox.appendChild(el('h2', 'ms-dl-h1', 'Singles'));
    var sub = el('p', 'ms-dl-sub');
    sub.innerHTML =
      'Singles released on Monster Siren Records\u2019 streaming catalog. ' +
      'Metadata and cover art come from <b>NetEase</b>; every track plays in full ' +
      'from the label\u2019s official YouTube and SoundCloud uploads.';
    titleBox.appendChild(sub);
    head.appendChild(titleBox);

    var close = el('button', 'ms-dl-close');
    close.type = 'button';
    close.setAttribute('aria-label', 'Close');
    close.innerHTML = ICON_CLOSE;
    close.addEventListener('click', closeDeezer);
    head.appendChild(close);
    wrap.appendChild(head);

    var body = el('div', 'ms-dl-body');
    body.setAttribute('data-ms-dz-body', '1');
    wrap.appendChild(body);

    var foot = el('div', 'ms-dl-foot');
    var stats = el('span', '', 'NetEase metadata / official players only');
    foot.appendChild(stats);
    var links = el('span', '');
    links.innerHTML =
      '<a href="' + NEA_ARTIST + '" target="_blank" rel="noopener">NetEase artist</a> / ' +
      '<a class="ms-dz-label" href="https://music.163.com/#/artist/album?id=32540734" target="_blank" rel="noopener">NetEase albums</a>';
    foot.appendChild(links);
    wrap.appendChild(foot);

    overlay.appendChild(wrap);
    overlay.addEventListener('mousedown', function (e) {
      if (e.target === overlay) closeDeezer();
    });
    dzPanel = { overlay: overlay, body: body, stats: stats };
    document.body.appendChild(overlay);
  }

  function openDeezer() {
    if (!dzPanel) buildDeezerPanel();
    dzPanel.overlay.classList.add('is-open');
    if (!dzDoc && !dzLoading) loadDeezer();
    else renderDeezer();
  }

  function openStreamingAlbum(cid) {
    if (!cid) return;
    if (!dzPanel) buildDeezerPanel();
    dzPanel.overlay.classList.add('is-open');
    stopDeezerStream();
    dzPanel.body.scrollTop = 0;

    function show() {
      var list = (dzDoc && dzDoc.albums) || [];
      dzAlbum = null;
      for (var i = 0; i < list.length; i++) {
        if (list[i].cid === cid) dzAlbum = list[i];
      }
      renderDeezer();
    }

    if (dzDoc && (dzDoc.albums || []).length) {
      show();
      return;
    }
    dzLoading = true;
    dzError = null;
    renderDeezer();
    fetch('/api/local/exclusives')
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        dzDoc = data || {};
        dzLoading = false;
        show();
      })
      .catch(function (err) {
        dzLoading = false;
        dzError = 'Could not load the album (' + err.message + ')';
        renderDeezer();
      });
  }

  function closeDeezer() {
    stopDeezerStream(true);
    dzAlbum = null;
    if (dzPanel) dzPanel.overlay.classList.remove('is-open');
  }

  function loadDeezer() {
    dzLoading = true;
    dzError = null;
    renderDeezer();
    fetch('/api/local/exclusives')
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        dzDoc = data || {};
        dzLoading = false;
        renderDeezer();
      })
      .catch(function (err) {
        dzLoading = false;
        dzError = 'Could not load the streaming exclusives (' + err.message + ')';
        renderDeezer();
      });
  }

  function renderDeezer() {
    if (!dzPanel) return;
    var body = dzPanel.body;
    clear(body);

    if (dzLoading) {
      body.appendChild(el('div', 'ms-dl-empty', 'Loading streaming exclusives...'));
      return;
    }
    if (dzError) {
      var err = el('div', 'ms-dl-empty');
      err.appendChild(el('div', '', dzError));
      var retry = el('button', 'ms-dl-btn', 'Retry');
      retry.type = 'button';
      retry.style.marginTop = '18px';
      retry.addEventListener('click', loadDeezer);
      err.appendChild(retry);
      body.appendChild(err);
      return;
    }

    if (dzAlbum) renderDeezerAlbum(dzAlbum);
    else renderDeezerGrid();
  }

  function releaseYear(value) {
    if (!value) return '';
    var d = new Date(Number(value));
    if (isNaN(d.getTime())) return '';
    return String(d.getFullYear());
  }

  function releaseDate(value) {
    if (!value) return '';
    var d = new Date(Number(value));
    if (isNaN(d.getTime())) return '';
    var months = [
      'January', 'February', 'March', 'April', 'May', 'June',
      'July', 'August', 'September', 'October', 'November', 'December'
    ];
    return months[d.getMonth()] + ' ' + d.getDate() + ', ' + d.getFullYear();
  }

  function renderDeezerGrid() {
    var body = dzPanel.body;
    var doc = dzDoc || {};
    var albums = doc.albums || [];
    var artist = doc.artist || {};

    var note = el(
      'div',
      'ms-dz-note',
      'Seven singles released on the label\u2019s streaming catalog. Cover art and credits ' +
        'come from NetEase; every track plays in full from the official YouTube or SoundCloud ' +
        'upload. No local audio.'
    );
    body.appendChild(note);

    if (artist.avatar) {
      var strip = el('div', 'ms-dz-artist');
      var avatar = el('img', 'ms-dz-avatar');
      avatar.src = artist.avatar;
      avatar.alt = 'Monster Siren Records';
      avatar.addEventListener('error', function () {
        avatar.style.display = 'none';
      });
      strip.appendChild(avatar);
      var who = el('div', 'ms-dz-who');
      who.appendChild(el('div', 'ms-dz-who-name', tidy(artist.name || 'Monster Siren Records')));
      who.appendChild(el('div', 'ms-dz-who-sub', 'NetEase artist \u00b7 312 releases \u00b7 7 singles'));
      strip.appendChild(who);
      var open = el('a', 'ms-dz-who-link', 'NetEase artist \u2197');
      open.href = artist.url || NEA_ARTIST;
      open.target = '_blank';
      open.rel = 'noopener';
      strip.appendChild(open);
      body.appendChild(strip);
    }

    if (!albums.length) {
      body.appendChild(el('div', 'ms-dl-empty', 'No albums found'));
      return;
    }

    var grid = el('div', 'ms-dz-grid');
    albums.forEach(function (album) {
      grid.appendChild(deezerAlbumCard(album));
    });
    body.appendChild(grid);
  }

  function deezerAlbumCard(album) {
    var card = el('div', 'ms-dz-card');
    card.setAttribute('role', 'button');
    card.setAttribute('tabindex', '0');
    card.setAttribute('data-dz-album', album.cid);

    var art = el('div', 'ms-dz-card-art');
    if (album.cover) {
      var img = el('img');
      img.loading = 'lazy';
      img.src = album.cover;
      img.alt = (album.name || '') + ' cover';
      img.addEventListener('error', function () {
        img.style.display = 'none';
      });
      art.appendChild(img);
    } else {
      art.appendChild(el('div', 'ms-dl-cover-fallback', 'MSR'));
    }
    art.appendChild(el('span', 'ms-dz-card-badge', 'NetEase'));
    card.appendChild(art);

    card.appendChild(el('div', 'ms-dz-card-name', tidy(album.name || '')));
    card.appendChild(
      el('div', 'ms-dz-card-artists', fmtArtists(album.displayArtists || album.artists))
    );

    var foot = el('div', 'ms-dz-card-foot');
    foot.appendChild(el('span', '', releaseYear(album.publishTime)));
    foot.appendChild(el('span', '', (album.tracks || []).length + ' track'));
    card.appendChild(foot);

    function openAlbum() {
      dzAlbum = album;
      stopDeezerStream();
      renderDeezer();
    }
    card.addEventListener('click', openAlbum);
    card.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        openAlbum();
      }
    });

    return card;
  }

  function renderDeezerAlbum(album) {
    var body = dzPanel.body;

    var back = el('button', 'ms-dz-back');
    back.type = 'button';
    back.innerHTML =
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>' +
      '<span>All singles</span>';
    back.addEventListener('click', function () {
      stopDeezerStream();
      dzAlbum = null;
      renderDeezer();
    });
    body.appendChild(back);

    var head = el('div', 'ms-dz-album');
    var art = el('div', 'ms-dz-album-art');
    if (album.cover) {
      var img = el('img');
      img.src = album.cover;
      img.alt = (album.name || '') + ' cover';
      art.appendChild(img);
    } else {
      art.appendChild(el('div', 'ms-dl-cover-fallback', 'MSR'));
    }
    head.appendChild(art);

    var info = el('div', 'ms-dz-album-info');
    info.appendChild(el('div', 'ms-dz-album-kicker', 'NETEASE SINGLE'));
    info.appendChild(el('h3', 'ms-dz-album-name', tidy(album.name || '')));
    info.appendChild(
      el('div', 'ms-dz-album-artists', fmtArtists(album.displayArtists || album.artists))
    );
    var meta = el('div', 'ms-dz-album-meta');
    if (album.publishTime) meta.appendChild(el('span', '', releaseDate(album.publishTime)));
    meta.appendChild(el('span', '', (album.tracks || []).length + ' track'));
    meta.appendChild(el('span', 'is-lock', 'Streaming only \u00b7 no local FLAC'));
    info.appendChild(meta);

    var links = el('div', 'ms-dz-links');
    if (album.url) {
      var nea = el('a', 'ms-dz-link', 'NetEase album \u2197');
      nea.href = album.url;
      nea.target = '_blank';
      nea.rel = 'noopener';
      links.appendChild(nea);
    }
    var track = (album.tracks || [])[0];
    if (track && track.links && track.links.deezer) {
      var dz = el('a', 'ms-dz-link', 'Deezer \u2197');
      dz.href = track.links.deezer;
      dz.target = '_blank';
      dz.rel = 'noopener';
      links.appendChild(dz);
    }
    if (links.childNodes.length) info.appendChild(links);

    head.appendChild(info);
    body.appendChild(head);

    var list = el('div', 'ms-dz-tracks');
    (album.tracks || []).forEach(function (t) {
      list.appendChild(deezerTrackRow(t));
    });
    body.appendChild(list);

    body.appendChild(
      el(
        'div',
        'ms-dz-foot-note',
        'Playback uses the label\u2019s official upload. Nothing is downloaded or extracted.'
      )
    );
  }

  function deezerTrackRow(track) {
    var holder = el('div', 'ms-dz-track');
    holder.setAttribute('data-dz-track', track.id);

    var row = el('div', 'ms-dz-track-main');

    var play = el('button', 'ms-dz-play');
    play.type = 'button';
    play.innerHTML = ICON_PLAY;
    play.setAttribute('data-dz-play', track.id);
    play.setAttribute('aria-label', 'Play full track');
    if (track.stream) {
      play.addEventListener('click', function (e) {
        e.stopPropagation();
        toggleDeezerStream(track);
      });
    } else {
      play.disabled = true;
    }
    row.appendChild(play);

    var text = el('div', 'ms-dz-track-text');
    text.appendChild(el('div', 'ms-dz-track-name', tidy(track.displayName || track.name)));
    var bits = [fmtArtists(track.displayArtists || track.artists)];
    if (track.duration) bits.push(fmtTime(Math.round(track.duration / 1000)));
    text.appendChild(el('div', 'ms-dz-track-info', bits.join(' \u00b7 ')));
    row.appendChild(text);

    var links = el('div', 'ms-dz-track-links');
    if (track.stream) {
      links.appendChild(el('span', 'ms-dl-tag is-yt', track.stream.provider + ' full'));
    }
    if (track.links && track.links.netease) {
      var nea = el('a', 'ms-dz-link', 'NetEase');
      nea.href = track.links.netease;
      nea.target = '_blank';
      nea.rel = 'noopener';
      links.appendChild(nea);
    }
    if (track.stream) {
      var src = el('a', 'ms-dz-link', 'Source \u2197');
      src.href = track.stream.url;
      src.target = '_blank';
      src.rel = 'noopener';
      links.appendChild(src);
    }
    row.appendChild(links);

    holder.appendChild(row);
    return holder;
  }

  function stopDeezerStream() {
    if (dzStream && dzStream.box && dzStream.box.parentNode) {
      dzStream.box.parentNode.removeChild(dzStream.box);
    }
    var id = dzStream && dzStream.id;
    dzStream = null;
    if (!dzPanel || !id) return;
    var button = dzPanel.body.querySelector('[data-dz-play="' + id + '"]');
    if (button) {
      button.innerHTML = ICON_PLAY;
      button.classList.remove('is-playing');
      button.setAttribute('aria-label', 'Play full track');
    }
  }

  function toggleDeezerStream(track) {
    if (!track || !track.stream) return;
    if (dzStream && dzStream.id === track.id) {
      stopDeezerStream();
      return;
    }
    stopDeezerStream();
    // Never let an official stream run over local audio.
    if (audioEl) {
      try {
        if (!audioEl.paused) {
          audioEl.pause();
          setStorePlaying(false);
        }
      } catch (e) {}
    }
    if (!dzPanel) return;
    var holder = dzPanel.body.querySelector('[data-dz-track="' + track.id + '"]');
    if (!holder) return;

    var box = el('div', 'ms-dz-media');
    var frameWrap = el('div', 'ms-dz-frame');
    var frame = document.createElement('iframe');
    frame.src = track.stream.embed;
    frame.title = tidy(track.displayName || track.name) + ' on ' + track.stream.provider;
    frame.allow =
      'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
    frame.allowFullscreen = true;
    frame.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
    frameWrap.appendChild(frame);
    box.appendChild(frameWrap);
    box.appendChild(
      el(
        'div',
        'ms-dz-media-foot',
        'Official ' + track.stream.provider + ' upload \u00b7 full track \u00b7 no download'
      )
    );
    holder.appendChild(box);

    dzStream = { id: track.id, box: box };
    var button = dzPanel.body.querySelector('[data-dz-play="' + track.id + '"]');
    if (button) {
      button.innerHTML = ICON_PAUSE;
      button.classList.add('is-playing');
      button.setAttribute('aria-label', 'Stop playback');
    }
    try {
      box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    } catch (e) {}
  }

  function loadCatalog() {
    state.loading = true;
    state.error = null;
    render();
    fetch('/api/local/catalog')
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        state.catalog = data;
        state.loading = false;
        albumById = {};
        songById = {};
        (data.albums || []).forEach(function (a) {
          albumById[a.cid] = a;
        });
        (data.songs || []).forEach(function (s) {
          songById[s.cid] = s;
        });
        if (panel) {
          panel.stats.textContent =
            data.stats.albums + ' albums / ' +
            data.stats.songs + ' tracks / ' +
            data.stats.matchedSongs + ' NetEase matches';
        }
        render();
      })
      .catch(function () {
        state.loading = false;
        state.error = 'Could not load the local library';
        render();
      });
  }

  function albumCover(album) {
    if (album && album.coverUrl) {
      var img = el('img', 'ms-dl-cover');
      img.loading = 'lazy';
      img.alt = album.name || '';
      img.src = album.coverUrl;
      img.addEventListener('error', function () {
        img.style.display = 'none';
      });
      return img;
    }
    return el('div', 'ms-dl-cover-fallback', 'MSR');
  }

  function albumMatches(album, q) {
    if (!q) return true;
    var hay = [album.name, album.artistes && album.artistes.join(' '), album.nea && album.nea.name]
      .join(' ')
      .toLowerCase();
    if (hay.indexOf(q) >= 0) return true;
    var songs = album.songs || [];
    for (var i = 0; i < songs.length; i++) {
      var s = songs[i];
      var sh = [s.name, s.artists && s.artists.join(' '), s.nea && s.nea.name].join(' ').toLowerCase();
      if (sh.indexOf(q) >= 0) return true;
    }
    return false;
  }

  function songMatches(song, q) {
    if (!q) return true;
    var album = albumById[song.albumCid] || {};
    var hay = [
      song.name,
      song.artists && song.artists.join(' '),
      song.nea && song.nea.name,
      song.nea && song.nea.artists && song.nea.artists.join(' '),
      album.name
    ]
      .join(' ')
      .toLowerCase();
    return hay.indexOf(q) >= 0;
  }

  function render() {
    if (!panel) return;
    var body = panel.body;
    clear(body);

    if (state.loading) {
      body.appendChild(el('div', 'ms-dl-empty', 'Loading library...'));
      return;
    }
    if (state.error) {
      var err = el('div', 'ms-dl-empty');
      err.appendChild(el('div', '', state.error));
      var retry = el('button', 'ms-dl-btn', 'Retry');
      retry.type = 'button';
      retry.style.marginTop = '18px';
      retry.addEventListener('click', function () {
        state.catalog = null;
        loadCatalog();
      });
      err.appendChild(retry);
      body.appendChild(err);
      return;
    }
    if (!state.catalog) return;

    if (state.view === 'albums') renderAlbums(body);
    else renderSongs(body);
  }

  function renderAlbums(body) {
    var albums = state.catalog.albums || [];
    var frag = document.createDocumentFragment();
    var shown = 0;
    albums.forEach(function (album) {
      if (!albumMatches(album, state.query)) return;
      shown++;
      frag.appendChild(albumRow(album));
    });
    if (!shown) {
      body.appendChild(el('div', 'ms-dl-empty', 'No matching albums'));
      return;
    }
    body.appendChild(frag);
  }

  function albumRow(album) {
    var row = el('div', 'ms-dl-row');
    row.appendChild(albumCover(album));

    var meta = el('div', 'ms-dl-meta');
    meta.appendChild(el('div', 'ms-dl-name', tidy(album.name)));
    var info = el('div', 'ms-dl-info');
    info.appendChild(document.createTextNode(fmtArtists(album.artistes) + ' / ' + (album.songCount || 0) + ' tracks'));
    var tag = el('span', 'ms-dl-tag' + (album.nea ? '' : ' is-muted'), album.nea ? 'NetEase matched' : 'Official data');
    info.appendChild(tag);
    meta.appendChild(info);
    row.appendChild(meta);

    var actions = el('div', 'ms-dl-actions');
    if (album.nea && album.nea.url) {
      var nea = el('a', 'ms-dl-ext', 'NetEase');
      nea.href = album.nea.url;
      nea.target = '_blank';
      nea.rel = 'noopener';
      actions.appendChild(nea);
    }
    var dl = el('button', 'ms-dl-btn', 'Download album');
    dl.type = 'button';
    dl.addEventListener('click', function (e) {
      e.stopPropagation();
      downloadAlbum(album.cid, dl, tidy(album.name));
    });
    actions.appendChild(dl);

    var caret = el('div', 'ms-dl-caret');
    caret.innerHTML = ICON_CARET;
    caret.setAttribute('title', 'Expand tracks');
    actions.appendChild(caret);
    row.appendChild(actions);

    var tracks = el('div', 'ms-dl-tracks');
    (album.songs || []).forEach(function (song, idx) {
      tracks.appendChild(trackRow(song, idx, album));
    });
    if (!(album.songs || []).length) {
      tracks.appendChild(el('div', 'ms-dl-info', 'No track data'));
    }

    function toggle() {
      var open = tracks.classList.toggle('is-open');
      row.classList.toggle('is-open', open);
    }
    row.addEventListener('click', toggle);
    row.style.cursor = 'pointer';

    var wrap = document.createDocumentFragment();
    wrap.appendChild(row);
    wrap.appendChild(tracks);
    return wrap;
  }

  function trackRow(song, idx, album) {
    var track = el('div', 'ms-dl-track');
    var no = (song.nea && song.nea.track) || idx + 1;
    track.appendChild(el('span', 'ms-dl-track-no', String(no).padStart(2, '0')));
    track.appendChild(el('span', 'ms-dl-track-name', tidy((song.nea && song.nea.name) || song.name)));
    track.appendChild(el('span', 'ms-dl-track-artist', fmtArtists((song.nea && song.nea.artists) || song.artists)));

    if (song.nea && song.nea.url) {
      var nea = el('a', 'ms-dl-ext', 'NetEase');
      nea.href = song.nea.url;
      nea.target = '_blank';
      nea.rel = 'noopener';
      nea.addEventListener('click', function (e) {
        e.stopPropagation();
      });
      track.appendChild(nea);
    }
    var dl = el('button', 'ms-dl-btn', 'Download');
    dl.type = 'button';
    dl.addEventListener('click', function (e) {
      e.stopPropagation();
      downloadSong(song.cid, song.name);
    });
    track.appendChild(dl);
    return track;
  }

  function renderSongs(body) {
    var songs = (state.catalog.songs || []).filter(function (s) {
      return songMatches(s, state.query);
    });
    if (!songs.length) {
      body.appendChild(el('div', 'ms-dl-empty', 'No matching tracks'));
      return;
    }
    var visible = songs.slice(0, state.songLimit);
    var frag = document.createDocumentFragment();
    visible.forEach(function (song) {
      var album = albumById[song.albumCid] || {};
      var row = el('div', 'ms-dl-row');
      row.appendChild(albumCover(album));
      var meta = el('div', 'ms-dl-meta');
      meta.appendChild(el('div', 'ms-dl-name', tidy((song.nea && song.nea.name) || song.name)));
      var info = el('div', 'ms-dl-info');
      var no = song.nea && song.nea.track;
      var prefix = no ? String(no).padStart(2, '0') + ' / ' : '';
      info.appendChild(
        document.createTextNode(prefix + fmtArtists((song.nea && song.nea.artists) || song.artists) + ' / ' + tidy(album.name || ''))
      );
      var tag = el('span', 'ms-dl-tag' + (song.nea ? '' : ' is-muted'), song.nea ? 'Matched' : 'Not matched');
      info.appendChild(tag);
      meta.appendChild(info);
      row.appendChild(meta);

      var actions = el('div', 'ms-dl-actions');
      if (song.nea && song.nea.url) {
        var nea = el('a', 'ms-dl-ext', 'NetEase');
        nea.href = song.nea.url;
        nea.target = '_blank';
        nea.rel = 'noopener';
        actions.appendChild(nea);
      }
      var dl = el('button', 'ms-dl-btn', 'Download');
      dl.type = 'button';
      dl.addEventListener('click', function () {
        downloadSong(song.cid, tidy(song.name));
      });
      actions.appendChild(dl);
      row.appendChild(actions);
      frag.appendChild(row);
    });
    body.appendChild(frag);

    if (songs.length > visible.length) {
      var more = el('div', 'ms-dl-more');
      var btn = el('button', 'ms-dl-btn is-ghost', 'Load more (' + visible.length + ' / ' + songs.length + ')');
      btn.type = 'button';
      btn.addEventListener('click', function () {
        state.songLimit += 200;
        render();
      });
      more.appendChild(btn);
      body.appendChild(more);
    }
  }

  /* ------------------------------------------------------------------ */
  /* In-page injections                                                 */
  /* ------------------------------------------------------------------ */

  function injectNav() {
    var nav = document.querySelector('nav');
    if (!nav) return;
    // The local mirror has no account system: drop the whole login group.
    // React can re-create it on re-render, so this runs every tick.
    var userGroup = nav.querySelector('[class*="userGroup"]');
    if (userGroup) userGroup.remove();
    var ref = nav.querySelector('a[class*="navItem"]') || nav.querySelector('[class*="navItem"]');
    if (!ref) return;

    if (!nav.querySelector('.ms-dl-nav')) {
      var item = document.createElement('a');
      item.className = ref.className + ' ms-dl-nav';
      item.textContent = 'Download';
      item.setAttribute('data-cursor', 'pointer');
      item.setAttribute('role', 'button');
      item.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        openPanel();
      });
      nav.appendChild(item);
    }
  }

  function findAlbumByName(name) {
    if (!state.catalog || !name) return null;
    var albums = state.catalog.albums || [];
    for (var i = 0; i < albums.length; i++) {
      if (albums[i].name === name) return albums[i];
    }
    return null;
  }

  function currentAlbumCid(name) {
    var album = findAlbumByName(name);
    if (album) return album.cid;
    var cover = document.querySelector('[class*="albumDetail"] [data-album-cover-id]');
    var cid = cover && cover.getAttribute('data-album-cover-id');
    if (cid) return cid;
    return lastAlbumCid;
  }

  function bindAlbumButton(btn, cid, albumName) {
    // The album-detail DOM is reused by the SPA. Rebind whenever the visible
    // album changes so a button never keeps downloading the previous album
    // after using the back button.
    if (btn.dataset.msCid !== cid) {
      btn.dataset.msCid = cid;
      btn.dataset.busy = '';
      btn.classList.remove('is-busy', 'is-done');
      var textNode = btn.querySelector('span') || btn;
      textNode.textContent = 'Download album';
    }
    btn.dataset.msName = albumName;
    btn.title = 'Download "' + albumName + '"';
    btn.onclick = function (e) {
      if (e) {
        e.preventDefault();
        e.stopPropagation();
      }
      downloadAlbum(btn.dataset.msCid, btn, btn.dataset.msName);
    };
  }

  function removeAlbumButtons() {
    var nodes = document.querySelectorAll('.ms-album-dl');
    for (var i = 0; i < nodes.length; i++) nodes[i].remove();
  }

  function injectAlbumButton() {
    var detail = document.querySelector('[class*="albumDetail"]');
    var visible = detail && String(detail.className).indexOf('show___') >= 0;
    if (!visible) {
      // The SPA fades the album detail out by dropping its show class but
      // leaves its children in the DOM. Our button is not covered by the
      // site's per-element fade rules, so it must be removed explicitly.
      removeAlbumButtons();
      return;
    }
    var info = detail.querySelector('[class*="info___"]');
    if (!info) return;
    // Only the album-detail overlay has the intro block; the player page has
    // the same info container but no intro.
    if (!info.querySelector('[class*="intro___"]')) return;
    var nameEl = info.querySelector('[class*="name___"]');
    var name = nameEl && tidy(nameEl.innerText);
    if (!name) return;
    var cid = currentAlbumCid(name);
    if (!cid) return;
    // The seven streaming-catalogue albums never offer a local FLAC download.
    if (String(cid).indexOf('nea-') === 0) {
      removeAlbumButtons();
      return;
    }

    var albumName = (albumById[cid] && albumById[cid].name) || name;
    var btn = info.querySelector('.ms-album-dl');
    if (!btn) {
      btn = el('div', 'ms-album-dl');
      btn.setAttribute('data-cursor', 'pointer');
      btn.innerHTML = '<span>Download album</span>' + ICON_DL;
      info.appendChild(btn);
    }
    bindAlbumButton(btn, cid, albumName);
  }

  function getSongMap(cid) {
    if (!songMapCache[cid]) {
      songMapCache[cid] = fetch('/api/local/song/' + encodeURIComponent(cid))
        .then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        })
        .then(function (data) {
          return (data.albumDetail && data.albumDetail.songs) || [];
        })
        .catch(function () {
          return [];
        });
    }
    return songMapCache[cid];
  }

  function playerRoot() {
    var page = document.querySelector('[class*="musicPlayPage"]');
    if (page && page.querySelector('[class*="sideList"]')) return page;
    page = document.querySelector('[class*="pageMusic"]');
    if (page && page.querySelector('[class*="sideList"]')) return page;
    return null;
  }

  function playerActive(page) {
    if (!page || page.getAttribute('data-transition-status') === 'exited') return false;
    if (parseFloat(getComputedStyle(page).opacity || '0') > 0.05) return true;
    // pageMusic keeps its root fully transparent and fades its album list /
    // album detail layers instead, so check those before reporting hidden.
    var layers = page.querySelectorAll(
      '[class*="albumDetail___"], [class*="albumSelectArea___"], [class*="musicPlayPage"]'
    );
    for (var i = 0; i < layers.length; i++) {
      if (parseFloat(getComputedStyle(layers[i]).opacity || '0') > 0.05) return true;
    }
    return false;
  }

  function playerName(page) {
    var node =
      page.querySelector('[class*="title___"] [class*="mainTitle___"]') ||
      page.querySelector('[class*="albumDetail"] [class*="name___"] span') ||
      page.querySelector('[class*="albumDetail"] [class*="name___"]');
    return node ? tidy(node.textContent || node.innerText) : 'Current track';
  }

  function bindHeaderButton(page, cid, titleName) {
    var header = page.querySelector('[class*="sideList"] [class*="header"]');
    if (!header) return;
    var btn = header.querySelector('.ms-player-dl');
    if (!btn) {
      btn = el('div', 'ms-player-dl');
      btn.setAttribute('data-cursor', 'pointer');
      btn.innerHTML = ICON_DL + '<span>Download</span>';
      header.appendChild(btn);
    }
    if (btn.dataset.msCid !== cid) {
      btn.dataset.msCid = cid;
      btn.querySelector('span').textContent = 'Download';
    }
    btn.dataset.msName = titleName;
    btn.title = 'Download "' + titleName + '"';
    btn.onclick = function (e) {
      if (e) {
        e.preventDefault();
        e.stopPropagation();
      }
      downloadSong(btn.dataset.msCid, btn.dataset.msName);
    };
  }

  function itemSongName(item) {
    var node =
      item.querySelector('[class*="itemTitle"] [class*="content"]') ||
      item.querySelector('[class*="itemTitle"] span') ||
      item.querySelector('[class*="itemTitle"]');
    return node ? tidy(node.textContent || node.innerText) : '';
  }

  function bindRowButton(btn, song) {
    var name = tidy(song.name);
    if (btn.dataset.msCid !== song.cid) {
      btn.dataset.msCid = song.cid;
    }
    btn.dataset.msName = name;
    btn.title = 'Download "' + name + '"';
    btn.onclick = function (e) {
      if (e) {
        e.preventDefault();
        e.stopPropagation();
      }
      downloadSong(btn.dataset.msCid, btn.dataset.msName);
    };
  }

  function injectPlayerRows(cid) {
    getSongMap(cid).then(function (songs) {
      var m = (location.pathname || location.href).match(/\/music\/(\d+)/);
      if (!m || m[1] !== cid) return;
      var page = playerRoot();
      if (!page || !playerActive(page)) return;
      var items = page.querySelectorAll('[class*="sideList"] [class*="listItem"]');
      if (!items.length) return;
      for (var i = 0; i < items.length; i++) {
        var item = items[i];
        var directCid = item.getAttribute('data-cid');
        if (!directCid) {
          var cidNode = item.querySelector('[data-cid]');
          if (cidNode) directCid = cidNode.getAttribute('data-cid');
        }
        var itemName = itemSongName(item);
        var song = null;
        if (directCid) {
          for (var j = 0; j < songs.length; j++) {
            if (String(songs[j].cid) === String(directCid)) {
              song = songs[j];
              break;
            }
          }
        }
        if (!song) {
          for (var k = 0; k < songs.length; k++) {
            if (songs[k].name === itemName) {
              song = songs[k];
              break;
            }
          }
        }
        if (!song) song = songs[i];
        if (!song) continue;
        var rowBtn = item.querySelector('.ms-row-dl');
        if (!rowBtn) {
          rowBtn = el('div', 'ms-row-dl');
          rowBtn.innerHTML = ICON_DL;
          rowBtn.addEventListener('mousedown', function (e) {
            e.stopPropagation();
            e.preventDefault();
          });
          item.appendChild(rowBtn);
        }
        bindRowButton(rowBtn, song);
      }
    });
  }

  function removePlayerButtons() {
    var nodes = document.querySelectorAll('.ms-player-dl, .ms-row-dl');
    for (var i = 0; i < nodes.length; i++) nodes[i].remove();
  }

  function injectPlayer() {
    var m = (location.pathname || location.href).match(/\/music\/(\d+)/);
    if (!m) {
      removePlayerButtons();
      return;
    }
    var cid = m[1];
    var page = playerRoot();
    if (!page || !playerActive(page)) {
      removePlayerButtons();
      return;
    }
    bindHeaderButton(page, cid, playerName(page));
    injectPlayerRows(cid);
  }

  /* ------------------------------------------------------------------ */
  /* Now-playing dock                                                   */
  /* ------------------------------------------------------------------ */

  function hookNetwork() {
    if (window.__msCidHook) return;
    window.__msCidHook = true;

    function capture(url) {
      if (!url) return;
      var s = String(url);
      var m = s.match(/\/api\/song\/(\d+)/) || s.match(/\/media\/audio\/(\d+)\.mp3/);
      if (m) lastSongCid = m[1];
    }
    window.__msCaptureSongCid = capture;

    var originalFetch = window.fetch;
    if (originalFetch) {
      window.fetch = function (input) {
        try {
          capture(typeof input === 'string' ? input : input && input.url);
        } catch (e) {}
        return originalFetch.apply(this, arguments);
      };
    }
    var originalOpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (method, url) {
      try {
        capture(url);
      } catch (e) {}
      return originalOpen.apply(this, arguments);
    };
  }

  function fmtTime(seconds) {
    var s = Math.max(0, Math.round(seconds || 0));
    var m = Math.floor(s / 60);
    var r = s % 60;
    return (m < 10 ? '0' : '') + m + ':' + (r < 10 ? '0' : '') + r;
  }

  /* The site's Dux store is the only stable source for track metadata: its
     headings deliberately scramble their text for a few frames after a
     change, so reading the DOM would copy placeholder glyphs into the dock. */
  function getStore() {
    if (window.__msStore && typeof window.__msStore.getState === 'function') {
      return window.__msStore;
    }
    var root = document.getElementById('root');
    if (!root) return null;
    var keys = Object.keys(root);
    var key = null;
    for (var k = 0; k < keys.length; k++) {
      if (keys[k].indexOf('__react') === 0) {
        key = keys[k];
        break;
      }
    }
    if (!key) return null;

    var seen = [];
    var queue = [root[key]];
    while (queue.length) {
      var node = queue.shift();
      if (!node || seen.indexOf(node) >= 0) continue;
      seen.push(node);
      var candidates = [node.stateNode, node.memoizedProps, node.pendingProps];
      for (var i = 0; i < candidates.length; i++) {
        var c = candidates[i];
        if (!c) continue;
        if (typeof c.dispatch === 'function' && typeof c.getState === 'function') {
          window.__msStore = c;
          return c;
        }
        if (c.store && typeof c.store.dispatch === 'function' && typeof c.store.getState === 'function') {
          window.__msStore = c.store;
          return c.store;
        }
      }
      if (node.child) queue.push(node.child);
      if (node.sibling) queue.push(node.sibling);
    }
    return null;
  }

  function storeState() {
    var store = getStore();
    if (!store) return null;
    try {
      return store.getState();
    } catch (e) {
      return null;
    }
  }

  var audioEl = null;

  function isSongAudio() {
    if (!audioEl) return false;
    var src = audioEl.currentSrc || audioEl.src || '';
    return /\/media\/audio\//.test(src) || /\.(mp3|flac|m4a|aac|ogg)(\?|$)/i.test(src);
  }

  function audioCid() {
    if (!isSongAudio()) return '';
    var src = audioEl.currentSrc || audioEl.src || '';
    var m = /(?:^|\/)(\d+)\.(?:mp3|flac|m4a|aac|ogg)(?:\?|$)/i.exec(src);
    return m ? m[1] : '';
  }

  function loadVolumeState() {
    try {
      var saved = parseFloat(localStorage.getItem('ms-np-volume'));
      if (isFinite(saved)) npVolume = Math.max(0, Math.min(1, saved));
      npMuted = localStorage.getItem('ms-np-muted') === '1';
    } catch (e) {}
  }

  function saveVolumeState() {
    try {
      localStorage.setItem('ms-np-volume', String(npVolume));
      localStorage.setItem('ms-np-muted', npMuted ? '1' : '0');
    } catch (e) {}
  }

  function applyVolumeToAudio() {
    if (!audioEl) return;
    try {
      audioEl.volume = npVolume;
      audioEl.muted = npMuted;
    } catch (e) {}
  }

  /* The site's volume slider is driven by the Redux store, not by the audio
     element. Bridge the store and the shared Now Playing state in both
     directions so moving either slider moves the other one. */
  function siteVolumeState() {
    var state = storeState();
    var player = state && state.player;
    if (!player) return null;
    return {
      volume: Math.max(0, Math.min(100, Number(player.volume) || 0)),
      muted: !!player.isMute
    };
  }

  function dispatchStore(action) {
    var store = getStore();
    if (!store) return;
    try {
      store.dispatch(action);
    } catch (e) {}
  }

  function paintSiteVolume() {
    var site = siteVolumeState();
    var pct = Math.round(site ? (site.muted ? 0 : site.volume) : npVolume * 100);
    var value = String(pct);
    var bottom = pct + '%';
    var panel =
      document.querySelector('.volumePanel___n4eWU') ||
      document.querySelector('[class*="volumePanel"]');
    if (panel) {
      var slider = panel.querySelector('.rc-slider');
      var handle = slider && slider.querySelector('.rc-slider-handle');
      var track = slider && slider.querySelector('.rc-slider-track');
      if (handle) {
        if (handle.getAttribute('aria-valuenow') !== value) {
          handle.setAttribute('aria-valuenow', value);
        }
        if (handle.style.bottom !== bottom) {
          handle.style.bottom = bottom;
          handle.style.top = 'auto';
        }
      }
      if (track && track.style.height !== bottom) track.style.height = bottom;
      panel.classList.toggle('ms-volume-muted', !!site && site.muted);
    }
  }

  function applyStoreVolume() {
    var site = siteVolumeState();
    if (!site) return;
    var next = Math.max(0, Math.min(1, site.volume / 100));
    if (Math.abs(next - npVolume) > 0.001 || site.muted !== npMuted) {
      npVolume = next;
      npMuted = site.muted;
      applyVolumeToAudio();
      saveVolumeState();
    }
    paintSiteVolume();
  }

  function setNowPlayingVolume(value) {
    var next = Math.max(0, Math.min(1, Number(value) || 0));
    npVolume = next;
    if (next > 0) npMuted = false;
    applyVolumeToAudio();
    saveVolumeState();
    dispatchStore({ type: 'player/setVolume', volume: Math.round(npVolume * 100) });
    paintSiteVolume();
    broadcastNowPlaying(true);
  }

  function setNowPlayingMuted(muted) {
    muted = !!muted;
    npMuted = muted;
    applyVolumeToAudio();
    saveVolumeState();
    var site = siteVolumeState();
    if (site && site.muted !== muted) {
      dispatchStore({ type: 'player/toggleMute' });
    }
    paintSiteVolume();
    broadcastNowPlaying(true);
  }

  function watchAudio(el) {
    if (!el || el.__msVolumeHooked) return;
    el.__msVolumeHooked = true;
    el.addEventListener('volumechange', function () {
      npVolume = Math.max(0, Math.min(1, el.volume));
      npMuted = !!el.muted;
      saveVolumeState();
      paintSiteVolume();
      broadcastNowPlaying(true);
    });
  }

  function hookAudio() {
    if (window.__msAudioHooked) return;
    var proto = window.HTMLMediaElement && window.HTMLMediaElement.prototype;
    if (!proto) return;
    window.__msAudioHooked = true;
    var nativePlay = proto.play;
    var nativePause = proto.pause;
    proto.play = function () {
      stopDeezerStream();
      audioEl = this;
      watchAudio(this);
      applyVolumeToAudio();
      return nativePlay.apply(this, arguments);
    };
    proto.pause = function () {
      audioEl = this;
      watchAudio(this);
      return nativePause.apply(this, arguments);
    };
  }

  function setStorePlaying(playing) {
    var store = getStore();
    if (!store) return;
    try {
      store.dispatch({ type: 'player/setIsPlaying', isPlaying: !!playing });
    } catch (e) {}
  }

  function siteControls() {
    var page = document.querySelector('[class*="musicPlayPage"]');
    if (page) {
      var control = page.querySelector('[class*="control___"]');
      if (control) {
        var buttons = control.querySelectorAll(':scope > [class*="iconWrapper"]');
        if (buttons.length >= 3) return buttons;
      }
    }
    // Album pages use the compact transport in the top playlist widget:
    // [repeat mode, previous, play/pause, next, volume].
    var dropdown = document.querySelector('[class*="playListDropDownControls"]');
    if (dropdown) {
      var out = [];
      var kids = dropdown.children;
      for (var i = 0; i < kids.length; i++) {
        var cls = String(kids[i].className || '');
        if (/controlMode|controlVolume/.test(cls)) continue;
        if (/control___/.test(cls)) out.push(kids[i]);
      }
      if (out.length >= 3) return out;
    }
    return null;
  }

  function playerControl(index) {
    var buttons = siteControls();
    return buttons ? buttons[index] || null : null;
  }

  function pressControl(index) {
    var btn = playerControl(index);
    if (!btn) return false;
    var inPlayPage = !!(btn.closest && btn.closest('[class*="musicPlayPage"]'));
    // The full player page listens to onMouseDownCapture for play/pause,
    // while the compact dropdown transport listens to click.
    if (index === 1 && inPlayPage) {
      btn.dispatchEvent(
        new MouseEvent('mousedown', { bubbles: true, cancelable: true, view: window, button: 0 })
      );
    } else {
      btn.click();
    }
    return true;
  }

  function changeTrack(direction) {
    if (pressControl(direction < 0 ? 0 : 2)) return;
    var store = getStore();
    if (!store) return;
    try {
      store.dispatch({ type: 'player/changeSong', direction: direction });
    } catch (e) {}
  }

  /* Album PLAY only selects the first track on this site: it never raises
     player.isPlaying, so the audio manager loads the source paused.  Arm the
     intent before React handles the click, then keep nudging playback until
     the first track is really running. */
  var autoplayUntil = 0;
  var autoplayNextTry = 0;

  function albumPlayButton(target) {
    if (!target || !target.closest) return null;
    var btn = target.closest('[class*="buttonPlay"]');
    if (!btn) return null;
    // Only the album-detail PLAY button, never a transport control.
    return btn.closest('[class*="albumDetail"]') ? btn : null;
  }

  function armAutoplay() {
    autoplayUntil = Date.now() + 15000;
    autoplayNextTry = Date.now() + 800;
    // The source effect reads isPlaying at the moment the new songDetail
    // arrives, so the flag has to be true before the album changes track.
    setStorePlaying(true);
  }

  function playControlButton() {
    var page = document.querySelector('[class*="musicPlayPage"]');
    var btn =
      (page && page.querySelector('[class*="controlPlay"]')) ||
      document.querySelector('[class*="playListDropDownControls"] [class*="controlPlay"]');
    if (btn) return btn;
    var controls = siteControls();
    return controls ? controls[1] || null : null;
  }

  function startPlayback() {
    if (audioEl && isSongAudio() && !audioEl.paused) return true;
    var btn = playControlButton();
    if (!btn) return false;
    if (btn.closest && btn.closest('[class*="musicPlayPage"]')) {
      btn.dispatchEvent(
        new MouseEvent('mousedown', { bubbles: true, cancelable: true, view: window, button: 0 })
      );
    } else {
      btn.click();
    }
    return true;
  }

  function driveAutoplay() {
    if (!autoplayUntil) return;
    var now = Date.now();
    if (audioEl && isSongAudio() && !audioEl.paused) {
      autoplayUntil = 0;
      return;
    }
    if (now > autoplayUntil) {
      autoplayUntil = 0;
      // Playback never started: stop insisting so the UI reflects reality.
      if (!(audioEl && isSongAudio() && !audioEl.paused)) setStorePlaying(false);
      return;
    }
    var state = storeState();
    var player = state && state.player;
    if (!player || !player.current) return;
    if (!player.isPlaying) setStorePlaying(true);
    if (now < autoplayNextTry) return;
    autoplayNextTry = now + 1200;
    // Source already loaded but paused (PLAY pressed on the album that is
    // already selected): resume it directly instead of toggling.
    if (audioEl && isSongAudio() && audioEl.readyState >= 1) {
      var result = audioEl.play();
      if (result && result.catch) result.catch(function () {});
      return;
    }
    startPlayback();
  }

  function togglePlayback() {
    if (pressControl(1)) return;
    var store = getStore();
    if (isSongAudio()) {
      if (audioEl.paused) {
        var result = audioEl.play();
        if (result && result.catch) result.catch(function () {});
        setStorePlaying(true);
      } else {
        audioEl.pause();
        // An explicit pause always wins over the album PLAY autoplay nudge.
        autoplayUntil = 0;
        setStorePlaying(false);
      }
      return;
    }
    if (!store) return;
    // Last resort: flip the store flag so the dock reflects a pause request.
    var state = storeState();
    var playing = !!(state && state.player && state.player.isPlaying);
    if (playing) autoplayUntil = 0;
    setStorePlaying(!playing);
  }

  function domPlayerInfo(page) {
    var titleNode =
      page.querySelector('[class*="mainTitle"] [class*="content"]') ||
      page.querySelector('[class*="mainTitle"]');
    var title = titleNode ? tidy(titleNode.textContent || titleNode.innerText) : '';
    if (!title) return null;
    var artistNode =
      page.querySelector('[class*="subTitle"] [class*="content"]') ||
      page.querySelector('[class*="subTitle"]');
    var artist = normArtist(artistNode ? artistNode.textContent : '') || ARTIST_NAME;
    var slider = page.querySelector('[class*="progressBar"] [role="slider"]');
    // The DOM transport has no reliable "is playing" class.  Trust the real
    // audio element (or the store flag) so the remote panel never flips back
    // to "Play" while a song is still running when this detail fallback is
    // used after switching between the two app windows.
    var state = storeState();
    var playing = !!(state && state.player && state.player.isPlaying);
    if (isSongAudio()) playing = !audioEl.paused;
    return {
      title: title,
      artist: artist,
      cover: coverFromPage(page),
      now: slider ? parseFloat(slider.getAttribute('aria-valuenow') || '0') : 0,
      max: slider ? parseFloat(slider.getAttribute('aria-valuemax') || '0') : 0,
      playing: playing,
      exited: page.getAttribute('data-transition-status') === 'exited',
      visible: playerActive(page)
    };
  }

  function coverFromPage(page) {
    var cover = '';
    var coverNode = page && page.querySelector('[class*="coverPic"]');
    if (coverNode) {
      var bg = getComputedStyle(coverNode).backgroundImage || '';
      var match = /url\((['"]?)(.*?)\1\)/.exec(bg);
      if (match && match[2] && match[2] !== 'none') cover = match[2];
    }
    return cover;
  }

  function currentTrackEntry(player) {
    var current = player && player.current;
    if (!current) return null;
    var list = (player && player.list) || [];
    for (var i = 0; i < list.length; i++) {
      if (String(list[i].cid) === String(current)) return list[i];
    }
    return null;
  }

  function playerInfo() {
    var page = document.querySelector('[class*="musicPlayPage"]');
    var state = storeState();
    var player = state && state.player;
    var current = player && player.current;
    var detail = (player && player.songDetail) || null;

    // songDetail is fetched asynchronously and can lag behind a fresh user
    // selection, so player.current normally wins.  If current is stale (not
    // in the loaded list at all), trust songDetail instead: the site can
    // advance the audio while leaving current behind, and discarding detail
    // here made the remote panel fall back to a DOM snapshot with no playing
    // state and flip back to "Play" on every focus change.
    if (detail && current && String(detail.cid) !== String(current) && currentTrackEntry(player)) {
      detail = null;
    }
    if (!detail && current) {
      var entry = currentTrackEntry(player);
      if (entry) {
        detail = {
          cid: entry.cid,
          name: entry.name,
          artists: entry.artists,
          albumCid: entry.albumCid
        };
      }
    }

    if ((!detail || !detail.name) && page) return domPlayerInfo(page);
    if (!detail || !detail.name) return null;

    var title = tidy(detail.name);
    if (!title) return null;
    if (npTitleOverride && String(npTitleOverride.cid) === String(detail.cid)) {
      title = npTitleOverride.title;
    }

    var artist = fmtArtists(detail.artists);

    var album = state && state.musicPlay && state.musicPlay.albumDetail;
    var cover = '';
    if (album && album.coverUrl && String(album.cid) === String(detail.albumCid)) {
      cover = album.coverUrl;
    } else if (detail.albumCid && albumById[detail.albumCid] && albumById[detail.albumCid].coverUrl) {
      cover = albumById[detail.albumCid].coverUrl;
    } else if (page) {
      cover = coverFromPage(page);
    }

    var now = 0;
    var max = 0;
    if (isSongAudio()) {
      if (isFinite(audioEl.currentTime)) now = audioEl.currentTime;
      if (isFinite(audioEl.duration) && audioEl.duration > 0) max = audioEl.duration;
    }
    if (!max) {
      var slider =
        (page && page.querySelector('[class*="progressBar"] [role="slider"]')) ||
        document.querySelector('[class*="progressBar"] [role="slider"]');
      if (slider) {
        if (!now) now = parseFloat(slider.getAttribute('aria-valuenow') || '0') || 0;
        max = parseFloat(slider.getAttribute('aria-valuemax') || '0') || 0;
      }
    }

    var playing = !!(player && player.isPlaying);
    if (isSongAudio()) playing = !audioEl.paused;

    return {
      title: title,
      artist: artist,
      cover: cover,
      now: now,
      max: max,
      playing: playing,
      exited: page ? page.getAttribute('data-transition-status') === 'exited' : true,
      visible: page ? playerActive(page) : false
    };
  }

  function currentAlbumInfo(player) {
    var current = player && player.current;
    if (!current) return null;
    var state = storeState();
    var ad = (state && state.musicPlay && state.musicPlay.albumDetail) || null;
    var albumCid = '';
    var entry = currentTrackEntry(player);
    if (entry && entry.albumCid) albumCid = entry.albumCid;
    // songDetail lags one selection behind; only trust it for this track.
    var detail = player.songDetail;
    if (detail && detail.albumCid &&
        (String(detail.cid) === String(current) || !currentTrackEntry(player))) {
      albumCid = detail.albumCid;
    }
    if (!albumCid && ad) {
      var songs = ad.songs || [];
      for (var i = 0; i < songs.length; i++) {
        if (String(songs[i].cid) === String(current)) {
          albumCid = ad.cid;
          break;
        }
      }
    }
    if (!albumCid) return null;
    albumCid = String(albumCid);
    var name = '';
    if (ad && String(ad.cid) === albumCid && ad.name) name = ad.name;
    if (!name && albumById[albumCid] && albumById[albumCid].name) name = albumById[albumCid].name;
    return { cid: albumCid, name: tidy(name) };
  }

  function albumTracks(cid) {
    if (!albumTracksCache[cid]) {
      albumTracksCache[cid] = fetch('/api/local/album/' + encodeURIComponent(cid))
        .then(function (r) {
          return r.ok ? r.json() : null;
        })
        .catch(function () {
          return null;
        });
    }
    return albumTracksCache[cid];
  }

  /* Route changes made by the site go through its router history object, not
     through window.history.  The dock lives outside React, so keep a
     reference to that history for the "open the chosen track" navigation. */
  var cachedHistory = null;

  function getHistory() {
    if (cachedHistory) return cachedHistory;
    if (window.__msHistory && typeof window.__msHistory.push === 'function') {
      cachedHistory = window.__msHistory;
      return cachedHistory;
    }
    var root = document.getElementById('root');
    if (!root) return null;
    var keys = Object.keys(root);
    var key = null;
    for (var k = 0; k < keys.length; k++) {
      if (keys[k].indexOf('__react') === 0) {
        key = keys[k];
        break;
      }
    }
    if (!key) return null;

    var seen = [];
    var queue = [root[key]];
    while (queue.length) {
      var node = queue.shift();
      if (!node || seen.indexOf(node) >= 0) continue;
      seen.push(node);
      var candidates = [node.memoizedProps, node.pendingProps, node.stateNode];
      for (var i = 0; i < candidates.length; i++) {
        var c = candidates[i];
        if (!c) continue;
        if (c.history && typeof c.history.push === 'function' && c.history.location) {
          cachedHistory = c.history;
          window.__msHistory = cachedHistory;
          return cachedHistory;
        }
        if (
          typeof c.push === 'function' &&
          typeof c.replace === 'function' &&
          typeof c.listen === 'function' &&
          c.location
        ) {
          cachedHistory = c;
          window.__msHistory = cachedHistory;
          return cachedHistory;
        }
      }
      if (node.child) queue.push(node.child);
      if (node.sibling) queue.push(node.sibling);
    }
    return null;
  }

  function openSongPage(cid) {
    var path = '/music/' + cid;
    var state = storeState();
    var router = state && state.router && state.router.location;
    if (router && router.pathname === path) return;
    var hist = getHistory();
    if (hist && typeof hist.push === 'function') {
      try {
        hist.push(path);
        return;
      } catch (e) {}
    }
    // Fallback for an unknown router shape: update the URL and let the
    // history listener rebuild the route.
    try {
      window.history.pushState(window.history.state, '', path);
      window.dispatchEvent(new PopStateEvent('popstate', { state: window.history.state }));
    } catch (e) {}
  }

  function currentCid() {
    var state = storeState();
    var player = state && state.player;
    var current = String((player && player.current) || lastSongCid || '');
    // If the store kept an obsolete selection that is not even in its list,
    // mirror the track that is actually loaded instead of flipping back to
    // the stale title whenever focus moves between the two windows.
    if (player && current && !currentTrackEntry(player)) {
      var detailCid = player.songDetail && player.songDetail.cid;
      if (detailCid) return String(detailCid);
      var playingCid = audioCid();
      if (playingCid) return playingCid;
    }
    return current;
  }

  function selectNpSong(cid) {
    cid = String(cid);
    var store = getStore();
    if (!store) return;
    var state = storeState();
    var player = state && state.player;
    var same = !!(player && String(player.current || '') === cid);
    if (same) {
      // Re-selecting the current row should resume it, never restart it.
      if (audioEl && isSongAudio()) {
        if (audioEl.paused) {
          var resume = audioEl.play();
          if (resume && resume.catch) resume.catch(function () {});
        }
      } else {
        startPlayback();
      }
      setStorePlaying(true);
      return;
    }
    lastSongCid = cid;
    try {
      store.dispatch({ type: 'player/selectSong', cid: cid });
    } catch (e) {}
    // Same intent as the album PLAY button: the source effect reads
    // player.isPlaying, then the tick nudges the audio manager until running.
    armAutoplay();
    npPlaylistCurrent = '';
    updateNowPlaying();
  }

  /* Timed LRC rows.  NetEase (and the backend merge) put translations on a
     second row with the same timestamp, so those rows are tagged and shown
     dimmer underneath the line they translate. */
  function parseLyricRows(text) {
    var raw = String(text || '').split(/\r?\n/);
    var rows = [];
    for (var i = 0; i < raw.length; i++) {
      var line = raw[i];
      var m = /^\[(\d+):(\d+(?:\.\d+)?)\](.*)$/.exec(line);
      if (m) {
        var body = tidy(m[3]);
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
      // Metadata such as [ar:...] / [by:...] is not sung.
      if (/^\[[a-zA-Z]+:/.test(line)) continue;
      var plain = tidy(line);
      if (plain) rows.push({ t: -1, text: plain, tr: false });
    }
    return rows;
  }

  function updateLyricHighlight(now) {
    if (!npParts || !npParts.lyrics || !npLyricRows.length) return;
    var activeT = -1;
    for (var i = 0; i < npLyricRows.length; i++) {
      var t = npLyricRows[i].t;
      if (t >= 0 && t <= now + 0.12) activeT = t;
    }
    if (activeT < 0 || activeT === npLyricActive) return;
    npLyricActive = activeT;

    var box = npParts.lyrics;
    var nodes = box.querySelectorAll('.ms-np-lyric');
    var target = null;
    for (var j = 0; j < nodes.length; j++) {
      var idx = parseInt(nodes[j].getAttribute('data-i'), 10);
      var row = npLyricRows[idx];
      if (!row) continue;
      var on = row.t >= 0 && Math.abs(row.t - activeT) < 0.001;
      if (on) {
        nodes[j].classList.add('is-active');
        if (!target) target = nodes[j];
      } else {
        nodes[j].classList.remove('is-active');
      }
    }
    if (target && Date.now() >= npLyricManualUntil) centerActiveLyric();
  }

  function renderLyrics(cid) {
    if (!npParts || !npParts.lyrics) return;
    cid = String(cid || '');
    if (cid === npLyricCid) return;
    npLyricCid = cid;
    npLyricRows = [];
    npLyricActive = null;
    var token = ++npLyricToken;
    var box = npParts.lyrics;
    clear(box);
    if (!cid) {
      box.appendChild(el('div', 'ms-np-lyrics-empty', 'Play a track to see its lyrics.'));
      return;
    }
    box.appendChild(el('div', 'ms-np-lyrics-empty', 'Loading lyrics\u2026'));
    fetch('/api/local/lyric/' + encodeURIComponent(cid) + '.lrc')
      .then(function (r) {
        return r.ok ? r.text() : '';
      })
      .then(function (text) {
        if (token !== npLyricToken) return;
        var rows = parseLyricRows(text);
        npLyricRows = rows;
        clear(box);
        if (!rows.length) {
          box.appendChild(el('div', 'ms-np-lyrics-empty', 'No lyrics for this track.'));
          return;
        }
        for (var i = 0; i < rows.length; i++) {
          var node = el(
            'div',
            'ms-np-lyric' + (rows[i].tr ? ' is-translation' : '') + (rows[i].t < 0 ? ' is-untimed' : ''),
            rows[i].text
          );
          node.setAttribute('data-i', String(i));
          box.appendChild(node);
        }
        npLyricActive = null;
        updateLyricHighlight(npNow);
      })
      .catch(function () {
        if (token !== npLyricToken) return;
        npLyricRows = [];
        clear(box);
        box.appendChild(el('div', 'ms-np-lyrics-empty', 'No lyrics for this track.'));
      });
  }

  function fallbackAlbumSongs(cid) {
    var state = storeState();
    var player = state && state.player;
    var ad = state && state.musicPlay && state.musicPlay.albumDetail;
    if (ad && String(ad.cid) === String(cid) && (ad.songs || []).length) {
      return ad.songs;
    }
    var queue = (player && player.list) || [];
    var out = [];
    for (var i = 0; i < queue.length; i++) {
      if (String(queue[i].albumCid) === String(cid)) out.push(queue[i]);
    }
    return out;
  }

  function syncPlaylist(forceScroll) {
    if (!npParts || !npParts.playlist) return;
    var current = currentCid();
    var changed = current !== npPlaylistCurrent;
    npPlaylistCurrent = current;
    var keys = Object.keys(npPlaylistRows);
    for (var i = 0; i < keys.length; i++) {
      var row = npPlaylistRows[keys[i]];
      if (!row) continue;
      var on = keys[i] === current;
      if (on) {
        row.classList.add('is-current');
        row.setAttribute('aria-current', 'true');
      } else {
        row.classList.remove('is-current');
        row.removeAttribute('aria-current');
      }
    }
    if ((changed || forceScroll) && current) {
      var target = npPlaylistRows[current];
      var list = npParts.playlist;
      // Hidden tab panes measure zero; setNpTab re-centres on activation.
      if (target && list.clientHeight) {
        var top = target.offsetTop - list.clientHeight / 2 + target.offsetHeight / 2;
        list.scrollTop = Math.max(0, top);
      }
    }
  }

  function renderPlaylist(album) {
    if (!npParts || !npParts.playlist) return;
    var cid = album && album.cid ? String(album.cid) : '';
    if (cid && cid === npAlbumCid) {
      syncPlaylist(false);
      return;
    }
    npAlbumCid = cid;
    npPlaylistRows = {};
    npPlaylistCurrent = '';
    var token = ++npAlbumToken;
    var list = npParts.playlist;
    clear(list);
    npParts.albumName.textContent = (album && album.name) || 'Current album';
    npParts.albumCount.textContent = '';

    if (!cid) {
      list.appendChild(el('div', 'ms-np-list-empty', 'No album for this track.'));
      return;
    }
    list.appendChild(el('div', 'ms-np-list-empty', 'Loading tracks\u2026'));

    albumTracks(cid).then(function (data) {
      if (token !== npAlbumToken) return;
      var songs = (data && data.songs) || [];
      if (!songs.length) songs = fallbackAlbumSongs(cid);
      clear(list);
      npPlaylistRows = {};
      if (!songs.length) {
        list.appendChild(el('div', 'ms-np-list-empty', 'No tracks found for this album.'));
        return;
      }
      npParts.albumCount.textContent = songs.length ? String(songs.length) : '';
      for (var i = 0; i < songs.length; i++) {
        var song = songs[i];
        var songCid = String(song.cid);
        var row = document.createElement('button');
        row.type = 'button';
        row.className = 'ms-np-row';
        row.setAttribute('data-cid', songCid);

        var no = song.nea && song.nea.track ? String(song.nea.track) : String(i + 1);
        if (no.length < 2) no = '0' + no;
        row.appendChild(el('span', 'ms-np-row-no', no));
        row.appendChild(el('span', 'ms-np-row-title', tidy(song.name)));
        var duration = song.nea && song.nea.duration ? song.nea.duration : song.duration;
        row.appendChild(
          el('span', 'ms-np-row-dur', duration ? fmtTime(Math.round(duration / 1000)) : '')
        );
        row.title = tidy(song.name);

        (function (rowCid) {
          row.addEventListener('mousedown', function (e) {
            e.stopPropagation();
            e.preventDefault();
          });
          row.addEventListener('click', function (e) {
            e.preventDefault();
            e.stopPropagation();
            selectNpSong(rowCid);
          });
        })(songCid);

        npPlaylistRows[songCid] = row;
        list.appendChild(row);
      }
      syncPlaylist(true);
    });
  }

  function centerActiveLyric() {
    if (!npParts || !npParts.lyrics) return;
    var box = npParts.lyrics;
    // A hidden pane reports zero height; scrolling then would park at the top.
    if (!box.clientHeight) return;
    var target = box.querySelector('.ms-np-lyric.is-active');
    if (!target) return;
    var top = target.offsetTop - box.clientHeight / 2 + target.offsetHeight / 2;
    try {
      box.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
    } catch (e) {
      box.scrollTop = Math.max(0, top);
    }
  }

  function setNpTab(name) {
    if (!npParts || !npParts.lyricsTab) return;
    npTab = name === 'tracks' ? 'tracks' : 'lyrics';
    var onTracks = npTab === 'tracks';
    npParts.lyricsTab.classList.toggle('is-active', !onTracks);
    npParts.listTab.classList.toggle('is-active', onTracks);
    npParts.lyricsTab.setAttribute('aria-selected', String(!onTracks));
    npParts.listTab.setAttribute('aria-selected', String(onTracks));
    npParts.lyricsPane.classList.toggle('is-active', !onTracks);
    npParts.listPane.classList.toggle('is-active', onTracks);
    if (onTracks) syncPlaylist(true);
    else centerActiveLyric();
  }

  function buildNowPlaying() {
    var panel = el('aside', 'ms-nowplaying');
    panel.setAttribute('role', 'region');
    panel.setAttribute('aria-label', 'Now playing');

    var collapse = el('button', 'ms-np-collapse');
    collapse.type = 'button';
    collapse.innerHTML = ICON_NP_COLLAPSE;
    collapse.title = 'Hide main screen';
    collapse.setAttribute('aria-label', 'Hide main screen');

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
    var kicker = el('div', 'ms-np-kicker', 'Now playing');
    var title = el('div', 'ms-np-title');
    var artist = el('div', 'ms-np-artist');
    meta.appendChild(kicker);
    meta.appendChild(title);
    meta.appendChild(artist);
    head.appendChild(cover);
    head.appendChild(meta);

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

    var controls = el('div', 'ms-np-controls');
    var prev = el('button', 'ms-np-btn');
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
    controls.appendChild(prev);
    controls.appendChild(toggle);
    controls.appendChild(next);
    controls.appendChild(download);

    var tabs = el('div', 'ms-np-tabs');
    var tabbar = el('div', 'ms-np-tabbar');
    tabbar.setAttribute('role', 'tablist');
    tabbar.setAttribute('aria-label', 'Now-playing details');
    var startTracks = npTab === 'tracks';

    var lyricsTab = el('button', 'ms-np-tab' + (startTracks ? '' : ' is-active'));
    lyricsTab.type = 'button';
    lyricsTab.setAttribute('role', 'tab');
    lyricsTab.setAttribute('aria-selected', String(!startTracks));
    lyricsTab.appendChild(el('span', '', 'Lyrics'));

    var listTab = el('button', 'ms-np-tab' + (startTracks ? ' is-active' : ''));
    listTab.type = 'button';
    listTab.setAttribute('role', 'tab');
    listTab.setAttribute('aria-selected', String(startTracks));
    listTab.appendChild(el('span', '', 'Tracks'));
    var albumCount = el('span', 'ms-np-tab-count', '');
    listTab.appendChild(albumCount);

    tabbar.appendChild(lyricsTab);
    tabbar.appendChild(listTab);

    var panes = el('div', 'ms-np-panes');

    var lyricsPane = el('div', 'ms-np-pane' + (startTracks ? '' : ' is-active'));
    lyricsPane.setAttribute('role', 'tabpanel');
    lyricsPane.setAttribute('aria-label', 'Lyrics');
    var lyrics = el('div', 'ms-np-lyrics');
    lyrics.setAttribute('role', 'log');
    lyrics.setAttribute('aria-live', 'off');
    lyricsPane.appendChild(lyrics);

    var listPane = el('div', 'ms-np-pane' + (startTracks ? ' is-active' : ''));
    listPane.setAttribute('role', 'tabpanel');
    listPane.setAttribute('aria-label', 'Album tracks');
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
    panel.appendChild(tabs);
    panel.appendChild(collapse);
    document.body.appendChild(panel);

    npReopen = el('button', 'ms-np-reopen');
    npReopen.type = 'button';
    npReopen.innerHTML = ICON_NP_EXPAND;
    npReopen.title = 'Show main screen';
    npReopen.setAttribute('aria-label', 'Show main screen');
    document.body.appendChild(npReopen);

    function stop(e) {
      e.stopPropagation();
      e.preventDefault();
    }
    function openPlayer(e) {
      if (e) {
        e.preventDefault();
        e.stopPropagation();
      }
      var cid = currentCid();
      if (cid) openSongPage(cid);
    }
    function keyOpen(e) {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') openPlayer(e);
    }
    function seek(e) {
      if (!audioEl || !isSongAudio()) return;
      if (!isFinite(audioEl.duration) || audioEl.duration <= 0) return;
      var rect = track.getBoundingClientRect();
      if (!rect.width) return;
      var x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
      try {
        audioEl.currentTime = (x / rect.width) * audioEl.duration;
      } catch (err) {}
    }

    cover.addEventListener('mousedown', stop);
    cover.addEventListener('click', openPlayer);
    cover.addEventListener('keydown', keyOpen);
    meta.addEventListener('mousedown', stop);
    meta.addEventListener('click', openPlayer);
    meta.addEventListener('keydown', keyOpen);

    prev.addEventListener('mousedown', stop);
    toggle.addEventListener('mousedown', stop);
    next.addEventListener('mousedown', stop);
    download.addEventListener('mousedown', stop);
    track.addEventListener('mousedown', stop);
    collapse.addEventListener('mousedown', stop);
    npReopen.addEventListener('mousedown', stop);
    collapse.addEventListener('click', function (e) {
      stop(e);
      setNowPlayingMainHidden(true);
    });
    npReopen.addEventListener('click', function (e) {
      stop(e);
      setNowPlayingMainHidden(false);
    });

    prev.addEventListener('click', function (e) {
      stop(e);
      changeTrack(-1);
    });
    toggle.addEventListener('click', function (e) {
      stop(e);
      togglePlayback();
    });
    next.addEventListener('click', function (e) {
      stop(e);
      changeTrack(1);
    });
    download.addEventListener('click', function (e) {
      stop(e);
      if (!lastSongCid) {
        toast('No active track to download', 'error');
        return;
      }
      downloadSong(lastSongCid, title.textContent || 'Current track');
    });
    track.addEventListener('click', function (e) {
      stop(e);
      seek(e);
    });

    // Reading ahead should stop the auto-scroll briefly instead of fighting it.
    function pauseAutoScroll() {
      npLyricManualUntil = Date.now() + 7000;
    }
    lyrics.addEventListener('wheel', pauseAutoScroll, { passive: true });
    lyrics.addEventListener('touchstart', pauseAutoScroll, { passive: true });
    lyrics.addEventListener('pointerdown', pauseAutoScroll);

    lyricsTab.addEventListener('mousedown', stop);
    listTab.addEventListener('mousedown', stop);
    lyricsTab.addEventListener('click', function (e) {
      stop(e);
      setNpTab('lyrics');
    });
    listTab.addEventListener('click', function (e) {
      stop(e);
      setNpTab('tracks');
    });

    npBar = panel;
    npParts = {
      cover: cover,
      meta: meta,
      title: title,
      artist: artist,
      toggle: toggle,
      now: nowText,
      total: totalText,
      fill: fill,
      track: track,
      download: download,
      lyrics: lyrics,
      playlist: playlist,
      albumName: albumName,
      albumCount: albumCount,
      lyricsTab: lyricsTab,
      listTab: listTab,
      lyricsPane: lyricsPane,
      listPane: listPane
    };
  }

  function applyNowPlaying(info) {
    if (!npParts) return;
    if (!info.title) return;
    if (npParts.cover.dataset.src !== info.cover) {
      npParts.cover.dataset.src = info.cover;
      if (info.cover) {
        npParts.cover.style.backgroundImage = 'url("' + info.cover.replace(/"/g, '\\"') + '")';
        npParts.cover.classList.add('has-cover');
      } else {
        npParts.cover.style.backgroundImage = '';
        npParts.cover.classList.remove('has-cover');
      }
    }
    if (npParts.title.textContent !== info.title) npParts.title.textContent = info.title;
    if (npParts.artist.textContent !== info.artist) npParts.artist.textContent = info.artist;

    var state = storeState();
    var player = state && state.player;
    var cid = currentCid();
    // Streaming-catalogue singles are audio-only and never offer a FLAC.
    if (npParts.download) {
      npParts.download.style.display = cid.indexOf('nea-') === 0 ? 'none' : '';
    }

    var pct = info.max > 0 ? Math.max(0, Math.min(100, (info.now / info.max) * 100)) : 0;
    npParts.fill.style.width = pct + '%';
    npParts.now.textContent = fmtTime(info.now);
    npParts.total.textContent = fmtTime(info.max);
    npParts.track.setAttribute('aria-valuenow', String(Math.round(info.now)));
    npParts.track.setAttribute('aria-valuemax', String(Math.round(info.max)));

    var icon = info.playing ? ICON_PAUSE : ICON_PLAY;
    if (npParts.toggle.dataset.state !== String(info.playing)) {
      npParts.toggle.dataset.state = String(info.playing);
      npParts.toggle.innerHTML = icon;
      npParts.toggle.title = info.playing ? 'Pause' : 'Play';
      npParts.toggle.setAttribute('aria-label', info.playing ? 'Pause' : 'Play');
    }

    npNow = info.now;
    renderLyrics(cid);
    renderPlaylist(currentAlbumInfo(player));
    updateLyricHighlight(npNow);
    syncPlaylist(false);
  }

  function applyNowPlayingLayout(ready) {
    var docked = !!ready && !npMainHidden;
    document.documentElement.classList.toggle('ms-np-focus', npMainHidden);
    document.documentElement.classList.toggle('ms-np-docked', docked);
  }

  // In the native shell now playing is its own window. Any focus/dock state
  // left over from the in-page version must be cleared or #root stays hidden
  // and the main window looks blank.
  function clearInPageNowPlaying() {
    window.__msExternalNowPlaying = true;
    npMainHidden = false;
    try {
      localStorage.setItem('ms-np-main-hidden', '0');
    } catch (e) {}
    document.documentElement.classList.remove('ms-np-focus', 'ms-np-docked');
    if (npBar) npBar.classList.remove('is-show');
    if (npReopen) npReopen.classList.remove('is-show');
  }

  function initNowPlayingCollapse() {
    if (window.pywebview) {
      clearInPageNowPlaying();
      return;
    }
    try {
      npMainHidden = localStorage.getItem('ms-np-main-hidden') === '1';
    } catch (e) {
      npMainHidden = false;
    }
    applyNowPlayingLayout(!!(npBar && npBar.dataset.ready));
  }

  function setNowPlayingMainHidden(hidden) {
    npMainHidden = !!hidden;
    try {
      localStorage.setItem('ms-np-main-hidden', npMainHidden ? '1' : '0');
    } catch (e) {}
    applyNowPlayingLayout(!!(npBar && npBar.dataset.ready));
    if (npReopen) npReopen.classList.toggle('is-show', !!npBar && npMainHidden);
  }

  function updateNowPlaying() {
    var state = storeState();
    var player = state && state.player;
    // Prefer the queue selection; songDetail can lag one track behind.
    if (player && player.current) lastSongCid = String(player.current);
    else if (player && player.songDetail && player.songDetail.cid) {
      lastSongCid = String(player.songDetail.cid);
    }
    // In the native shell the dock is a separate window. Keep this page's
    // in-DOM copy hidden so it cannot overlap the site underneath it.
    if (window.pywebview || window.__msExternalNowPlaying) {
      clearInPageNowPlaying();
      return;
    }
    var info = playerInfo();
    if (!info || !info.title) {
      if (npBar) npBar.classList.remove('is-show');
      if (npReopen) npReopen.classList.remove('is-show');
      applyNowPlayingLayout(false);
      return;
    }
    if (!npBar) buildNowPlaying();
    applyNowPlaying(info);
    npBar.dataset.ready = '1';
    npBar.classList.add('is-show');
    if (npReopen) npReopen.classList.toggle('is-show', npMainHidden);
    applyNowPlayingLayout(true);
  }

  /* ------------------------------------------------------------------ */
  /* Docked now-playing window bridge                                   */
  /* ------------------------------------------------------------------ */

  function remotePlayerState() {
    var state = storeState();
    var player = state && state.player;
    var info = playerInfo() || {};
    var album = currentAlbumInfo(player);
    return {
      cid: currentCid(),
      albumCid: (album && album.cid) ? String(album.cid) : '',
      title: info.title || '',
      artist: info.artist || '',
      cover: info.cover || '',
      now: info.now || 0,
      max: info.max || 0,
      playing: !!info.playing,
      volume: npVolume,
      muted: npMuted
    };
  }

  function npPost(message) {
    var msg = Object.assign({ source: 'main' }, message);
    try {
      if (npRemoteChannel) npRemoteChannel.postMessage(msg);
    } catch (e) {}
    try {
      localStorage.setItem(NP_STATE_KEY, JSON.stringify({ t: Date.now(), msg: msg }));
    } catch (e) {}
  }

  function broadcastNowPlaying(force) {
    var now = Date.now();
    if (!force && now - npLastBroadcast < 300) return;
    npLastBroadcast = now;
    npPost({ type: 'state', state: remotePlayerState() });
  }

  function runNowPlayingCommand(action, value) {
    switch (action) {
      case 'toggle':
        // An explicit panel command must not be undone by the album PLAY nudge.
        autoplayUntil = 0;
        togglePlayback();
        break;
      case 'volume':
        setNowPlayingVolume(value);
        return;
      case 'mute':
        setNowPlayingMuted(!npMuted);
        return;
      case 'next':
        changeTrack(1);
        break;
      case 'prev':
        changeTrack(-1);
        break;
      case 'select':
        selectNpSong(String(value || ''));
        break;
      case 'seek':
        if (audioEl && isSongAudio() && isFinite(audioEl.duration) && audioEl.duration > 0) {
          var at = Number(value) || 0;
          try {
            audioEl.currentTime = Math.max(0, Math.min(audioEl.duration, at));
          } catch (e) {}
        }
        break;
      case 'open': {
        var api = nativeApi();
        if (api && typeof api.restore_main === 'function') api.restore_main();
        openSongPage(String(value || '') || currentCid());
        break;
      }
      case 'download':
        downloadSong(String(value || '') || currentCid(), remotePlayerState().title);
        break;
      default:
        return;
    }
    setTimeout(function () { broadcastNowPlaying(true); }, 250);
  }

  function handleNowPlayingMessage(message) {
    if (!message || message.source !== 'nowplaying') return;
    if (message.type === 'hello') {
      broadcastNowPlaying(true);
    } else if (message.type === 'title') {
      npTitleOverride = {
        cid: String(message.cid || ''),
        title: String(message.title || '')
      };
      broadcastNowPlaying(true);
    } else if (message.type === 'command') {
      // The panel sends each command over both BroadcastChannel and
      // localStorage. Treat the id as authoritative so a toggle is not
      // applied twice (which used to leave playback unchanged).
      var id = String(message.id || '');
      if (id) {
        if (npSeenCommands[id]) return;
        npSeenCommands[id] = Date.now();
        var keys = Object.keys(npSeenCommands);
        if (keys.length > 80) {
          for (var i = 0; i < keys.length - 40; i++) delete npSeenCommands[keys[i]];
        }
      }
      runNowPlayingCommand(message.action, message.value);
    }
  }

  function initNowPlayingBridge() {
    window.__msExternalNowPlaying = !!(
      window.pywebview ||
      window.__msExternalNowPlaying ||
      /[?&]embedded=1/.test(location.search)
    );
    if (typeof BroadcastChannel === 'function') {
      try {
        npRemoteChannel = new BroadcastChannel(NP_CHANNEL);
        npRemoteChannel.onmessage = function (e) {
          handleNowPlayingMessage(e.data);
        };
      } catch (e) {
        npRemoteChannel = null;
      }
    }
    window.addEventListener('storage', function (e) {
      if (e.key !== NP_COMMAND_KEY || !e.newValue) return;
      try {
        handleNowPlayingMessage(JSON.parse(e.newValue).msg);
      } catch (err) {}
    });
    // Background WebViews throttle their timers.  Republish immediately when
    // this window becomes active again so the other panel starts from fresh
    // state instead of the last value it saw before the focus switch.
    window.addEventListener('focus', function () {
      broadcastNowPlaying(true);
    });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) broadcastNowPlaying(true);
    });
    broadcastNowPlaying(true);
  }

  /* ------------------------------------------------------------------ */
  /* Boot                                                               */
  /* ------------------------------------------------------------------ */

  function tick() {
    // pywebview is injected after DOMContentLoaded, so refresh the flag on
    // every tick until it is definitely available.
    if (window.pywebview || window.__msExternalNowPlaying) clearInPageNowPlaying();
    if (location.href !== lastHref) {
      lastHref = location.href;
      // Browser Back/Forward and SPA route changes must not leave the modal
      // panel covering the page.
      if (panel && panel.overlay.classList.contains('is-open')) closePanel();
      if (dzPanel && dzPanel.overlay.classList.contains('is-open')) closeDeezer();
      var route = (location.pathname || '').match(/\/music\/(\d+)/);
      if (route) lastSongCid = route[1];
    }
    injectNav();
    injectAlbumButton();
    injectPlayer();
    updateNowPlaying();
    applyStoreVolume();
    broadcastNowPlaying();
    driveAutoplay();
    translateTitle();
  }

  document.addEventListener(
    'click',
    function (e) {
      if (!albumPlayButton(e.target)) return;
      armAutoplay();
    },
    true
  );

  document.addEventListener(
    'click',
    function (e) {
      var card = e.target.closest && e.target.closest('[data-album-slider-id]');
      if (!card) return;
      var cid = card.getAttribute('data-album-slider-id') || '';
      lastAlbumCid = cid;
    },
    true
  );

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (dzPanel && dzPanel.overlay.classList.contains('is-open')) {
      closeDeezer();
      return;
    }
    if (panel && panel.overlay.classList.contains('is-open')) closePanel();
  });

  function closePanelOnNavigate() {
    if (panel && panel.overlay.classList.contains('is-open')) closePanel();
    if (dzPanel && dzPanel.overlay.classList.contains('is-open')) closeDeezer();
  }

  window.addEventListener('popstate', closePanelOnNavigate);
  window.addEventListener('hashchange', closePanelOnNavigate);

  function boot() {
    hookNetwork();
    loadVolumeState();
    hookAudio();
    initNowPlayingCollapse();
    initNowPlayingBridge();
    installI18n();
    tick();
    setInterval(tick, 500);
    if (window.location.hash === '#download') openPanel();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
