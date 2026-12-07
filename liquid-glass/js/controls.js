/* ตัวควบคุม: แถบนำทาง · สวิตช์ · segmented · slider · ปุ่ม (กด/ชี้) · ปุ่ม morph
   ส่งค่าออกทาง event lg:change {name, value, kind, final} เท่านั้น ไม่เรียกโมดูลอื่นตรง ๆ */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  const doc = root.document;
  const R = () => LG.refraction || null;
  const drop = (el, opts) => (R() && R().droplet ? R().droplet(el, opts) : { press() {}, lift() {}, setStrength() {} });
  const emit = (name, value, kind, final) => LG.emit('lg:change', { name, value, kind, final: final !== false });

  /* ---------- ปุ่ม: ยุบเมื่อกด เด้งกลับเมื่อปล่อย + แสงตามเมาส์ ---------- */
  function initButton(el) {
    const s = LG.spring(1, 'press', { restDelta: 0.0005 });
    const paint = v => { el.style.transform = v === 1 ? '' : 'scale(' + v.toFixed(4) + ')'; };
    const down = e => {
      if (e.button > 0) return;
      s.setFeel(LG.presets.press[0], LG.presets.press[1]);
      LG.to(s, 0.95, paint);
    };
    const up = () => {
      s.setFeel(LG.presets.release[0], LG.presets.release[1]);
      LG.to(s, 1, paint);
    };
    el.addEventListener('pointerdown', down);
    el.addEventListener('pointerup', up);
    el.addEventListener('pointerleave', up);
    el.addEventListener('pointercancel', up);
    el.addEventListener('keydown', e => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) down(e); });
    el.addEventListener('keyup', e => { if (e.key === ' ' || e.key === 'Enter') up(); });
    LG.pointerGlow(el);
  }

  function initDemoButtons(scope) {
    const out = scope.querySelector('[data-lg-demo-out]');
    const say = t => { if (out) out.textContent = t; };
    scope.querySelectorAll('[data-lg-demo]').forEach(b => {
      b.addEventListener('click', () => {
        const k = b.getAttribute('data-lg-demo');
        if (k === 'save') say('บันทึกแล้ว (ตัวอย่าง)');
        else if (k === 'share') say('ตัวอย่าง: ปุ่มนี้ไม่ได้คัดลอกลิงก์จริง');
        else if (k === 'like') {
          const on = b.getAttribute('aria-pressed') !== 'true';
          b.setAttribute('aria-pressed', String(on));
          b.classList.toggle('lgc-on', on);
          say(on ? 'ถูกใจแล้ว' : 'ยกเลิกถูกใจ');
        }
      });
    });
  }

  /* ---------- สวิตช์ ---------- */
  const switches = new WeakMap();
  function initSwitch(el) {
    const thumb = el.querySelector('.lgc-switch__thumb');
    const fill = el.querySelector('.lgc-switch__fill');
    if (!thumb) return;
    const geo = () => {
      const w = el.clientWidth, t = thumb.offsetWidth || 28;
      return { off: 2, on: Math.max(2, w - t - 2), t };
    };
    const on0 = el.getAttribute('aria-checked') === 'true';
    const x = LG.spring(on0 ? geo().on : 2, 'thumb', { restDelta: 0.05 });
    const sc = LG.spring(1, 'lens', { restDelta: 0.001 });
    const h = drop(thumb, { thickness: 20 });
    const paint = () => {
      thumb.style.transform = 'translateX(' + x.value.toFixed(2) + 'px) scale(' + sc.value.toFixed(3) + ')';
      if (fill) fill.style.width = (x.value + geo().t + 2).toFixed(1) + 'px';
    };
    const st = { dragging: false, suppress: false };
    function setValue(v, animate) {
      el.setAttribute('aria-checked', String(!!v));
      const g = geo();
      if (animate === false) { x.jump(v ? g.on : g.off); paint(); return; }
      LG.to(x, v ? g.on : g.off, paint);
    }
    const disabled = () => el.getAttribute('aria-disabled') === 'true';
    el.addEventListener('click', () => {
      if (st.suppress) { st.suppress = false; return; }
      if (disabled()) { nudge(); return; }
      const v = el.getAttribute('aria-checked') !== 'true';
      setValue(v);
      emit(el.getAttribute('name'), v, 'switch');
    });
    function nudge() {
      const g = geo();
      LG.to(x, g.off, paint, 260);
    }
    let startX = 0;
    LG.draggable(el, {
      threshold: 5,
      onDown() {
        if (disabled()) return;
        h.press();
        LG.to(sc, 1.35, paint);
      },
      onStart() { st.dragging = true; startX = x.value; },
      onMove(dx) {
        if (disabled()) return;
        const g = geo();
        let v = startX + dx;
        if (v < g.off) v = g.off + LG.rubber(v - g.off, 20);
        if (v > g.on) v = g.on + LG.rubber(v - g.on, 20);
        x.jump(v); paint();
      },
      onEnd(vel) {
        st.dragging = false;
        st.suppress = true;
        h.lift();
        LG.to(sc, 1, paint);
        if (disabled()) return;
        const g = geo();
        const proj = x.value + vel.vx * 0.08;
        const v = proj > (g.off + g.on) / 2;
        const changed = v !== (el.getAttribute('aria-checked') === 'true');
        el.setAttribute('aria-checked', String(v));
        LG.to(x, v ? g.on : g.off, paint, vel.vx);
        if (changed) emit(el.getAttribute('name'), v, 'switch');
        setTimeout(() => { st.suppress = false; }, 0);
      },
      onUp() { h.lift(); LG.to(sc, 1, paint); },
      onCancel() {
        st.dragging = false; h.lift(); LG.to(sc, 1, paint);
        setValue(el.getAttribute('aria-checked') === 'true');
      }
    });
    switches.set(el, { setValue });
    setValue(on0, false);
    const remeasure = () => setValue(el.getAttribute('aria-checked') === 'true', false);
    if (root.ResizeObserver) new ResizeObserver(remeasure).observe(el); else root.addEventListener('resize', remeasure);
  }

  /* ---------- segmented ---------- */
  function initSeg(group) {
    const pill = group.querySelector('.lgc-seg__pill');
    const radios = Array.from(group.querySelectorAll('input[type="radio"]'));
    if (!pill || !radios.length) return;
    const x = LG.spring(0, 'pill', { restDelta: 0.1 });
    const w = LG.spring(0, 'pillWidth', { restDelta: 0.1 });
    const h = drop(pill, { thickness: 18 });
    let settleTimer = 0;
    const paint = () => {
      const stretch = 1 + Math.min(0.15, Math.abs(x.velocity) / 4000);
      pill.style.width = w.value.toFixed(1) + 'px';
      pill.style.transform = 'translateX(' + x.value.toFixed(2) + 'px) scaleX(' + stretch.toFixed(3) + ')';
      if (x.atRest && w.atRest) {
        clearTimeout(settleTimer);
        settleTimer = setTimeout(() => { if (!group.matches(':active')) h.lift(); }, 60);
      }
    };
    const place = animate => {
      const r = radios.find(i => i.checked) || radios[0];
      const lab = r.closest('label');
      const tx = lab.offsetLeft, tw = lab.offsetWidth;
      if (animate === false || !w.value) { x.jump(tx); w.jump(tw); paint(); return; }
      h.press();
      LG.to(x, tx, paint);
      LG.to(w, tw, paint);
    };
    radios.forEach(r => r.addEventListener('change', () => {
      if (!r.checked) return;
      place(true);
      emit(r.name, r.value, 'seg');
    }));
    group.addEventListener('pointerdown', () => h.press());
    group.addEventListener('pointerup', () => setTimeout(() => { if (x.atRest) h.lift(); }, 120));
    group.addEventListener('pointerleave', () => { if (x.atRest) h.lift(); });
    place(false);
    root.addEventListener('resize', () => place(false));
    if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(() => place(false));
  }

  /* ---------- slider ---------- */
  const sliders = new WeakMap();
  function initSlider(wrap) {
    const input = wrap.querySelector('input[type="range"]');
    const fill = wrap.querySelector('.lgc-slider__fill');
    const thumb = wrap.querySelector('.lgc-slider__thumb');
    if (!input) return;
    const sc = LG.spring(1, 'lens', { restDelta: 0.001 });
    const h = thumb ? drop(thumb, { thickness: 20 }) : null;
    const frac = () => {
      const min = Number(input.min) || 0, max = Number(input.max) || 100;
      return max > min ? (Number(input.value) - min) / (max - min) : 0;
    };
    const paint = () => {
      const f = frac();
      const tw = thumb ? thumb.offsetWidth : 0;
      const W = wrap.clientWidth;
      const px = f * Math.max(0, W - tw);
      if (fill) fill.style.width = (px + tw / 2).toFixed(1) + 'px';
      if (thumb) thumb.style.transform = 'translateX(' + px.toFixed(1) + 'px) scale(' + sc.value.toFixed(3) + ')';
    };
    const press = () => { if (h) h.press(); LG.to(sc, 1.4, paint); };
    const lift = () => { if (h) h.lift(); LG.to(sc, 1, paint); };
    input.addEventListener('pointerdown', press);
    input.addEventListener('pointerup', lift);
    input.addEventListener('pointercancel', lift);
    input.addEventListener('blur', lift);
    input.addEventListener('input', () => {
      paint();
      if (/^demo-/.test(input.name)) input.setAttribute('aria-valuetext', input.value + '%');
      emit(input.name, Number(input.value), 'slider', false);
    });
    input.addEventListener('change', () => emit(input.name, Number(input.value), 'slider', true));
    sliders.set(wrap, { paint });
    paint();
    if (root.ResizeObserver) new ResizeObserver(paint).observe(wrap);
  }

  /* ---------- ปุ่ม morph: ขยายเป็นแผงสวิตช์ด่วนด้วยสปริง ---------- */
  function initMorph(host) {
    const toggle = host.querySelector('[data-lg-morph-toggle]');
    const panel = host.querySelector('[data-lg-morph-panel]');
    const close = host.querySelector('[data-lg-morph-close]');
    if (!toggle || !panel) return;
    const W = LG.spring(0, 'morph', { restDelta: 0.2 });
    const H = LG.spring(0, 'morph', { restDelta: 0.2 });
    let open = false;
    const paint = () => {
      host.style.width = W.value.toFixed(1) + 'px';
      host.style.height = H.value.toFixed(1) + 'px';
      const r = Math.min(H.value / 2, open ? 28 : H.value / 2);
      host.style.borderRadius = r.toFixed(1) + 'px';
      if (!open && W.atRest && H.atRest) {
        panel.hidden = true;
        host.style.width = host.style.height = host.style.borderRadius = '';
        host.classList.remove('lgc-morph--open');
      }
    };
    function setOpen(v, focus) {
      if (v === open) return;
      const startW = host.offsetWidth, startH = host.offsetHeight;
      if (!W.value) { W.jump(startW); H.jump(startH); }
      open = v;
      toggle.setAttribute('aria-expanded', String(v));
      if (v) {
        host.classList.add('lgc-morph--open');
        panel.hidden = false;
        host.style.width = 'auto'; host.style.height = 'auto';
        const tw = host.offsetWidth, th = host.offsetHeight;
        host.style.width = startW + 'px'; host.style.height = startH + 'px';
        LG.to(W, tw, paint); LG.to(H, th, paint);
        if (focus) { const f = panel.querySelector('[data-lg-switch]'); if (f) f.focus({ preventScroll: true }); }
      } else {
        panel.hidden = false;
        host.style.width = 'auto'; host.style.height = 'auto';
        host.classList.remove('lgc-morph--open');
        const saveHidden = panel.hidden; panel.hidden = true;
        const tw = host.offsetWidth, th = host.offsetHeight;
        panel.hidden = saveHidden;
        host.classList.add('lgc-morph--open');
        host.style.width = startW + 'px'; host.style.height = startH + 'px';
        LG.to(W, tw, paint); LG.to(H, th, paint);
        if (focus) toggle.focus({ preventScroll: true });
      }
    }
    toggle.addEventListener('click', () => setOpen(!open, true));
    if (close) close.addEventListener('click', () => setOpen(false, true));
    host.addEventListener('keydown', e => { if (e.key === 'Escape' && open) { e.stopPropagation(); setOpen(false, true); } });
    doc.addEventListener('pointerdown', e => { if (open && !host.contains(e.target)) setOpen(false, false); });
    LG.pointerGlow(host);
  }

  /* ---------- แถบนำทาง ---------- */
  function initNav(nav) {
    const track = nav.querySelector('[data-lg-nav-track]');
    const pill = nav.querySelector('[data-lg-nav-pill]');
    const links = Array.from(nav.querySelectorAll('[data-lg-nav-link]'));
    if (!track || !pill || !links.length) return;
    const x = LG.spring(0, 'pill', { restDelta: 0.1 });
    const w = LG.spring(0, 'pillWidth', { restDelta: 0.1 });
    const sc = LG.spring(1, 'lens', { restDelta: 0.001 });
    const h = drop(pill, { thickness: 22 });
    let current = links.findIndex(a => a.getAttribute('aria-current') === 'true');
    if (current < 0) current = 0;
    let dragging = false, lockSpy = 0;
    const paint = () => {
      const stretch = 1 + Math.min(0.15, Math.abs(x.velocity) / 3500);
      pill.style.width = w.value.toFixed(1) + 'px';
      pill.style.transform = 'translateX(' + x.value.toFixed(2) + 'px) scale(' + (stretch * sc.value).toFixed(3) + ',' + (sc.value / Math.sqrt(stretch)).toFixed(3) + ')';
      if (!dragging && x.atRest && w.atRest) { h.lift(); if (sc.target !== 1) LG.to(sc, 1, paint); }
    };
    function setCurrent(i, animate, by) {
      i = Math.max(0, Math.min(links.length - 1, i));
      links.forEach((a, k) => { if (k === i) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
      const moved = i !== current;
      current = i;
      const a = links[i];
      if (animate === false || !w.value) { x.jump(a.offsetLeft); w.jump(a.offsetWidth); paint(); return; }
      if (moved || by === 'drag') { h.press(); LG.to(sc, 1.08, paint); }
      LG.to(x, a.offsetLeft, paint);
      LG.to(w, a.offsetWidth, paint);
      if (moved) LG.emit('lg:nav', { id: a.getAttribute('href').slice(1) });
    }
    links.forEach((a, i) => a.addEventListener('click', () => { lockSpy = Date.now() + 900; setCurrent(i, true, 'click'); }));
    const fromHash = () => {
      const i = links.findIndex(a => a.getAttribute('href') === root.location.hash);
      if (i >= 0) setCurrent(i, true, 'hash');
    };
    root.addEventListener('hashchange', fromHash);

    /* ลากตัวบ่งชี้ไปตามแถบ */
    let startX = 0;
    LG.draggable(track, {
      threshold: 8,
      onStart() { dragging = true; startX = x.value; h.press(); LG.to(sc, 1.15, paint); },
      onMove(dx) {
        const min = links[0].offsetLeft, max = links[links.length - 1].offsetLeft + links[links.length - 1].offsetWidth - w.value;
        let v = startX + dx;
        if (v < min) v = min + LG.rubber(v - min, 40);
        if (v > max) v = max + LG.rubber(v - max, 40);
        x.jump(v); paint();
      },
      onEnd() {
        dragging = false;
        const mid = x.value + w.value / 2;
        let best = 0, bd = Infinity;
        links.forEach((a, k) => { const d = Math.abs(a.offsetLeft + a.offsetWidth / 2 - mid); if (d < bd) { bd = d; best = k; } });
        const swallow = e => e.preventDefault();
        track.addEventListener('click', swallow, { once: true, capture: true });
        setTimeout(() => track.removeEventListener('click', swallow, true), 0);
        lockSpy = Date.now() + 900;
        setCurrent(best, true, 'drag');
        const target = doc.querySelector(links[best].getAttribute('href'));
        if (target) target.scrollIntoView({ behavior: LG.env.reducedMotion ? 'auto' : 'smooth' });
        try { history.replaceState(null, '', links[best].getAttribute('href')); } catch (e) { /* sandbox */ }
      },
      onCancel() { dragging = false; setCurrent(current, true); }
    });

    /* scroll-spy (เสริม): ข้ามเมื่อหน้าไม่ได้เลื่อนเอง */
    if (root.IntersectionObserver) {
      const ids = links.map(a => a.getAttribute('href').slice(1));
      const seen = new Map();
      const io = new IntersectionObserver(entries => {
        entries.forEach(en => seen.set(en.target.id, en.isIntersecting ? en.intersectionRatio : 0));
        if (Date.now() < lockSpy || dragging || doc.documentElement.dataset.lgFrame === 'tall') return;
        let best = -1, br = 0;
        ids.forEach((id, k) => { const r = seen.get(id) || 0; if (r > br) { br = r; best = k; } });
        if (best >= 0 && best !== current) setCurrent(best, true, 'spy');
      }, { rootMargin: '-35% 0px -55% 0px', threshold: [0, 0.01, 0.5, 1] });
      ids.forEach(id => { const el = doc.getElementById(id); if (el) io.observe(el); });
    }
    const relayout = () => setCurrent(current, false);
    root.addEventListener('resize', relayout);
    if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(relayout);
    setCurrent(current, false);
    if (root.location.hash) fromHash();
  }

  LG.controls = {
    setValue(el, value) {
      const s = switches.get(el);
      if (s) s.setValue(!!value);
      else if (el.matches && el.matches('[data-lg-switch]')) el.setAttribute('aria-checked', String(!!value));
      else if (el.type === 'range') { el.value = value; const w = sliders.get(el.closest('[data-lg-slider]')); if (w) w.paint(); }
    },
    sync(el) {
      const w = sliders.get(el.closest ? el.closest('[data-lg-slider]') : el);
      if (w) w.paint();
    }
  };

  LG.modules.push({
    name: 'controls',
    init(scope) {
      scope.querySelectorAll('[data-lg-nav]').forEach(initNav);
      scope.querySelectorAll('[data-lg-btn]').forEach(initButton);
      scope.querySelectorAll('[data-lg-switch]').forEach(initSwitch);
      scope.querySelectorAll('[data-lg-seg]').forEach(initSeg);
      scope.querySelectorAll('[data-lg-slider]').forEach(initSlider);
      scope.querySelectorAll('[data-lg-morph]').forEach(initMorph);
      initDemoButtons(scope);
    }
  });
})(window);
