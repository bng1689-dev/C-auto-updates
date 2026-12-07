/* ข้อมูลตัวอย่าง · การตั้งค่า · เริ่มระบบ
   ลำดับ: settings → refraction.init → scan → init โมดูล (แต่ละตัวใน try/catch) → lg:ready */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  const env = LG.env || {};
  const doc = root.document;
  const html = doc.documentElement;

  /* ---------- ข้อมูลตัวอย่าง (ตายตัว, seeded) ---------- */
  function rng(seed) {
    let s = seed % 2147483647; if (s <= 0) s += 2147483646;
    return () => (s = (s * 16807) % 2147483647) / 2147483647;
  }
  const daily = (() => {
    const r = rng(20261206), out = [];
    const end = new Date(2026, 11, 6);
    for (let i = 89; i >= 0; i--) {
      const d = new Date(end.getFullYear(), end.getMonth(), end.getDate() - i);
      const t = 89 - i;
      const wk = d.getDay() === 0 || d.getDay() === 6 ? 1.12 : d.getDay() === 5 ? 1.06 : 1;
      const trend = 118000 + t * 420 + (t > 60 ? (t - 60) * 520 : 0);
      const plays = Math.round((trend * wk * (0.96 + r() * 0.08)) / 10) * 10;
      out.push({ date: d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'), plays });
    }
    return out;
  })();

  LG.data = Object.freeze({
    tracks: [
      { id: 't1', title: 'แสงเหนือเมือง', artist: 'วงกระจกใส', duration: 204, hue: [212, 268] },
      { id: 't2', title: 'คลื่นสีคราม', artist: 'ณิชา ลมฟ้า', duration: 187, hue: [190, 232] },
      { id: 't3', title: 'ฝนเดือนธันวา', artist: 'The Prism Hours', duration: 231, hue: [262, 318] }
    ],
    stats: [
      { id: 'listeners', label: 'ผู้ฟังต่อวัน (เฉลี่ย)', value: 48210, unit: 'คน', delta: 12.4, deltaUnit: '%', goodUp: true,
        spark: [38100, 39400, 39050, 40820, 41500, 42980, 42300, 44150, 45020, 45900, 47100, 48210] },
      { id: 'hours', label: 'ชั่วโมงการฟังรวม', value: 312480, unit: 'ชม.', delta: 8.1, deltaUnit: '%', goodUp: true,
        spark: [262000, 270400, 268100, 279900, 284300, 281700, 290600, 296200, 299800, 304100, 309000, 312480] },
      { id: 'followers', label: 'ผู้ติดตามใหม่', value: 6920, unit: 'คน', delta: 21.6, deltaUnit: '%', goodUp: true,
        spark: [4210, 4480, 4390, 4870, 5120, 5040, 5530, 5810, 6050, 6280, 6610, 6920] },
      { id: 'completion', label: 'อัตราฟังจนจบเพลง', value: 63.5, unit: '%', delta: -1.8, deltaUnit: ' จุด', goodUp: true,
        spark: [66.1, 65.8, 66.4, 65.9, 65.2, 65.6, 64.9, 64.7, 64.1, 64.4, 63.8, 63.5] }
    ],
    daily,
    top: [
      { title: 'แสงเหนือเมือง', artist: 'วงกระจกใส', plays: 412300 },
      { title: 'คลื่นสีคราม', artist: 'ณิชา ลมฟ้า', plays: 356900 },
      { title: 'ฝนเดือนธันวา', artist: 'The Prism Hours', plays: 298400 },
      { title: 'เมืองกระจก', artist: 'สายรุ้งกลางคืน', plays: 241700 },
      { title: 'เที่ยงคืนสีม่วง', artist: 'ภูผา แสงจันทร์', plays: 187200 }
    ]
  });

  /* รูปแบบตัวเลข/วันที่ไทย (ตัวเลขอารบิก) */
  const MONTHS = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.'];
  LG.fmt = {
    num: (n, d) => Number(n).toLocaleString('en-US', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }),
    day: iso => { const p = iso.split('-'); return Number(p[2]) + ' ' + MONTHS[Number(p[1]) - 1]; },
    dayYear: iso => { const p = iso.split('-'); return Number(p[2]) + ' ' + MONTHS[Number(p[1]) - 1] + ' ' + (Number(p[0]) + 543); },
    time: s => { s = Math.max(0, Math.floor(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }
  };

  /* ---------- การตั้งค่า ---------- */
  const KEY = 'lg.settings.v1';
  const DEFAULTS = { motion: false, refraction: true, transparency: false, contrast: false };
  let state = Object.assign({}, DEFAULTS);
  try {
    const saved = JSON.parse(root.localStorage.getItem(KEY) || 'null');
    if (saved && typeof saved === 'object') for (const k in DEFAULTS) if (typeof saved[k] === 'boolean') state[k] = saved[k];
  } catch (e) { /* ไม่มี storage */ }

  const mq = q => (root.matchMedia ? root.matchMedia(q) : { matches: false });
  const supportsBackdrop = !!(root.CSS && CSS.supports &&
    (CSS.supports('backdrop-filter', 'blur(1px)') || CSS.supports('-webkit-backdrop-filter', 'blur(1px)')));

  function effective() {
    const osSolid = mq('(prefers-reduced-transparency: reduce)').matches || mq('(prefers-contrast: more)').matches || mq('(forced-colors: active)').matches;
    let tier;
    if (env.forcedTier != null) tier = env.forcedTier;
    else if (state.transparency || state.contrast || osSolid || !supportsBackdrop) tier = 0;
    else if (state.refraction && LG.refraction && LG.refraction.supported) tier = 2;
    else tier = 1;
    if (env.forcedTier === 2 && !(LG.refraction && LG.refraction.supported)) tier = 1;
    return { tier, motion: state.motion && !env.reducedMotion, osSolid };
  }

  function write() {
    const eff = effective();
    html.dataset.lgTier = String(eff.tier);
    html.dataset.lgMotion = state.motion ? 'on' : 'off';
    html.dataset.lgRefraction = state.refraction ? 'on' : 'off';
    html.dataset.lgTransparency = state.transparency ? 'reduced' : 'normal';
    html.dataset.lgContrast = state.contrast ? 'more' : 'normal';
    if (LG.refraction && LG.refraction.setEnabled) LG.refraction.setEnabled(eff.tier === 2);
    status(eff);
    return eff;
  }

  function status(eff) {
    const sup = LG.refraction && LG.refraction.supported;
    let text;
    if (eff.tier === 2) text = 'เอฟเฟกต์บนเบราว์เซอร์นี้: หักเหแสงเต็มรูปแบบ';
    else if (eff.tier === 0) text = env.forcedTier === 0 ? 'เอฟเฟกต์บนเบราว์เซอร์นี้: กระจกทึบ (บังคับด้วย ?tier=0)'
      : (state.transparency || state.contrast || eff.osSolid) ? 'เอฟเฟกต์บนเบราว์เซอร์นี้: กระจกทึบ (ตามที่ตั้งค่าให้อ่านง่าย)'
      : 'เอฟเฟกต์บนเบราว์เซอร์นี้: กระจกทึบ (เบราว์เซอร์นี้ไม่รองรับการเบลอฉากหลัง)';
    else if (sup) text = 'เอฟเฟกต์บนเบราว์เซอร์นี้: กระจกฝ้า (ปิดการหักเหแสงไว้)';
    else text = 'เอฟเฟกต์บนเบราว์เซอร์นี้: กระจกฝ้า — การหักเหแสงยังไม่รองรับบน iPhone/iPad, Safari และ Firefox ลองเปิดใน Chrome หรือ Edge บนคอมพิวเตอร์หรือ Android';
    doc.querySelectorAll('[data-lg-status]').forEach(el => {
      el.dataset.lgStatusTier = String(eff.tier);
      const t = el.querySelector('[data-lg-status-text]');
      if (t) t.textContent = text;
    });
    doc.querySelectorAll('[data-lg-status-mirror]').forEach(el => { el.textContent = text; });
    const hint = doc.querySelector('[data-lg-refraction-hint]');
    if (hint) hint.textContent = sup ? 'ขอบกระจกบิดภาพด้านหลังเหมือนเลนส์' : 'เบราว์เซอร์นี้ยังไม่รองรับ (ใช้ได้บน Chrome และ Edge)';
    doc.querySelectorAll('[data-lg-switch][name="refraction"]').forEach(b => {
      if (!sup) { b.setAttribute('aria-disabled', 'true'); b.setAttribute('aria-checked', 'false'); }
      else b.removeAttribute('aria-disabled');
    });
  }

  LG.settings = {
    get: () => Object.assign({}, state),
    effective,
    set(patch, source) {
      const changed = [];
      for (const k in patch) if (k in DEFAULTS && typeof patch[k] === 'boolean' && state[k] !== patch[k]) { state[k] = patch[k]; changed.push(k); }
      if (!changed.length) return;
      try { root.localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* ไม่เป็นไร */ }
      const eff = write();
      LG.emit('lg:settings', { settings: LG.settings.get(), effective: eff, changed, source: source || null });
      syncSwitches();
    },
    reset() { LG.settings.set(Object.assign({}, DEFAULTS)); }
  };

  function syncSwitches() {
    const sup = LG.refraction && LG.refraction.supported;
    doc.querySelectorAll('[data-lg-switch]').forEach(el => {
      const name = el.getAttribute('name');
      if (!(name in DEFAULTS)) return;
      const v = name === 'refraction' && !sup ? false : state[name];
      if (LG.controls && LG.controls.setValue) LG.controls.setValue(el, v);
      else el.setAttribute('aria-checked', String(v));
    });
  }

  /* สวิตช์ → การตั้งค่า (app.js เป็นสะพานเดียว) */
  doc.addEventListener('lg:change', e => {
    const d = e.detail || {};
    if (d.kind === 'switch' && d.name in DEFAULTS) {
      if (d.name === 'refraction' && !(LG.refraction && LG.refraction.supported)) { syncSwitches(); return; }
      LG.settings.set({ [d.name]: !!d.value }, 'switch');
    }
  });

  /* หน้าใน iframe ที่สูงตามเนื้อหา: แถบนำทางเป็นแถบบนธรรมดา */
  function frameCheck() {
    const tall = root.innerHeight > 1400 && root.innerHeight >= doc.documentElement.scrollHeight - 4;
    if (tall) html.dataset.lgFrame = 'tall'; else delete html.dataset.lgFrame;
  }

  /* ---------- เริ่มระบบ ---------- */
  LG.boot = function () {
    if (LG.booted) return;
    LG.booted = true;
    if (LG.refraction && LG.refraction.init) {
      try { LG.refraction.init(); } catch (e) { console.warn('[LG] refraction', e); }
    }
    const eff = write();
    if (LG.refraction && LG.refraction.scan) {
      try { LG.refraction.scan(doc); } catch (e) { console.warn('[LG] scan', e); }
    }
    for (const m of LG.modules) {
      try { if (m && m.init) m.init(doc); } catch (e) { console.warn('[LG] ' + (m && m.name), e); }
    }
    syncSwitches();
    frameCheck();
    root.addEventListener('resize', frameCheck);
    ['(prefers-reduced-transparency: reduce)', '(prefers-contrast: more)', '(forced-colors: active)'].forEach(q => {
      const m = mq(q);
      if (m.addEventListener) m.addEventListener('change', () => write());
    });
    if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(frameCheck);
    html.classList.add('lg-ready');
    LG.emit('lg:ready', { effective: eff });
  };

  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', LG.boot);
  else LG.boot();
})(window);
