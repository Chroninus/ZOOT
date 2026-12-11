/* Unified Monster Siren desktop shell.
 *
 * Both original views keep running in their own same-origin iframe, so their
 * markup, styling and BroadcastChannel state sharing are unchanged.  This file
 * only owns the single title bar and the right-panel collapse animation.
 */
(function () {
  'use strict';

  if (window.__msShell) return;
  window.__msShell = true;

  var ICON_PIN =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4v2.3M3 4h6l-1 2 1.4 1.5H2.6L4 6 3 4zM6 7.5V11"/></svg>';
  var ICON_PINNED =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4v2.3M3 4h6l-1 2 1.4 1.5H2.6L4 6 3 4zM6 7.5V11"/><circle cx="6" cy="6" r="5.2"/></svg>';
  var ICON_COLLAPSE =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M8.2 2.8L4.9 6l3.3 3.2M5.6 2.8L2.3 6l3.3 3.2"/></svg>';
  var ICON_EXPAND =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.8 2.8L7.1 6l-3.3 3.2M6.4 2.8L9.7 6l-3.3 3.2"/></svg>';
  var ICON_MINI =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2.2" y="2.4" width="7.6" height="7.2" rx="0.7"/><path d="M2.2 7.4h7.6"/></svg>';
  var ICON_MAX =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2.6" y="2.6" width="6.8" height="6.8" rx="0.6"/></svg>';
  var ICON_RESTORE =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2.1" y="3.7" width="6.2" height="6.2" rx="0.6"/><path d="M4.3 3.2V2.1h5.6v5.6H8.8"/></svg>';

  var CHANNEL = 'monster-siren-nowplaying';
  var collapsed = false;
  var mini = false;
  var pinned = false;
  var maximized = false;
  var toggleButton = null;
  var pinButton = null;
  var miniButton = null;
  var maxButton = null;
  var npFrame = null;
  var channel = null;

  function byId(id) {
    return document.getElementById(id);
  }

  function bridge() {
    return (window.pywebview && window.pywebview.api) || null;
  }

  function call(name, args) {
    var api = bridge();
    if (!api || typeof api[name] !== 'function') return null;
    try {
      return api[name].apply(api, args || []);
    } catch (e) {
      return null;
    }
  }

  function settle(value, handler) {
    if (value && typeof value.then === 'function') {
      value.then(handler).catch(function () {});
    } else {
      handler(value);
    }
  }

  function updateToggle() {
    if (!toggleButton) return;
    toggleButton.innerHTML = collapsed ? ICON_EXPAND : ICON_COLLAPSE;
    toggleButton.title = collapsed
      ? 'Expand Monster Siren'
      : 'Collapse Monster Siren';
    toggleButton.setAttribute('aria-label', toggleButton.title);
    toggleButton.classList.toggle('is-collapsed', collapsed);
  }

  function updatePin(value) {
    pinned = !!value;
    if (!pinButton) return;
    pinButton.innerHTML = pinned ? ICON_PINNED : ICON_PIN;
    pinButton.title = pinned ? 'Unpin Monster Siren' : 'Pin Monster Siren';
    pinButton.setAttribute('aria-label', pinButton.title);
    pinButton.classList.toggle('is-active', pinned);
  }

  function updateMini() {
    if (!miniButton) return;
    miniButton.innerHTML = mini ? ICON_RESTORE : ICON_MINI;
    miniButton.title = mini ? 'Restore Now Playing' : 'Minimize Now Playing';
    miniButton.setAttribute('aria-label', miniButton.title);
    miniButton.classList.toggle('is-active', mini);
  }

  function setNpMini(on) {
    if (!npFrame) return;
    try {
      var doc = npFrame.contentDocument;
      if (doc && doc.documentElement) {
        doc.documentElement.classList.toggle('ms-np-mini', !!on);
      }
    } catch (e) {}
  }

  function updateMax(value) {
    maximized = !!value;
    if (!maxButton) return;
    maxButton.innerHTML = maximized ? ICON_RESTORE : ICON_MAX;
    maxButton.title = maximized ? 'Restore' : 'Maximize';
    maxButton.setAttribute('aria-label', maxButton.title);
  }

  function applyCollapsed(next, persist, resize) {
    var value = !!next;
    if (value === collapsed && !persist && !resize) return;
    collapsed = value;
    document.documentElement.classList.toggle('is-collapsed', collapsed);
    updateToggle();
    if (persist) call('set_site_collapsed', [collapsed]);
    if (resize) call('set_compact', [collapsed]);
  }

  function applyMini(next) {
    var value = !!next;
    if (value === mini) return;
    mini = value;
    document.documentElement.classList.toggle('is-mini', mini);
    updateMini();
    setNpMini(mini);
    if (mini) {
      // Hiding the MSR panel is part of mini mode, but native geometry is
      // handled by set_mini so the window shrinks in both directions at once.
      applyCollapsed(true, true, false);
      call('set_mini', [true]);
    } else {
      call('set_mini', [false]);
      applyCollapsed(false, true, false);
    }
  }

  function toggleMini() {
    applyMini(!mini);
  }

  function togglePanel() {
    if (mini) {
      applyMini(false);
      return;
    }
    applyCollapsed(!collapsed, true, true);
  }

  function syncFromNative() {
    settle(call('site_state'), function (state) {
      if (typeof state === 'boolean') applyCollapsed(!state, false, true);
    });
    settle(call('pin_state'), function (state) {
      if (typeof state === 'boolean') updatePin(state);
    });
    settle(call('maximize_state'), function (state) {
      if (typeof state === 'boolean') updateMax(state);
    });
    settle(call('mini_state'), function (state) {
      if (typeof state === 'boolean') applyMini(state);
    });
  }

  function setupChannel() {
    if (typeof BroadcastChannel !== 'function') return;
    try {
      channel = new BroadcastChannel(CHANNEL);
      channel.onmessage = function (event) {
        var message = event.data;
        if (!message || message.source !== 'nowplaying') return;
        // Opening the full player from the sidebar must reveal the right panel
        // even if pywebview's bridge is unavailable inside the iframe.
        if (
          message.type === 'command' &&
          (message.action === 'open' || message.action === 'restore_main')
        ) {
          if (mini) applyMini(false);
          applyCollapsed(false, true, true);
        }
      };
    } catch (e) {
      channel = null;
    }
  }

  function stop(e) {
    e.preventDefault();
    e.stopPropagation();
  }

  function closeApp() {
    if (call('close_app') === null) window.close();
  }

  function bind(button, handler) {
    if (!button) return;
    button.addEventListener('mousedown', stop);
    button.addEventListener('dblclick', stop);
    button.addEventListener('click', function (e) {
      stop(e);
      handler();
    });
  }

  function init() {
    toggleButton = byId('ms-shell-toggle');
    pinButton = byId('ms-shell-pin');
    miniButton = byId('ms-shell-mini');
    maxButton = byId('ms-shell-max');
    npFrame = byId('ms-np-frame');

    bind(toggleButton, togglePanel);
    bind(miniButton, toggleMini);
    if (npFrame) {
      npFrame.addEventListener('load', function () {
        if (mini) setNpMini(true);
      });
    }
    bind(pinButton, function () {
      call('toggle_pin');
      updatePin(!pinned);
    });
    bind(byId('ms-shell-min'), function () {
      call('minimize_window');
    });
    bind(maxButton, function () {
      call('toggle_maximize');
      updateMax(!maximized);
    });
    bind(byId('ms-shell-close'), closeApp);
    bind(byId('ms-shell-mini-close'), closeApp);

    setupChannel();
    applyCollapsed(false, true, false);
    updatePin(pinned);
    updateMini();
    updateMax(maximized);
    syncFromNative();
    setInterval(syncFromNative, 250);
    window.addEventListener('pywebviewready', syncFromNative, { once: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
