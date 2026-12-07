(function () {
  var btn = document.getElementById('menu-btn'), side = document.getElementById('sidebar');
  if (btn && side) {
    var backdrop = document.createElement('button');
    backdrop.type = 'button';
    backdrop.className = 'sidebar-backdrop';
    backdrop.setAttribute('aria-label', 'Close navigation menu');
    backdrop.hidden = true;
    side.insertAdjacentElement('afterend', backdrop);

    function closeMenu() {
      side.classList.remove('open');
      backdrop.hidden = true;
      btn.setAttribute('aria-expanded', 'false');
      btn.setAttribute('aria-label', 'Open navigation');
      document.body.classList.remove('menu-open');
    }
    function openMenu() {
      side.classList.add('open');
      backdrop.hidden = false;
      btn.setAttribute('aria-expanded', 'true');
      btn.setAttribute('aria-label', 'Close navigation');
      document.body.classList.add('menu-open');
    }

    btn.setAttribute('aria-controls', 'sidebar');
    btn.setAttribute('aria-expanded', 'false');
    btn.addEventListener('click', function () {
      if (side.classList.contains('open')) closeMenu();
      else openMenu();
    });
    backdrop.addEventListener('click', closeMenu);
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && side.classList.contains('open')) closeMenu();
    });
    side.querySelectorAll('nav a').forEach(function (link) {
      link.addEventListener('click', closeMenu);
    });
    window.addEventListener('resize', function () {
      if (window.innerWidth > 900) closeMenu();
    });
  }
  document.querySelectorAll('.messages .msg').forEach(function (m) {
    setTimeout(function () { m.style.opacity = 0; setTimeout(function () { m.remove(); }, 400); }, 4500);
  });

  var node = document.getElementById('chart-data');
  if (!node || typeof Chart === 'undefined') return;
  var d = JSON.parse(node.textContent);
  var css = getComputedStyle(document.documentElement);
  var c = function (n) { return css.getPropertyValue(n).trim(); };
  Chart.defaults.font.family = c('--font');
  Chart.defaults.color = c('--muted');
  var grid = { color: 'rgba(140,155,196,.14)' };
  var base = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } };
  var make = function (id, cfg) { var el = document.getElementById(id); if (el) new Chart(el, cfg); };
  var pct = { beginAtZero: true, max: 100, grid: grid, border: { display: false }, ticks: { callback: function (v) { return v + '%'; } } };
  // horizontal or vertical gradient fill for bars
  var grad = function (horizontal, from, to) {
    return function (ctx) {
      var a = ctx.chart.chartArea; if (!a) return from;
      var g = horizontal ? ctx.chart.ctx.createLinearGradient(a.left, 0, a.right, 0) : ctx.chart.ctx.createLinearGradient(0, a.bottom, 0, a.top);
      g.addColorStop(0, from); g.addColorStop(1, to); return g;
    };
  };

  if (d.skills) make('chart-skills', { type: 'bar', data: { labels: d.skills.labels,
    datasets: [{ data: d.skills.values, backgroundColor: grad(true, c('--cyan'), c('--violet')), borderRadius: 99, borderSkipped: false, barThickness: 14 }] },
    options: Object.assign({}, base, { indexAxis: 'y', scales: { x: pct, y: { grid: { display: false }, border: { display: false } } } }) });

  if (d.category) make('chart-category', { type: 'bar', data: { labels: d.category.labels,
    datasets: [{ data: d.category.values, backgroundColor: grad(false, c('--violet'), c('--blue')), borderRadius: 8, borderSkipped: false, maxBarThickness: 46 }] },
    options: Object.assign({}, base, { scales: { y: pct, x: { grid: { display: false }, border: { display: false } } } }) });
})();

