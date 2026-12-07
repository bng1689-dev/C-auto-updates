/* เอนจินสปริง + ticker กลาง + ตัวช่วยลาก/แสงตามเมาส์
   สปริงคำนวณแบบ closed-form (damped harmonic oscillator) จึงไม่ขึ้นกับ frame rate
   พารามิเตอร์แบบ Apple: duration = คาบของสปริงที่ไม่มีแรงหน่วง, bounce 0 = หน่วงพอดี */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  LG.modules = LG.modules || [];

  /* ---------- สภาพแวดล้อม ---------- */
  const env = LG.env = LG.env || {};
  const nav = root.navigator || {};
  const ua = nav.userAgent || '';
  const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && (nav.maxTouchPoints || 0) > 1);
  let chromium = false;
  const brands = nav.userAgentData && nav.userAgentData.brands;
  if (Array.isArray(brands)) chromium = brands.some(b => /Chromium/.test(b.brand));
  else if (root.CSS && CSS.supports && CSS.supports('-webkit-app-region', 'inherit')) chromium = true;
  else chromium = /Chrome\/|Chromium\/|Edg\//.test(ua);
  env.chromium = chromium && !ios;
  env.ios = ios;
  let forced = null;
  try {
    const t = new URLSearchParams(root.location ? root.location.search : '').get('tier');
    if (t === '0' || t === '1' || t === '2') forced = Number(t);
  } catch (e) { /* ไม่มี location */ }
  env.forcedTier = forced;
  const mq = q => (root.matchMedia ? root.matchMedia(q) : { matches: false, addEventListener() {} });
  const rm = mq('(prefers-reduced-motion: reduce)');
  env.reducedMotion = rm.matches;
  if (rm.addEventListener) rm.addEventListener('change', e => { env.reducedMotion = e.matches; });
  env.finePointer = mq('(hover: hover) and (pointer: fine)').matches;

  /* ---------- สปริง ---------- */
  const TAU = Math.PI * 2;
  class Spring {
    constructor(value = 0, opts = {}) {
      this.value = value;
      this.target = value;
      this.velocity = 0;
      this.restDelta = opts.restDelta != null ? opts.restDelta : 0.001;
      this.restSpeed = opts.restSpeed != null ? opts.restSpeed : this.restDelta;
      this.setFeel(opts.duration != null ? opts.duration : 0.5, opts.bounce || 0);
    }
    setFeel(duration, bounce) {
      this.duration = Math.max(0.05, duration);
      this.bounce = Math.min(0.95, Math.max(-1, bounce));
      return this;
    }
    get atRest() { return this.value === this.target && this.velocity === 0; }
    setTarget(t, v) {
      this.target = t;
      if (v != null) this.velocity = v;
      return this;
    }
    jump(v) {
      this.value = this.target = v;
      this.velocity = 0;
      return this;
    }
    /* เดินเวลา dt วินาที คืนค่า true ถ้ายังเคลื่อนอยู่ */
    step(dt) {
      if (this.atRest) return false;
      const w0 = TAU / this.duration;
      const b = this.bounce;
      const z = b >= 0 ? 1 - b : 1 / (1 + b);
      const x0 = this.value - this.target;
      const v0 = this.velocity;
      let x, v;
      if (Math.abs(z - 1) < 1e-4) {
        const e = Math.exp(-w0 * dt);
        const B = v0 + w0 * x0;
        x = e * (x0 + B * dt);
        v = e * (B - w0 * (x0 + B * dt));
      } else if (z < 1) {
        const wd = w0 * Math.sqrt(1 - z * z);
        const e = Math.exp(-z * w0 * dt);
        const B = (v0 + z * w0 * x0) / wd;
        const c = Math.cos(wd * dt), s = Math.sin(wd * dt);
        x = e * (x0 * c + B * s);
        v = e * ((B * wd - z * w0 * x0) * c + (-x0 * wd - z * w0 * B) * s);
      } else {
        const sq = Math.sqrt(z * z - 1);
        const r1 = -w0 * (z - sq), r2 = -w0 * (z + sq);
        const C2 = (v0 - r1 * x0) / (r2 - r1), C1 = x0 - C2;
        const e1 = Math.exp(r1 * dt), e2 = Math.exp(r2 * dt);
        x = C1 * e1 + C2 * e2;
        v = C1 * r1 * e1 + C2 * r2 * e2;
      }
      if (Math.abs(x) < this.restDelta && Math.abs(v) < this.restSpeed) {
        this.value = this.target;
        this.velocity = 0;
        return false;
      }
      this.value = this.target + x;
      this.velocity = v;
      return true;
    }
  }
  LG.Spring = Spring;

  /* ค่าเริ่มต้น [duration, bounce] */
  LG.presets = {
    press: [0.25, 0], release: [0.35, 0.4], pill: [0.45, 0.2], pillWidth: [0.3, 0.1],
    thumb: [0.35, 0.25], lens: [0.3, 0.3], drag: [0.55, 0.15], glow: [0.2, 0], morph: [0.5, 0.22]
  };
  LG.spring = function (value, preset, extra) {
    const p = (typeof preset === 'string' ? LG.presets[preset] : preset) || LG.presets.drag;
    return new Spring(value, Object.assign({ duration: p[0], bounce: p[1] }, extra || {}));
  };

  /* ---------- ticker กลาง: rAF เดียว หลับเมื่อไม่มีงาน ---------- */
  const jobs = new Set();
  let raf = 0, last = 0;
  const raf_ = root.requestAnimationFrame ? root.requestAnimationFrame.bind(root) : f => setTimeout(() => f(Date.now()), 16);
  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(Math.max((now - last) / 1000, 0), 0.064) : 1 / 60;
    last = now;
    for (const job of Array.from(jobs)) {
      let keep = false;
      try { keep = job(dt); } catch (e) { keep = false; console.warn('[LG] ticker', e); }
      if (!keep) jobs.delete(job);
    }
    if (jobs.size) { if (!raf) raf = raf_(frame); } else last = 0;
  }
  LG.ticker = {
    add(job) { jobs.add(job); if (!raf) raf = raf_(frame); return job; },
    remove(job) { jobs.delete(job); },
    get size() { return jobs.size; }
  };

  const instant = () => env.reducedMotion || (root.document && root.document.hidden);
  /* animate: เดินสปริงทุกเฟรมและเรียก render(value) จนหยุดนิ่ง */
  LG.animate = function (spring, render) {
    if (spring._job) LG.ticker.remove(spring._job);
    const job = dt => {
      const moving = spring.step(dt);
      render(spring.value, spring);
      if (!moving) spring._job = null;
      return moving;
    };
    spring._job = job;
    if (instant()) {
      spring.jump(spring.target);
      render(spring.value, spring);
      spring._job = null;
      return { stop() {} };
    }
    LG.ticker.add(job);
    return { stop() { LG.ticker.remove(job); spring._job = null; } };
  };
  LG.to = function (spring, target, render, velocity) {
    spring.setTarget(target, velocity);
    return LG.animate(spring, render);
  };

  /* ยางยืดที่ขอบ: over = ระยะเกิน, dim = ขนาดอ้างอิง */
  LG.rubber = function (over, dim, c) {
    const k = c == null ? 0.55 : c;
    if (!dim) return 0;
    const s = Math.sign(over), a = Math.abs(over);
    return s * (1 - 1 / ((a * k) / dim + 1)) * dim;
  };

  /* ---------- การลาก ----------
     opts: {threshold, onStart(e), onMove(dx, dy, e), onEnd({vx, vy}, e), onTap(e), onCancel(e)}
     ความเร็วคำนวณจาก 80 ms สุดท้าย (px/s) */
  LG.draggable = function (el, opts) {
    const o = Object.assign({ threshold: 4 }, opts || {});
    let id = null, sx = 0, sy = 0, moved = false, samples = [];
    const now = () => (root.performance ? performance.now() : Date.now());
    function down(e) {
      if (id !== null || (e.pointerType === 'mouse' && e.button !== 0)) return;
      id = e.pointerId; sx = e.clientX; sy = e.clientY; moved = false;
      samples = [{ x: sx, y: sy, t: now() }];
      /* จับ pointer ยังไม่ได้จนกว่าจะเริ่มลาก จึงฟังการปล่อยที่ window ด้วย ไม่ให้ท่าทางค้าง */
      root.addEventListener('pointermove', move);
      root.addEventListener('pointerup', up);
      root.addEventListener('pointercancel', cancel_);
      if (o.onDown) o.onDown(e);
    }
    const up = e => finish(e, false), cancel_ = e => finish(e, true);
    function move(e) {
      if (e.pointerId !== id) return;
      const dx = e.clientX - sx, dy = e.clientY - sy;
      if (!moved && Math.hypot(dx, dy) < o.threshold) return;
      if (!moved) {
        moved = true;
        /* จับ pointer เฉพาะเมื่อเริ่มลากจริง เพื่อให้การแตะธรรมดายังคลิกลิงก์/ปุ่มข้างในได้ */
        try { el.setPointerCapture(id); } catch (err) { /* ไม่รองรับ */ }
        if (o.onStart) o.onStart(e);
      }
      const t = now();
      samples.push({ x: e.clientX, y: e.clientY, t });
      while (samples.length > 2 && t - samples[0].t > 80) samples.shift();
      if (o.onMove) o.onMove(dx, dy, e);
    }
    function finish(e, cancel) {
      if (e.pointerId !== id) return;
      id = null;
      root.removeEventListener('pointermove', move);
      root.removeEventListener('pointerup', up);
      root.removeEventListener('pointercancel', cancel_);
      try { el.releasePointerCapture(e.pointerId); } catch (err) { /* ไม่เป็นไร */ }
      if (cancel) { if (o.onCancel) o.onCancel(e); return; }
      if (!moved) { if (o.onTap) o.onTap(e); if (o.onUp) o.onUp(e); return; }
      const a = samples[0], b = samples[samples.length - 1];
      const dt = Math.max((b.t - a.t) / 1000, 1 / 120);
      const vel = { vx: (b.x - a.x) / dt, vy: (b.y - a.y) / dt };
      if (now() - b.t > 100) { vel.vx = 0; vel.vy = 0; }
      if (o.onEnd) o.onEnd(vel, e);
    }
    el.addEventListener('pointerdown', down);
    el.addEventListener('lostpointercapture', e => { if (e.pointerId === id) finish(e, !moved); });
    return {
      get dragging() { return id !== null && moved; },
      destroy() {
        el.removeEventListener('pointerdown', down);
        root.removeEventListener('pointermove', move);
        root.removeEventListener('pointerup', up);
        root.removeEventListener('pointercancel', cancel_);
      }
    };
  };

  /* ---------- แสงเรืองตามเมาส์: เขียน --lg-gx, --lg-gy, --lg-glow ครั้งเดียวต่อเฟรม ---------- */
  LG.pointerGlow = function (el) {
    const glow = LG.spring(0, 'glow', { restDelta: 0.002 });
    let px = 0, py = 0, pending = false;
    const paint = () => {
      pending = false;
      el.style.setProperty('--lg-gx', px + 'px');
      el.style.setProperty('--lg-gy', py + 'px');
    };
    const setGlow = v => el.style.setProperty('--lg-glow', v.toFixed(3));
    function moveH(e) {
      const r = el.getBoundingClientRect();
      px = Math.round(e.clientX - r.left); py = Math.round(e.clientY - r.top);
      if (!pending) { pending = true; (root.requestAnimationFrame || setTimeout)(paint); }
    }
    const enter = e => { moveH(e); LG.to(glow, 1, setGlow); };
    const leave = () => LG.to(glow, 0, setGlow);
    el.addEventListener('pointerenter', enter);
    el.addEventListener('pointermove', moveH);
    el.addEventListener('pointerleave', leave);
    return {
      destroy() {
        el.removeEventListener('pointerenter', enter);
        el.removeEventListener('pointermove', moveH);
        el.removeEventListener('pointerleave', leave);
      }
    };
  };

  LG.emit = function (name, detail) {
    if (!root.document) return;
    root.document.dispatchEvent(new CustomEvent(name, { detail }));
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = LG;
})(typeof window !== 'undefined' ? window : globalThis);
