(function () {
  var KEY_STORE = 'gtm_demo_key';
  var params = new URLSearchParams(location.search).get('key');
  if (params) {
    localStorage.setItem(KEY_STORE, params);
    history.replaceState({}, '', location.pathname);
  }
  function demoKey() { return localStorage.getItem(KEY_STORE) || ''; }
  function renderKeyState() {
    var saved = demoKey();
    var el = document.getElementById('key-state');
    var input = document.getElementById('access-key');
    if (!el || !input) return;
    if (saved) {
      el.textContent = 'Unlocked';
      el.className = 'pill accent';
      if (document.activeElement !== input) input.value = saved;
    } else {
      el.textContent = 'Locked';
      el.className = 'pill';
    }
  }
  var keyForm = document.getElementById('key-form');
  if (keyForm) {
    keyForm.addEventListener('submit', function (event) {
      event.preventDefault();
      var value = document.getElementById('access-key').value.trim();
      if (value) localStorage.setItem(KEY_STORE, value);
      else localStorage.removeItem(KEY_STORE);
      renderKeyState();
    });
  }
  renderKeyState();

  var tabs = [
    { btn: document.getElementById('tab-sample'), panel: document.getElementById('panel-sample') },
    { btn: document.getElementById('tab-live'), panel: document.getElementById('panel-live') }
  ];
  function selectTab(index, focus) {
    tabs.forEach(function (tab, i) {
      var on = i === index;
      tab.btn.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.btn.tabIndex = on ? 0 : -1;
      tab.panel.hidden = !on;
    });
    if (focus) tabs[index].btn.focus();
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
    if (res.status === 401) {
      return 'That access key was rejected. Enter a valid key in the access key field above and press Save key.';
    }
    if (res.status === 422) return detail || 'Enter a company domain to research.';
    if (res.status === 429) {
      return detail || 'This demo is rate limited right now. Sample results stay available.';
    }
    if (detail && detail.length < 300 && detail.indexOf('{') === -1 && detail.indexOf('Traceback') === -1) {
      return detail;
    }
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
      '<div class="table-wrap"><table><caption>Tool trace</caption><thead><tr>' +
      '<th class="num" scope="col">#</th><th scope="col">Tool</th><th scope="col">Input</th><th scope="col">Result</th>' +
      '</tr></thead><tbody>' + (rows || '<tr><td colspan="4">No tools were called.</td></tr>') +
      '</tbody></table></div><div class="brief">' + md(data.brief || '') + '</div>' + writesHtml(data.writes);
  }

  var out = document.getElementById('result');
  var button = document.getElementById('go');
  var researchForm = document.getElementById('research-form');
  if (researchForm) {
    researchForm.addEventListener('submit', async function (event) {
      event.preventDefault();
      var domain = document.getElementById('d').value.trim();
      if (!domain) {
        out.innerHTML = '<p class="err" role="alert">Enter a company domain to research.</p>';
        document.getElementById('d').focus();
        return;
      }
      button.disabled = true;
      button.textContent = 'Researching';
      out.innerHTML = '<div class="loading" role="status"><span class="spinner" aria-hidden="true"></span>' +
        '<p>Researching. CRM, then enrichment, then public pages. A live run is documented at 30-60 seconds.</p></div>' +
        '<div class="sk"></div><div class="sk short"></div><div class="sk"></div>';
      try {
        var res = await fetch('/research', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Webhook-Secret': demoKey() },
          body: JSON.stringify({ domain: domain })
        });
        var data = {};
        try { data = await res.json(); } catch (parseError) { data = {}; }
        if (!res.ok) {
          out.innerHTML = '<p class="err" role="alert">' + esc(friendlyError(res, data)) + '</p>';
          if (res.status === 401) document.getElementById('access-key').focus();
        } else {
          out.innerHTML = renderResult(data);
        }
      } catch (networkError) {
        out.innerHTML = '<p class="err" role="alert">The browser could not reach the research endpoint. Nothing was written. Try again in a minute.</p>';
      }
      button.disabled = false;
      button.textContent = 'Research';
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