// ===== animations =====
(function () {
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (typeof Chart !== 'undefined') { Chart.defaults.animation = { duration: reduce ? 0 : 1500, easing: 'easeOutQuart' }; }
  if (reduce) return;
  // progress ring fills from 0
  document.querySelectorAll('.ring[data-p]').forEach(function (r) {
    var target = r.dataset.p; r.style.setProperty('--p', 0);
    setTimeout(function () { r.style.setProperty('--p', target); }, 250);
  });
  // number count-up
  document.querySelectorAll('[data-count]').forEach(function (el) {
    var end = parseInt(el.dataset.count, 10) || 0, suffix = el.dataset.suffix || '', t0 = null, dur = 1300;
    el.textContent = '0' + suffix;
    function step(ts) {
      if (!t0) t0 = ts;
      var k = Math.min((ts - t0) / dur, 1), e = 1 - Math.pow(1 - k, 3);
      el.textContent = Math.round(end * e) + suffix;
      if (k < 1) requestAnimationFrame(step);
    }
    setTimeout(function () { requestAnimationFrame(step); }, 250);
  });
})();

// Skill form: select course name/category defaults only when explicitly changed.
document.addEventListener('change', function (event) {
  if (!event.target.matches('#id_course')) return;
  var select = event.target;
  var name = document.getElementById('id_name');
  var category = document.getElementById('id_category');
  var option = select.options[select.selectedIndex];
  if (name && !name.value.trim() && select.value) name.value = option.text;
  if (category && option && option.dataset.category) category.value = option.dataset.category;
});

// Lab copy controls use delegation because .content is refreshed after progress changes.
document.addEventListener('click', function (event) {
  var button = event.target.closest('[data-copy], [data-copy-all]');
  if (!button) return;
  var text = button.hasAttribute('data-copy')
    ? button.dataset.copy
    : Array.prototype.map.call(document.querySelectorAll('#term code'), function (code) {
        return code.textContent;
      }).join('\\n');
  copyText(text, button);
});

function copyText(text, button) {
  function copied() {
    var old = button.textContent;
    button.textContent = 'Copied';
    button.classList.add('ok');
    window.setTimeout(function () {
      button.textContent = old;
      button.classList.remove('ok');
    }, 1400);
  }
  function fallback() {
    var area = document.createElement('textarea');
    area.value = text;
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); copied(); } catch (error) {}
    area.remove();
  }
  if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(copied, fallback);
  } else {
    fallback();
  }
}

// Lab-step and roadmap-module progress: POST once, then refresh only .content.
document.addEventListener('submit', async function (event) {
  var form = event.target;
  if (!(form instanceof HTMLFormElement) || !form.matches('.steps form, .node form')) return;
  event.preventDefault();

  var button = form.querySelector('button[type="submit"], button:not([type])');
  if (button && button.disabled) return;
  if (button) button.disabled = true;

  var content = document.querySelector('.content');
  var scrollTop = window.scrollY;
  var postSucceeded = false;

  try {
    var response = await fetch(form.action, {
      method: 'POST',
      body: new FormData(form),
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json'
      }
    });
    if (!response.ok) throw new Error('Progress update failed.');
    var result = await response.json();
    if (!result.success) throw new Error(result.error || 'Progress update failed.');
    postSucceeded = true;

    var pageResponse = await fetch(window.location.href, {
      method: 'GET',
      credentials: 'same-origin',
      headers: {'X-Requested-With': 'XMLHttpRequest'}
    });
    if (!pageResponse.ok) throw new Error('Could not refresh the updated content.');
    var html = await pageResponse.text();
    var parsed = new DOMParser().parseFromString(html, 'text/html');
    var freshContent = parsed.querySelector('.content');
    if (!content || !freshContent) throw new Error('Updated content was not found.');

    content.classList.add('swap');
    content.innerHTML = freshContent.innerHTML;
    window.scrollTo(window.scrollX, scrollTop);
    requestAnimationFrame(function () {
      content.classList.remove('swap');
      window.scrollTo(window.scrollX, scrollTop);
    });
  } catch (error) {
    if (!postSucceeded) {
      // If the POST itself failed, allow the browser's normal form submission fallback.
      HTMLFormElement.prototype.submit.call(form);
      return;
    }
    // The write succeeded; do not submit it again and accidentally toggle it back.
    window.location.reload();
  } finally {
    if (button && button.isConnected) button.disabled = false;
  }
}, true);
