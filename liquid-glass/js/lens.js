/* ห้องทดลอง: เลนส์แก้วลากได้ (แรงเฉื่อย · ยางยืดที่ขอบ · แตะเพื่อย้าย · คีย์ลูกศร) + แผงปรับค่า */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  const doc = root.document;

  function init(scope) {
    const wrap = scope.querySelector('[data-lg-lens]');
    if (!wrap) return;
    const stage = wrap.querySelector('[data-lg-lens-stage]');
    const lens = wrap.querySelector('[data-lg-lens-handle]');
    const note = wrap.querySelector('[data-lg-lens-note]');
    const live = wrap.querySelector('[data-lg-lens-live]');
    const reset = wrap.querySelector('[data-lg-lens-reset]');
    if (!stage || !lens) return;
    const R = LG.refraction;
    const input = n => wrap.querySelector('input[name="' + n + '"]');
    const out = n => wrap.querySelector('[data-lg-out="' + n + '"]');
    const params = {
      strength: Number((input('lens-strength') || {}).value || 100) / 100,
      bezel: Number((input('lens-bezel') || {}).value || 30),
      blur: Number((input('lens-blur') || {}).value || 2),
      aberration: Number((input('lens-aberration') || {}).value || 0) / 100
    };

    const x = LG.spring(0, 'drag', { restDelta: 0.1 });
    const y = LG.spring(0, 'drag', { restDelta: 0.1 });
    const sc = LG.spring(1, 'lens', { restDelta: 0.001 });
    const bounds = () => ({ w: stage.clientWidth - lens.offsetWidth, h: stage.clientHeight - lens.offsetHeight });
    const paint = () => { lens.style.transform = 'translate(' + x.value.toFixed(1) + 'px,' + y.value.toFixed(1) + 'px) scale(' + sc.value.toFixed(3) + ')'; };
    const clamp = (v, max) => Math.max(0, Math.min(max, v));
    function moveTo(tx, ty, vx, vy) {
      const b = bounds();
      LG.to(x, clamp(tx, b.w), paint, vx);
      LG.to(y, clamp(ty, b.h), paint, vy);
    }
    function center(animate) {
      const b = bounds();
      if (animate) moveTo(b.w / 2, b.h * 0.42); else { x.jump(b.w / 2); y.jump(b.h * 0.42); paint(); }
    }
    function say() {
      const b = bounds();
      if (live) live.textContent = 'เลนส์อยู่ที่ ' + Math.round((x.target / (b.w || 1)) * 100) + '% จากซ้าย ' + Math.round((y.target / (b.h || 1)) * 100) + '% จากบน';
    }

    /* การหักเห */
    let handle = null;
    const supported = !!(R && R.supported);
    const opts = () => ({
      bezel: params.bezel, blur: params.blur, aberration: params.aberration, rest: params.strength,
      thickness: 60, hover: false
    });
    if (R && R.attach) handle = R.attach(lens, opts());
    const frost = () => lens.style.setProperty('--lg-frost', 'blur(' + params.blur + 'px) saturate(180%)');
    frost();

    function applyParams(name, final) {
      const v = Number(input(name).value);
      if (name === 'lens-strength') { params.strength = v / 100; out(name).textContent = v + '%'; input(name).setAttribute('aria-valuetext', v + '%'); }
      if (name === 'lens-bezel') { params.bezel = v; out(name).textContent = v + ' px'; input(name).setAttribute('aria-valuetext', v + ' พิกเซล'); }
      if (name === 'lens-blur') { params.blur = v; out(name).textContent = v + ' px'; input(name).setAttribute('aria-valuetext', v + ' พิกเซล'); frost(); }
      if (name === 'lens-aberration') { params.aberration = v / 100; out(name).textContent = v + '%'; input(name).setAttribute('aria-valuetext', v + '%'); }
      if (!handle) return;
      if (name === 'lens-strength') handle.setStrength(params.strength);
      else if (final !== false || name !== 'lens-bezel') handle.update(opts());
    }
    let pending = 0;
    doc.addEventListener('lg:change', e => {
      const d = e.detail || {};
      if (!/^lens-/.test(d.name || '')) return;
      if (d.name === 'lens-strength') { applyParams(d.name); return; }
      cancelAnimationFrame(pending);
      pending = requestAnimationFrame(() => applyParams(d.name, d.final));
    });

    if (!supported) {
      if (note) note.hidden = false;
      ['lens-strength', 'lens-bezel', 'lens-aberration'].forEach(n => {
        const i = input(n); if (!i) return;
        i.disabled = true;
        const wrapEl = i.closest('[data-lg-slider]'); if (wrapEl) wrapEl.classList.add('lgl-off');
      });
    }

    /* ลาก + แตะ */
    let sx = 0, sy = 0;
    LG.draggable(lens, {
      threshold: 3,
      onDown() { LG.to(sc, 1.06, paint); },
      onStart() { sx = x.value; sy = y.value; lens.classList.add('lgl-lens--drag'); },
      onMove(dx, dy) {
        const b = bounds();
        let nx = sx + dx, ny = sy + dy;
        if (nx < 0) nx = LG.rubber(nx, 60); else if (nx > b.w) nx = b.w + LG.rubber(nx - b.w, 60);
        if (ny < 0) ny = LG.rubber(ny, 60); else if (ny > b.h) ny = b.h + LG.rubber(ny - b.h, 60);
        x.jump(nx); y.jump(ny); paint();
      },
      onEnd(v) {
        lens.classList.remove('lgl-lens--drag');
        LG.to(sc, 1, paint);
        moveTo(x.value + v.vx * 0.12, y.value + v.vy * 0.12, v.vx, v.vy);
        say();
      },
      onUp() { LG.to(sc, 1, paint); },
      onCancel() { lens.classList.remove('lgl-lens--drag'); LG.to(sc, 1, paint); moveTo(x.value, y.value); }
    });
    stage.addEventListener('click', e => {
      if (lens.contains(e.target)) return;
      const r = stage.getBoundingClientRect();
      moveTo(e.clientX - r.left - lens.offsetWidth / 2, e.clientY - r.top - lens.offsetHeight / 2);
      say();
    });
    lens.addEventListener('keydown', e => {
      const k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (!k) return;
      e.preventDefault();
      const s = e.shiftKey ? 60 : 16;
      moveTo(x.target + k[0] * s, y.target + k[1] * s);
      say();
    });
    if (reset) reset.addEventListener('click', () => { center(true); say(); });

    const relayout = () => { const b = bounds(); x.jump(clamp(x.value, b.w)); y.jump(clamp(y.value, b.h)); paint(); };
    if (root.ResizeObserver) new ResizeObserver(relayout).observe(stage);
    center(false);

    LG.lens = {
      setParams(p) {
        Object.assign(params, p || {});
        frost();
        if (handle) { handle.update(opts()); handle.setStrength(params.strength); }
      },
      reset: () => center(true)
    };
  }

  LG.modules.push({ name: 'lens', init });
})(window);
