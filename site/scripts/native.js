/* Native desktop chrome for the pywebview shell. No-op in a web browser. */
(function () {
  'use strict';

  if (window.__msNativeChrome) return;

  var ICON_MIN =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.75 6.5h6.5"/></svg>';
  var ICON_MAX =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2.6" y="2.6" width="6.8" height="6.8" rx="0.6"/></svg>';
  var ICON_RESTORE =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2.1" y="3.7" width="6.2" height="6.2" rx="0.6"/><path d="M4.3 3.2V2.1h5.6v5.6H8.8"/></svg>';
  var ICON_CLOSE =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.7 2.7l6.6 6.6M9.3 2.7l-6.6 6.6"/></svg>';
  var ICON_PIN =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4v2.3M3 4h6l-1 2 1.4 1.5H2.6L4 6 3 4zM6 7.5V11"/></svg>';
  var ICON_PINNED =
    '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4v2.3M3 4h6l-1 2 1.4 1.5H2.6L4 6 3 4zM6 7.5V11"/><circle cx="6" cy="6" r="5.2"/></svg>';

  var bar = null;
  var maxButton = null;
  var pinButton = null;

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

  function updateMaxButton(maximized) {
    if (!maxButton) return;
    maxButton.innerHTML = maximized ? ICON_RESTORE : ICON_MAX;
    maxButton.title = maximized ? 'Restore' : 'Maximize';
    maxButton.setAttribute('aria-label', maxButton.title);
  }

  function updatePinButton(pinned) {
    if (!pinButton) return;
    pinButton.innerHTML = pinned ? ICON_PINNED : ICON_PIN;
    pinButton.title = pinned ? 'Unpin now playing' : 'Pin now playing';
    pinButton.setAttribute('aria-label', pinButton.title);
    pinButton.classList.toggle('is-active', !!pinned);
  }

  function togglePin() {
    var result = call('toggle_pin');
    if (result && typeof result.then === 'function') {
      result.then(updatePinButton).catch(function () {});
    } else if (typeof result === 'boolean') {
      updatePinButton(result);
    }
  }

  function toggleMaximize() {
    var result = call('toggle_maximize');
    if (result && typeof result.then === 'function') {
      result.then(updateMaxButton).catch(function () {});
    } else if (typeof result === 'boolean') {
      updateMaxButton(result);
    }
  }

  function button(label, icon, extraClass, handler) {
    var node = document.createElement('button');
    node.type = 'button';
    node.className = 'ms-native-btn' + (extraClass ? ' ' + extraClass : '');
    node.title = label;
    node.setAttribute('aria-label', label);
    node.innerHTML = icon;
    // pywebview's drag-region listener runs on body.mousedown; keep the
    // window controls from turning into a drag handle.
    node.addEventListener('mousedown', function (e) {
      e.stopPropagation();
    });
    node.addEventListener('dblclick', function (e) {
      e.stopPropagation();
    });
    node.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      handler();
    });
    return node;
  }

  function build() {
    bar = document.createElement('div');
    bar.className = 'ms-native-bar pywebview-drag-region';
    bar.setAttribute('role', 'toolbar');
    bar.setAttribute('aria-label', 'Window controls');

    var brand = document.createElement('div');
    brand.className = 'ms-native-brand';
    brand.innerHTML =
      '<span class="ms-native-title">MONSTER SIREN</span>' +
      '<span class="ms-native-badge">LOCAL</span>';
    bar.appendChild(brand);

    var controls = document.createElement('div');
    controls.className = 'ms-native-controls';

    pinButton = button('Pin now playing', ICON_PIN, 'ms-native-pin', togglePin);
    controls.appendChild(pinButton);
    var state = call('pin_state');
    if (state && typeof state.then === 'function') {
      state.then(updatePinButton).catch(function () {});
    } else if (typeof state === 'boolean') {
      updatePinButton(state);
    }

    controls.appendChild(
      button('Collapse into now playing', ICON_MIN, '', function () {
        call('collapse_site');
      })
    );
    maxButton = button('Maximize', ICON_MAX, '', toggleMaximize);
    controls.appendChild(maxButton);
    controls.appendChild(
      button('Close', ICON_CLOSE, 'ms-native-close', function () {
        if (call('close') === null) window.close();
      })
    );

    bar.appendChild(controls);
    bar.addEventListener('dblclick', function (e) {
      if (e.target.closest('.ms-native-controls')) return;
      toggleMaximize();
    });

    document.body.appendChild(bar);
    document.documentElement.classList.add('ms-native');
  }

  function init() {
    if (window.__msNativeChrome) return;
    // Inside the unified shell the top bar belongs to shell.js, so the site
    // iframe must not inject a second title bar or reserve space for one.
    if (/[?&]embedded=1/.test(location.search) || window.__msEmbeddedPanel) return;
    if (!window.pywebview || !document.body) return;
    if (document.querySelector('.ms-native-bar')) {
      window.__msNativeChrome = true;
      return;
    }
    window.__msNativeChrome = true;
    build();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
  window.addEventListener('pywebviewready', init, { once: true });
})();
