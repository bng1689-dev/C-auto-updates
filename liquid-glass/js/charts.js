/* กราฟ (SVG): sparkline · กราฟพื้นที่ + crosshair/tooltip · แถบจัดอันดับ · มุมมองตาราง
   ตามสกิล dataviz: ชุดเดียว ไม่มี legend · เส้น 2px · area ~10% · ข้อความใช้สีตัวอักษร */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  const doc = root.document;
  const NS = 'http://www.w3.org/2000/svg';
  const SERIES = '#338ced';
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function niceStep(span, n) {
    const raw = span / Math.max(1, n);
    const p = Math.pow(10, Math.floor(Math.log10(raw)));
    const m = raw / p;
    return (m >= 5 ? 10 : m >= 2 ? 5 : m >= 1 ? 2 : 1) * p;
  }
  const compact = v => (v >= 1000 ? LG.fmt.num(Math.round(v / 1000)) + 'K' : LG.fmt.num(v));

  /* ---------- sparkline ---------- */
  function spark(svg, values, up) {
    const draw = () => {
      const W = svg.clientWidth, H = svg.clientHeight;
      if (!W || !H) return;
      const min = Math.min.apply(null, values), max = Math.max.apply(null, values);
      const pad = 5, n = values.length;
      const X = i => pad + (i * (W - pad * 2)) / (n - 1);
      const Y = v => H - pad - ((v - min) / (max - min || 1)) * (H - pad * 2);
      const d = values.map((v, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1)).join('');
      const lx = X(n - 1), ly = Y(values[n - 1]);
      svg.innerHTML =
        '<path d="' + d + 'L' + lx.toFixed(1) + ' ' + H + 'L' + X(0) + ' ' + H + 'Z" fill="' + SERIES + '" fill-opacity=".14"/>' +
        '<path d="' + d + '" fill="none" stroke="rgba(255,255,255,.55)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' +
        '<circle cx="' + lx.toFixed(1) + '" cy="' + ly.toFixed(1) + '" r="4" fill="' + SERIES + '" stroke="#11163a" stroke-width="2"/>';
    };
    draw();
    if (root.ResizeObserver) new ResizeObserver(draw).observe(svg);
    svg.setAttribute('aria-label', 'แนวโน้ม 12 สัปดาห์ ' + (up ? 'ขาขึ้น' : 'ขาลง'));
  }

  function initStats(scope) {
    LG.data.stats.forEach(s => {
      const card = scope.querySelector('[data-lg-stat="' + s.id + '"]');
      if (!card) return;
      const svg = card.querySelector('[data-lg-mount="charts:spark"]');
      const up = s.spark[s.spark.length - 1] >= s.spark[0];
      if (svg) spark(svg, s.spark, up);
    });
  }

  /* ---------- กราฟพื้นที่ ---------- */
  function initDaily(scope) {
    const fig = scope.querySelector('[data-lg-chart="daily"]');
    if (!fig) return;
    const svg = fig.querySelector('[data-lg-mount="charts:area"]');
    const tip = fig.querySelector('[data-lg-mount="charts:tip"]');
    const title = fig.querySelector('[data-lg-chart-title]');
    const sub = fig.querySelector('[data-lg-chart-sub]');
    const tableWrap = fig.querySelector('[data-lg-chart-table]');
    const rows = fig.querySelector('[data-lg-mount="charts:rows"]');
    const plot = fig.querySelector('[data-lg-chart-plot]');
    const viewBtn = fig.querySelector('[data-lg-chart-view]');
    const live = fig.querySelector('[data-lg-chart-live]');
    const all = LG.data.daily;
    let range = 30, focus = -1, geo = null;
    const checked = fig.querySelector('input[name="chart-range"]:checked');
    if (checked) range = Number(checked.value) || 30;

    const slice = () => all.slice(all.length - range);
    function texts() {
      const d = slice();
      const avg = d.reduce((a, b) => a + b.plays, 0) / d.length;
      const first = d.slice(0, Math.min(7, d.length));
      const last = d.slice(-Math.min(7, d.length));
      const fa = first.reduce((a, b) => a + b.plays, 0) / first.length;
      const la = last.reduce((a, b) => a + b.plays, 0) / last.length;
      const ch = ((la - fa) / fa) * 100;
      if (range === 7) {
        const peak = d.reduce((a, b) => (b.plays > a.plays ? b : a));
        title.textContent = 'ยอดการฟังสูงสุดใน 7 วันอยู่ที่ ' + LG.fmt.day(peak.date) + ' (' + LG.fmt.num(peak.plays) + ' ครั้ง)';
      } else {
        title.textContent = 'ยอดการฟังรายวัน' + (ch >= 0 ? 'สูงขึ้น ' : 'ลดลง ') + Math.abs(ch).toFixed(0) + '% ใน ' + range + ' วัน';
      }
      sub.textContent = 'เฉลี่ย ' + LG.fmt.num(Math.round(avg / 100) * 100) + ' ครั้งต่อวัน · ' + LG.fmt.dayYear(d[0].date) + ' ถึง ' + LG.fmt.dayYear(d[d.length - 1].date);
    }
    function table() {
      rows.innerHTML = slice().slice().reverse().map(r =>
        '<tr><td>' + esc(LG.fmt.dayYear(r.date)) + '</td><td>' + esc(LG.fmt.num(r.plays)) + '</td></tr>').join('');
    }
    function draw() {
      const W = svg.clientWidth, H = svg.clientHeight;
      if (!W || !H) return;
      const d = slice();
      const narrow = W < 520;
      const m = { l: narrow ? 40 : 52, r: 14, t: 14, b: 30 };
      const vals = d.map(r => r.plays);
      const lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
      const step = niceStep(hi - lo || hi, narrow ? 3 : 4);
      const y0 = Math.floor((lo * 0.96) / step) * step, y1 = Math.ceil((hi * 1.02) / step) * step;
      const X = i => m.l + (i * (W - m.l - m.r)) / Math.max(1, d.length - 1);
      const Y = v => m.t + (1 - (v - y0) / (y1 - y0)) * (H - m.t - m.b);
      let g = '';
      for (let v = y0; v <= y1 + 1e-6; v += step) {
        const y = Y(v).toFixed(1);
        g += '<line x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y + '" y2="' + y + '" stroke="rgba(255,255,255,.12)" stroke-width="1"/>' +
          '<text x="' + (m.l - 8) + '" y="' + y + '" dy=".35em" text-anchor="end" class="lgv-axis">' + compact(v) + '</text>';
      }
      const every = Math.ceil(d.length / (narrow ? 3 : 6));
      d.forEach((r, i) => {
        if ((d.length - 1 - i) % every !== 0) return;
        g += '<text x="' + X(i).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="' + (i === d.length - 1 ? 'end' : 'middle') + '" class="lgv-axis">' + esc(LG.fmt.day(r.date)) + '</text>';
      });
      const line = d.map((r, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(r.plays).toFixed(1)).join('');
      const area = line + 'L' + X(d.length - 1).toFixed(1) + ' ' + Y(y0).toFixed(1) + 'L' + X(0).toFixed(1) + ' ' + Y(y0).toFixed(1) + 'Z';
      const li = d.length - 1;
      svg.innerHTML = g +
        '<path d="' + area + '" fill="' + SERIES + '" fill-opacity=".12"/>' +
        '<path d="' + line + '" fill="none" stroke="' + SERIES + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' +
        '<circle cx="' + X(li).toFixed(1) + '" cy="' + Y(d[li].plays).toFixed(1) + '" r="4.5" fill="' + SERIES + '" stroke="#0f1435" stroke-width="2"/>' +
        '<g class="lgv-cross" visibility="hidden"><line class="lgv-cross__l" y1="' + m.t + '" y2="' + (H - m.b) + '" stroke="rgba(255,255,255,.55)" stroke-width="1"/>' +
        '<circle class="lgv-cross__c" r="5" fill="' + SERIES + '" stroke="#fff" stroke-width="2"/></g>';
      geo = { X, Y, d, m, W, H };
      if (focus >= 0) show(Math.min(focus, d.length - 1));
    }
    function show(i) {
      if (!geo) return;
      focus = i;
      const r = geo.d[i];
      const cx = geo.X(i), cy = geo.Y(r.plays);
      const cross = svg.querySelector('.lgv-cross');
      cross.setAttribute('visibility', 'visible');
      const l = cross.querySelector('.lgv-cross__l'); l.setAttribute('x1', cx); l.setAttribute('x2', cx);
      const c = cross.querySelector('.lgv-cross__c'); c.setAttribute('cx', cx); c.setAttribute('cy', cy);
      tip.hidden = false;
      tip.innerHTML = '<span class="lgv-tip__d">' + esc(LG.fmt.dayYear(r.date)) + '</span><strong>' + esc(LG.fmt.num(r.plays)) + '</strong> ครั้ง';
      const tw = tip.offsetWidth;
      let left = cx - tw / 2;
      left = Math.max(4, Math.min(geo.W - tw - 4, left));
      tip.style.transform = 'translate(' + left.toFixed(0) + 'px,' + Math.max(0, cy - tip.offsetHeight - 14).toFixed(0) + 'px)';
    }
    function hide() {
      focus = -1;
      tip.hidden = true;
      const cross = svg.querySelector('.lgv-cross');
      if (cross) cross.setAttribute('visibility', 'hidden');
    }
    function nearest(clientX) {
      const r = svg.getBoundingClientRect();
      const x = clientX - r.left;
      const n = geo.d.length;
      const i = Math.round(((x - geo.m.l) / (geo.W - geo.m.l - geo.m.r)) * (n - 1));
      return Math.max(0, Math.min(n - 1, i));
    }
    plot.addEventListener('pointermove', e => { if (geo) show(nearest(e.clientX)); });
    plot.addEventListener('pointerdown', e => { if (geo) show(nearest(e.clientX)); });
    plot.addEventListener('pointerleave', hide);
    svg.setAttribute('tabindex', '0');
    svg.addEventListener('keydown', e => {
      if (!geo) return;
      const n = geo.d.length;
      let i = focus < 0 ? n - 1 : focus;
      if (e.key === 'ArrowLeft') i--; else if (e.key === 'ArrowRight') i++;
      else if (e.key === 'Home') i = 0; else if (e.key === 'End') i = n - 1;
      else if (e.key === 'Escape') { hide(); return; } else return;
      e.preventDefault();
      show(Math.max(0, Math.min(n - 1, i)));
      const r = geo.d[focus];
      if (live) live.textContent = LG.fmt.dayYear(r.date) + ' ' + LG.fmt.num(r.plays) + ' ครั้ง';
    });
    svg.addEventListener('focus', () => { if (geo) show(geo.d.length - 1); });
    svg.addEventListener('blur', hide);

    function setRange(r) {
      range = r; focus = -1; hide();
      texts(); table(); draw();
    }
    doc.addEventListener('lg:change', e => {
      const d = e.detail || {};
      if (d.name === 'chart-range') setRange(Number(d.value) || 30);
    });
    if (viewBtn) viewBtn.addEventListener('click', () => {
      const on = tableWrap.hidden;
      viewBtn.querySelector('span').textContent = on ? 'แสดงเป็นกราฟ' : 'แสดงเป็นตาราง';
      const use = viewBtn.querySelector('use');
      if (use) use.setAttribute('href', on ? '#i-chart' : '#i-table');
      tableWrap.hidden = !on;
      plot.hidden = on;
      if (!on) draw();
    });
    texts(); table(); draw();
    if (root.ResizeObserver) new ResizeObserver(draw).observe(svg);
    LG.charts = { setRange, render: draw };
  }

  /* ---------- แถบจัดอันดับ (HTML rows) ---------- */
  function initTop(scope) {
    const fig = scope.querySelector('[data-lg-chart="top"]');
    if (!fig) return;
    const list = fig.querySelector('[data-lg-mount="charts:bars"]');
    const title = fig.querySelector('[data-lg-chart-title]');
    const top = LG.data.top;
    const max = top[0].plays;
    list.innerHTML = top.map(t =>
      '<li class="lgv-bar"><span class="lgv-bar__name">' + esc(t.title) + '<small>' + esc(t.artist) + '</small></span>' +
      '<span class="lgv-bar__track"><span class="lgv-bar__fill" style="width:' + ((t.plays / max) * 100).toFixed(1) + '%"></span></span>' +
      '<span class="lgv-bar__val">' + esc(LG.fmt.num(t.plays)) + '</span></li>').join('');
    const lead = ((top[0].plays - top[1].plays) / top[1].plays) * 100;
    title.textContent = '"' + top[0].title + '" นำห่างอันดับสอง ' + lead.toFixed(0) + '% ใน 30 วัน';
  }

  LG.modules.push({
    name: 'charts',
    init(scope) {
      if (!LG.data) return;
      initStats(scope);
      initDaily(scope);
      initTop(scope);
    }
  });
})(window);
