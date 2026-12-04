(function () {
  var btn = document.getElementById('menu-btn'), side = document.getElementById('sidebar');
  if (btn) btn.addEventListener('click', function () { side.classList.toggle('open'); });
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

  if (d.activity) make('chart-activity', { type: 'line', data: { labels: d.activity.labels,
    datasets: [{ data: d.activity.values, borderColor: c('--orange'), borderWidth: 3, tension: .4, fill: true, pointRadius: 4,
      pointBackgroundColor: c('--yellow'), pointBorderWidth: 0,
      backgroundColor: function (ctx) { var a = ctx.chart.chartArea; if (!a) return 'transparent';
        var g = ctx.chart.ctx.createLinearGradient(0, a.top, 0, a.bottom); g.addColorStop(0, 'rgba(255,138,61,.35)'); g.addColorStop(1, 'rgba(255,138,61,0)'); return g; } }] },
    options: Object.assign({}, base, { scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: grid, border: { display: false } }, x: { grid: { display: false }, border: { display: false } } } }) });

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

// ===== copy buttons for lab commands =====
(function () {
  function copy(text, btn) {
    var done = function () { var old = btn.textContent; btn.textContent = 'Copied'; btn.classList.add('ok');
      setTimeout(function () { btn.textContent = old; btn.classList.remove('ok'); }, 1400); };
    if (navigator.clipboard && window.isSecureContext !== false) { navigator.clipboard.writeText(text).then(done, fallback); } else { fallback(); }
    function fallback() { var t = document.createElement('textarea'); t.value = text; document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); done(); } catch (e) {} t.remove(); }
  }
  document.querySelectorAll('[data-copy]').forEach(function (b) { b.addEventListener('click', function () { copy(b.dataset.copy, b); }); });
  var all = document.querySelector('[data-copy-all]');
  if (all) all.addEventListener('click', function () {
    copy(Array.prototype.map.call(document.querySelectorAll('#term code'), function (c) { return c.textContent; }).join('\n'), all);
  });
})();

// skill form: choosing a course fills the name when it is empty
(function () {
  var sel = document.getElementById('id_course'), name = document.getElementById('id_name');
  if (!sel || !name) return;
  sel.addEventListener('change', function () {
    if (!name.value.trim() && sel.value) name.value = sel.options[sel.selectedIndex].text;
  });
})();


// ===== AJAX practical lab step completion =====
(function () {
  var forms = document.querySelectorAll('.lab-step-form');
  if (!forms.length) return;

  forms.forEach(function (form) {
    form.addEventListener('submit', async function (event) {
      event.preventDefault();

      var button = form.querySelector('.lab-check');
      var item = form.closest('.steps li');
      if (!button || !item || button.disabled) return;

      button.disabled = true;
      item.classList.add('saving');

      try {
        var response = await fetch(form.action, {
          method: 'POST',
          body: new FormData(form),
          credentials: 'same-origin',
          headers: { 'X-Requested-With': 'XMLHttpRequest' }
        });

        var data = await response.json();
        if (!response.ok || !data.success) {
          throw new Error(data.error || 'Unable to save this step.');
        }

        item.classList.toggle('done', data.step_done);
        button.setAttribute('aria-pressed', String(data.step_done));
        button.setAttribute('aria-label', data.step_done ? 'Mark step not done' : 'Mark step done');
        button.textContent = data.step_done
          ? '\u2713'
          : String(Array.prototype.indexOf.call(item.parentElement.children, item) + 1);

        var count = document.querySelector('[data-lab-count]');
        if (count) count.textContent = data.done + ' of ' + data.total + ' steps complete';

        var progress = document.querySelector('[data-lab-progress]');
        if (progress) {
          progress.setAttribute('aria-valuenow', data.percentage);
          var fill = progress.querySelector('span');
          if (fill) fill.style.width = data.percentage + '%';
        }

        var status = document.querySelector('[data-lab-status]');
        if (status) status.hidden = data.status !== 'completed';

        item.classList.add('saved');
        window.setTimeout(function () { item.classList.remove('saved'); }, 650);
      } catch (error) {
        window.alert(error.message || 'Could not save progress. Please try again.');
      } finally {
        item.classList.remove('saving');
        button.disabled = false;
      }
    });
  });
})();
