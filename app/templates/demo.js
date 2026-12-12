(function () {
  var STORE = {
    access: 'gtm_demo_key',
    anthropic: 'gtm_byok_anthropic',
    aiark: 'gtm_byok_aiark',
    remember: 'gtm_demo_remember',
    mode: 'gtm_demo_key_mode'
  };

  function readStore(key) {
    try { return localStorage.getItem(key) || ''; } catch (err) { return ''; }
  }
  function writeStore(key, value) {
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
    } catch (err) { /* private mode */ }
  }

  var params = new URLSearchParams(location.search).get('key');
  if (params) {
    writeStore(STORE.access, params);
    writeStore(STORE.remember, '1');
    writeStore(STORE.mode, 'demo');
    history.replaceState({}, '', location.pathname);
  }

  var rememberBox = document.getElementById('remember');
  var accessInput = document.getElementById('access-key');
  var anthropicInput = document.getElementById('anthropic-key');
  var aiarkInput = document.getElementById('aiark-key');
  var ownFields = document.getElementById('own-fields');
  var demoFields = document.getElementById('demo-fields');
  var modeOwn = document.getElementById('mode-own');
  var modeDemo = document.getElementById('mode-demo');

  if (readStore(STORE.remember) === '1' && rememberBox) {
    rememberBox.checked = true;
    if (accessInput) accessInput.value = readStore(STORE.access);
    if (anthropicInput) anthropicInput.value = readStore(STORE.anthropic);
    if (aiarkInput) aiarkInput.value = readStore(STORE.aiark);
  }

  function renderKeyState() {
    var el = document.getElementById('key-state');
    if (!el || !accessInput) return;
    var saved = accessInput.value.trim() || (rememberBox && rememberBox.checked ? readStore(STORE.access) : '');
    if (saved) {
      el.textContent = 'Unlocked';
      el.className = 'pill accent';
    } else {
      el.textContent = 'Locked';
      el.className = 'pill';
    }
  }

  function setMode(own) {
    if (modeOwn) modeOwn.setAttribute('aria-checked', own ? 'true' : 'false');
    if (modeDemo) modeDemo.setAttribute('aria-checked', own ? 'false' : 'true');
    if (ownFields) ownFields.hidden = !own;
    if (demoFields) demoFields.hidden = own;
    renderKeyState();
  }
  if (readStore(STORE.remember) === '1' && readStore(STORE.mode) === 'demo') setMode(false);
  else setMode(true);
  if (modeOwn) modeOwn.addEventListener('click', function () { setMode(true); });
  if (modeDemo) modeDemo.addEventListener('click', function () { setMode(false); });
  if (accessInput) accessInput.addEventListener('input', renderKeyState);

  function persistKeys() {
    var remember = rememberBox && rememberBox.checked;
    if (!remember) {
      writeStore(STORE.access, '');
      writeStore(STORE.anthropic, '');
      writeStore(STORE.aiark, '');
      writeStore(STORE.remember, '');
      writeStore(STORE.mode, '');
      return;
    }
    writeStore(STORE.remember, '1');
    writeStore(STORE.access, accessInput ? accessInput.value.trim() : '');
    writeStore(STORE.anthropic, anthropicInput ? anthropicInput.value.trim() : '');
    writeStore(STORE.aiark, aiarkInput ? aiarkInput.value.trim() : '');
    writeStore(STORE.mode, modeOwn && modeOwn.getAttribute('aria-checked') === 'true' ? 'own' : 'demo');
  }
  if (rememberBox) rememberBox.addEventListener('change', persistKeys);

  function closeTips(except) {
    document.querySelectorAll('.popover').forEach(function (tip) {
      if (tip === except) return;
      tip.hidden = true;
      var btn = document.querySelector('[aria-controls="' + tip.id + '"]');
      if (btn) btn.setAttribute('aria-expanded', 'false');
    });
  }
  document.querySelectorAll('.info').forEach(function (btn) {
    btn.addEventListener('click', function (event) {
      event.preventDefault();
      event.stopPropagation();
      var tip = document.getElementById(btn.getAttribute('aria-controls'));
      if (!tip) return;
      var willOpen = tip.hidden;
      closeTips(willOpen ? tip : null);
      tip.hidden = !willOpen;
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
      if (willOpen) tip.focus();
    });
  });
  document.querySelectorAll('.popover').forEach(function (tip) {
    tip.addEventListener('click', function (event) { event.stopPropagation(); });
  });
  document.addEventListener('click', function () { closeTips(null); });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') closeTips(null);
  });

  var tabs = [
    { btn: document.getElementById('tab-live'), panel: document.getElementById('panel-live') },
    { btn: document.getElementById('tab-sample'), panel: document.getElementById('panel-sample') }
  ];
  function selectTab(index, focus) {
    tabs.forEach(function (tab, i) {
      if (!tab.btn || !tab.panel) return;
      var on = i === index;
      tab.btn.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.btn.tabIndex = on ? 0 : -1;
      tab.panel.hidden = !on;
    });
    if (focus && tabs[index].btn) tabs[index].btn.focus();
  }
  tabs.forEach(function (tab, i) {
    if (!tab.btn) return;
    tab.btn.addEventListener('click', function () { selectTab(i, false); });
    tab.btn.addEventListener('keydown', function (event) {
      if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
      event.preventDefault();
      var dest = event.key === 'ArrowRight' ? (i + 1) % tabs.length : (i - 1 + tabs.length) % tabs.length;
      selectTab(dest, true);
    });
  });
  document.querySelectorAll('[data-scroll-live]').forEach(function (link) {
    link.addEventListener('click', function () { selectTab(0, false); });
  });

  function normalizeDomain(raw) {
    var domain = String(raw || '').trim().toLowerCase();
    if (!domain) return { error: 'Enter a company domain to research.' };
    if (domain.length > 2000) return { error: 'That domain is too long.' };
    domain = domain.replace(/^https?:\/\//, '');
    domain = domain.split('/')[0].split('?')[0].split('#')[0];
    if (domain.charAt(domain.length - 1) === '.') domain = domain.slice(0, -1);
    if (domain.indexOf('www.') === 0 && domain.split('.').length >= 3) domain = domain.slice(4);
    if (!domain || domain.indexOf('@') !== -1 || domain.indexOf(':') !== -1 || domain.indexOf('\\') !== -1) {
      return { error: 'Enter a public company domain, like linear.app. A bare domain, www host, or full URL is fine.' };
    }
    var blocked = domain === 'localhost' || domain === 'localhost.localdomain' || domain === 'metadata.google.internal' ||
      domain.slice(-6) === '.local' || domain.slice(-9) === '.internal' || domain.slice(-10) === '.localhost';
    var host = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
    if (blocked || !host.test(domain)) {
      return { error: 'Enter a public company domain, like linear.app. A bare domain, www host, or full URL is fine.' };
    }
    return { domain: domain };
  }
  function validKey(value) {
    if (!value || value.length < 8 || value.length > 200) return false;
    for (var i = 0; i < value.length; i++) {
      var code = value.charCodeAt(i);
      if (code < 33 || code > 126) return false;
    }
    return true;
  }

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }
  function inline(value) {
    return esc(value)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[^*])\*(.+?)\*/g, '$1<em>$2</em>')
      .replace(/`(.+?)`/g, '<code>$1</code>');
  }
  function md(src) {
    var text = String(src || '')
      .replace(/\s+((?:[1-9]|1\d|20)\.\s)/g, '\n$1')
      .replace(/\u2014/g, ' - ')
      .replace(/[\u2013\u2212]/g, '-');
    var out = [];
    var list = null;
    function close() {
      if (list) { out.push('</' + list + '>'); list = null; }
    }
    text.split('\n').forEach(function (raw) {
      var line = raw.trim();
      var match;
      if (!line) { close(); return; }
      if ((match = line.match(/^##+\s*(.*)$/))) {
        close();
        out.push('<h3>' + inline(match[1]) + '</h3>');
      } else if ((match = line.match(/^[-*]\s+(.*)$/))) {
        if (list !== 'ul') { close(); out.push('<ul>'); list = 'ul'; }
        out.push('<li>' + inline(match[1]) + '</li>');
      } else if ((match = line.match(/^\d+[.)]\s+(.*)$/))) {
        if (list !== 'ol') { close(); out.push('<ol>'); list = 'ol'; }
        out.push('<li>' + inline(match[1]) + '</li>');
      } else {
        close();
        out.push('<p>' + inline(line) + '</p>');
      }
    });
    close();
    return out.join('');
  }
  function formatInput(input) {
    if (!input || typeof input !== 'object') return '';
    return Object.keys(input).map(function (key) {
      return key + '=' + String(input[key]);
    }).join(', ');
  }
  function friendlyError(res, data) {
    var detail = data && typeof data.detail === 'string' ? data.detail : '';
    if (res.status === 401) return 'That demo access key was rejected. Check the key, or switch to Use your own keys.';
    if (res.status === 422) return detail || 'Enter a company domain to research.';
    if (res.status === 429) return detail || 'This demo is rate limited right now. Sample results stay available.';
    if (detail && detail.length < 300 && detail.indexOf('{') === -1 && detail.indexOf('Traceback') === -1) return detail;
    return 'The research run did not finish. Nothing was written. Try again in a minute.';
  }
  function writesHtml(writes) {
    var actions = writes && Array.isArray(writes.actions) ? writes.actions : [];
    if (!actions.length) actions = ['would write: nothing was sent. External writes are off.'];
    return '<h3>External writes</h3><ul>' + actions.map(function (item) {
      return '<li>' + esc(item) + '</li>';
    }).join('') + '</ul>';
  }
  function renderResult(data) {
    var rows = (Array.isArray(data.trace) ? data.trace : []).map(function (step) {
      var summary = String(step.summary || '');
      if (summary.indexOf('Traceback') !== -1) summary = 'Tool returned an error.';
      return '<tr><td class="num">' + esc(step.n) + '</td><td class="mono">' + esc(step.tool) +
        '</td><td class="mono">' + esc(formatInput(step.input)) + '</td><td>' + esc(summary) + '</td></tr>';
    }).join('');
    var calls = typeof data.tool_calls === 'number' ? String(data.tool_calls) : String((data.trace || []).length);
    return '<div class="result-head"><h3 class="mono">' + esc(data.domain) + '</h3>' +
      '<span class="pill accent">' + esc(calls) + ' tool calls</span></div>' +
      '<div class="table-card"><div class="table-wrap"><table><caption>Tool trace</caption><thead><tr>' +
      '<th class="num" scope="col">#</th><th scope="col">Tool</th><th scope="col">Input</th><th scope="col">Result</th>' +
      '</tr></thead><tbody>' + (rows || '<tr><td colspan="4">No tools were called.</td></tr>') +
      '</tbody></table></div></div><div class="brief">' + md(data.brief || '') + '</div>' + writesHtml(data.writes);
  }

  var out = document.getElementById('result');
  var button = document.getElementById('go');
  var researchForm = document.getElementById('research-form');
  var errorEl = document.getElementById('form-error');
  if (researchForm) {
    researchForm.addEventListener('submit', async function (event) {
      event.preventDefault();
      var input = document.getElementById('d');
      if (errorEl) errorEl.textContent = '';
      input.removeAttribute('aria-invalid');
      var parsed = normalizeDomain(input.value);
      if (parsed.error) {
        if (errorEl) errorEl.textContent = parsed.error;
        input.setAttribute('aria-invalid', 'true');
        input.focus();
        return;
      }
      input.value = parsed.domain;
      var own = modeOwn && modeOwn.getAttribute('aria-checked') === 'true';
      var headers = { 'Content-Type': 'application/json' };
      var body = { domain: parsed.domain };
      if (own) {
        var anthropic = anthropicInput ? anthropicInput.value.trim() : '';
        var aiark = aiarkInput ? aiarkInput.value.trim() : '';
        if (!anthropic) {
          if (errorEl) errorEl.textContent = 'Add an Anthropic API key, or switch to the demo access key.';
          if (anthropicInput) anthropicInput.focus();
          return;
        }
        if (!validKey(anthropic) || (aiark && !validKey(aiark))) {
          if (errorEl) errorEl.textContent = 'That API key does not look valid. Paste the key from the provider console, with no spaces.';
          return;
        }
        body.keys = { anthropic: anthropic };
        if (aiark) body.keys.aiark = aiark;
      } else {
        var access = accessInput ? accessInput.value.trim() : '';
        if (!access) {
          if (errorEl) errorEl.textContent = 'Enter the demo access key, or switch to Use your own keys.';
          if (accessInput) accessInput.focus();
          return;
        }
        headers['X-Webhook-Secret'] = access;
      }
      persistKeys();
      button.disabled = true;
      button.textContent = 'Researching';
      out.innerHTML = '<div class="loading" role="status"><span class="spinner" aria-hidden="true"></span>' +
        '<p>Researching. A live run usually takes under a minute.</p></div>' +
        '<div class="sk"></div><div class="sk short"></div><div class="sk"></div>';
      try {
        var res = await fetch('/research', {
          method: 'POST',
          headers: headers,
          body: JSON.stringify(body)
        });
        var data = {};
        try { data = await res.json(); } catch (parseError) { data = {}; }
        if (!res.ok) {
          out.innerHTML = '<p class="err" role="alert">' + esc(friendlyError(res, data)) + '</p>';
          if (res.status === 401 && accessInput) accessInput.focus();
        } else {
          out.innerHTML = renderResult(data);
        }
      } catch (networkError) {
        out.innerHTML = '<p class="err" role="alert">The browser could not reach the research endpoint. Nothing was written. Try again in a minute.</p>';
      }
      button.disabled = false;
      button.textContent = 'Run live';
    });
  }

  var section = document.getElementById('walkthrough');
  var video = document.getElementById('walkthrough-video');
  if (section && video) {
    fetch('/walkthrough.mp4', { method: 'HEAD' }).then(function (res) {
      if (!res.ok) return;
      var poster = new Image();
      poster.onload = function () { video.setAttribute('poster', '/walkthrough-poster.jpg'); };
      poster.src = '/walkthrough-poster.jpg';
      video.src = '/walkthrough.mp4';
      video.addEventListener('error', function () { section.hidden = true; });
      section.hidden = false;
    }).catch(function () { section.hidden = true; });
  }
})();
