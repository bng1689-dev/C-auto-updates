/* เอนจินการหักเห: สร้าง displacement map ของกระจกขอบนูน แล้วผูก <filter> ให้แต่ละชิ้น
   - map: rounded-rect SDF → โปรไฟล์ขอบนูน (1-(1-x)^4)^(1/4) → กฎของสเนลล์ → R/G = 128 ± 127
     ภาพถูกดึง "เข้าด้านใน" เท่านั้น (พิกเซลนอกกรอบถูกสะท้อน จึงไม่ดึงออกนอก)
   - filter: feFlood 128 รองใต้ map เสมอ (ส่วนที่ map คลุมไม่ถึงจะไม่ถูกลากเฉียง)
             ขอบ = displacement คม · ด้านใน = feGaussianBlur ตัดด้วย mask
   - ใช้กับ backdrop-filter: url() ได้เฉพาะ Chromium (Safari/iOS/Firefox ไม่วาด) */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  const env = LG.env || {};
  const SVGNS = 'http://www.w3.org/2000/svg';

  /* ---------- map (ฟังก์ชันล้วน ทดสอบใน Node ได้) ---------- */
  function profile(bezel, thickness, n) {
    const step = 0.25, len = Math.max(2, Math.ceil(bezel / step) + 1);
    const tab = new Float32Array(len);
    let max = 0;
    for (let i = 0; i < len; i++) {
      const x = Math.min(1, Math.max(1e-3, (i * step) / bezel));
      const u = 1 - Math.pow(1 - x, 4);
      const f = Math.pow(u, 0.25);
      const df = Math.pow(1 - x, 3) * Math.pow(Math.max(u, 1e-9), -0.75);
      const height = thickness * f;
      const theta = Math.atan((thickness / bezel) * df);
      const thetaT = Math.asin(Math.sin(theta) / n);
      const off = height * Math.tan(theta - thetaT);
      tab[i] = off;
      if (off > max) max = off;
    }
    return { tab, step, max };
  }

  /* คืน {data: RGBA w*h*4, scale, maxDisp}; dome = เลนส์นูนทั้งชิ้น (หยดแก้ว) */
  function field(w, h, r, bezel, thickness, n, dome) {
    n = n || 1.5;
    w = Math.max(1, Math.round(w)); h = Math.max(1, Math.round(h));
    const hw = w / 2, hh = h / 2;
    const rr = Math.max(0, Math.min(r, hw, hh));
    const bz = Math.max(1, dome ? Math.min(hw, hh) : Math.min(bezel, Math.min(hw, hh)));
    const th = Math.max(1, thickness);
    const P = profile(bz, th, n);
    const scale = Math.max(1e-6, 2 * P.max);
    const data = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) {
      const py = y + 0.5 - hh, ay = Math.abs(py), sy = py < 0 ? -1 : 1;
      const qy = ay - (hh - rr);
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4;
        data[i + 2] = 128; data[i + 3] = 255;
        const px = x + 0.5 - hw, ax = Math.abs(px), sx = px < 0 ? -1 : 1;
        const qx = ax - (hw - rr);
        let d, gx, gy;
        if (qx > 0 && qy > 0) {
          const l = Math.sqrt(qx * qx + qy * qy) || 1;
          d = rr - l; gx = sx * qx / l; gy = sy * qy / l;
        } else if (qx > qy) {
          d = rr - qx; gx = sx; gy = 0;
        } else {
          d = rr - qy; gx = 0; gy = sy;
        }
        if (d < 0 || d >= bz) { data[i] = 128; data[i + 1] = 128; continue; }
        const k = Math.min(P.tab.length - 1, Math.round(d / P.step));
        const off = P.tab[k];
        /* ทิศเข้าด้านใน = -gradient; C = 0.5 + disp/scale */
        data[i] = Math.round(128 + 255 * (-gx * off) / scale);
        data[i + 1] = Math.round(128 + 255 * (-gy * off) / scale);
      }
    }
    return { data, scale, maxDisp: P.max, w, h };
  }

  /* ---------- ส่วนที่ใช้ DOM ---------- */
  const cache = new Map();
  function canvasURL(w, h, paint) {
    const c = root.document.createElement('canvas');
    c.width = w; c.height = h;
    paint(c.getContext('2d'));
    return c.toDataURL('image/png');
  }
  function buildMap(w, h, r, bezel, thickness, dome) {
    const key = [w, h, r, bezel, thickness, dome ? 1 : 0].join('|');
    let hit = cache.get(key);
    if (hit) return hit;
    const f = field(w, h, r, bezel, thickness, 1.5, dome);
    const href = canvasURL(f.w, f.h, ctx => ctx.putImageData(new ImageData(f.data, f.w, f.h), 0, 0));
    hit = { href, scale: f.scale };
    cache.set(key, hit);
    if (cache.size > 80) cache.delete(cache.keys().next().value);
    return hit;
  }
  function buildMask(w, h, r, inset, soft) {
    const key = ['m', w, h, r, inset, soft].join('|');
    let hit = cache.get(key);
    if (hit) return hit;
    hit = canvasURL(w, h, ctx => {
      ctx.filter = 'blur(' + soft + 'px)';
      ctx.fillStyle = '#fff';
      ctx.beginPath();
      const ww = Math.max(1, w - inset * 2), hh = Math.max(1, h - inset * 2);
      const rr = Math.max(0, Math.min(r - inset, ww / 2, hh / 2));
      if (ctx.roundRect) ctx.roundRect(inset, inset, ww, hh, rr); else ctx.rect(inset, inset, ww, hh);
      ctx.fill();
    });
    cache.set(key, hit);
    return hit;
  }

  let defs = null, seq = 0;
  function ensureDefs() {
    if (defs) return defs;
    defs = root.document.createElementNS(SVGNS, 'svg');
    defs.id = 'lg-defs';
    defs.setAttribute('aria-hidden', 'true');
    defs.setAttribute('focusable', 'false');
    defs.setAttribute('width', '0');
    defs.setAttribute('height', '0');
    defs.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden;pointer-events:none';
    root.document.body.appendChild(defs);
    return defs;
  }
  function node(tag, attrs, parent) {
    const e = root.document.createElementNS(SVGNS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function radiusOf(el, w, h) {
    const raw = root.getComputedStyle(el).borderTopLeftRadius || '0';
    /* 50% ต้องคิดจากขนาดจริง ไม่ใช่ 50px */
    const first = raw.split(' ')[0];
    const v = first.endsWith('%') ? (parseFloat(first) / 100) * Math.min(w, h) : parseFloat(first) || 0;
    return Math.min(v, w / 2, h / 2);
  }

  const handles = new Set();
  const R = LG.refraction = {
    handles,
    field,
    buildMap,
    supported: false,
    enabled: false
  };

  function capable() {
    const cs = root.CSS && CSS.supports;
    const bf = cs && (CSS.supports('backdrop-filter', 'blur(1px)') || CSS.supports('-webkit-backdrop-filter', 'blur(1px)'));
    return !!(env.chromium && bf && env.forcedTier !== 0 && env.forcedTier !== 1) || env.forcedTier === 2;
  }

  class Handle {
    constructor(el, opts) {
      this.el = el;
      this.o = Object.assign({
        bezel: 18, thickness: 40, blur: 20, aberration: 0, target: 'before',
        dome: false, hover: false, rest: 1, hoverStrength: 1
      }, opts || {});
      if (this.o.hover && !('rest' in (opts || {}))) this.o.rest = 0.55;
      this.id = 'lg-f-' + (++seq);
      this.filter = null;
      this.disp = [];
      this.base = 1;
      this.size = '';
      this.hovered = false;
      this.strength = LG.spring(this.o.rest, 'lens', { restDelta: 0.002 });
      this.goal = this.o.rest;
      this.timer = 0;
      this._render = v => this.paint(v);
      if (this.o.hover) this.bindHover();
      if (root.ResizeObserver) {
        this.ro = new ResizeObserver(() => this.onResize());
        this.ro.observe(el, { box: 'border-box' });
      }
      handles.add(this);
      if (R.enabled) this.build();
    }
    get active() { return R.enabled && !!this.filter; }
    bindHover() {
      const on = () => { this.hovered = true; this.setStrength(this.o.hoverStrength); };
      const off = () => { this.hovered = false; this.setStrength(this.o.rest); };
      this._hv = { on, off };
      if (env.finePointer) {
        this.el.addEventListener('pointerenter', on);
        this.el.addEventListener('pointerleave', off);
      }
      this.el.addEventListener('focusin', e => { if (e.target.matches && e.target.matches(':focus-visible')) on(); });
      this.el.addEventListener('focusout', () => { if (!this.el.matches(':hover')) off(); });
    }
    measure() {
      return { w: this.el.offsetWidth, h: this.el.offsetHeight };
    }
    build() {
      if (!R.enabled) return;
      const { w, h } = this.measure();
      if (w < 4 || h < 4) return;
      const o = this.o;
      const r = o.radius != null ? o.radius : radiusOf(this.el, w, h);
      const bezel = Math.max(2, Math.min(o.bezel, Math.min(w, h) * 0.42));
      const map = buildMap(w, h, Math.round(r), Math.round(bezel), o.thickness, o.dome);
      this.base = map.scale;
      this.size = w + 'x' + h;
      const d = ensureDefs();
      const f = node('filter', {
        id: this.id, filterUnits: 'userSpaceOnUse', primitiveUnits: 'userSpaceOnUse',
        x: 0, y: 0, width: w + 2, height: h + 2, 'color-interpolation-filters': 'sRGB'
      });
      node('feFlood', { 'flood-color': 'rgb(128,128,128)', 'flood-opacity': 1, result: 'n' }, f);
      const im = node('feImage', { x: 0, y: 0, width: w, height: h, preserveAspectRatio: 'none', result: 'm0' }, f);
      im.setAttribute('href', map.href);
      node('feComposite', { in: 'm0', in2: 'n', operator: 'over', result: 'map' }, f);
      this.disp = [];
      const ab = Math.max(0, Math.min(1, o.aberration || 0));
      if (ab > 0) {
        const spread = 0.18 * ab;
        const chans = [['R', 1 + spread, '1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0'],
          ['G', 1, '0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0'],
          ['B', 1 - spread, '0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0']];
        for (const [c, mul, m] of chans) {
          const dm = node('feDisplacementMap', { in: 'SourceGraphic', in2: 'map', scale: 0, xChannelSelector: 'R', yChannelSelector: 'G', result: 'd' + c }, f);
          this.disp.push([dm, mul]);
          node('feColorMatrix', { in: 'd' + c, type: 'matrix', values: m, result: 'c' + c }, f);
        }
        node('feBlend', { in: 'cR', in2: 'cG', mode: 'screen', result: 'cRG' }, f);
        node('feBlend', { in: 'cRG', in2: 'cB', mode: 'screen', result: 'disp' }, f);
      } else {
        const dm = node('feDisplacementMap', { in: 'SourceGraphic', in2: 'map', scale: 0, xChannelSelector: 'R', yChannelSelector: 'G', result: 'disp' }, f);
        this.disp.push([dm, 1]);
      }
      if (o.blur > 0 && !o.dome) {
        const inset = Math.round(bezel * 0.85);
        const mk = node('feImage', { x: 0, y: 0, width: w, height: h, preserveAspectRatio: 'none', result: 'mask' }, f);
        mk.setAttribute('href', buildMask(w, h, Math.round(r), inset, Math.max(2, Math.round(bezel * 0.3))));
        node('feGaussianBlur', { in: 'SourceGraphic', stdDeviation: o.blur, edgeMode: 'duplicate', result: 'b' }, f);
        node('feComposite', { in: 'b', in2: 'mask', operator: 'in', result: 'inner' }, f);
        const mg = node('feMerge', {}, f);
        node('feMergeNode', { in: 'disp' }, mg);
        node('feMergeNode', { in: 'inner' }, mg);
      }
      if (this.filter) this.filter.replaceWith(f); else d.appendChild(f);
      this.filter = f;
      this.el.style.setProperty('--lg-filter', 'url(#' + this.id + ')');
      this.paint(this.strength.value);
    }
    paint(k) {
      for (const [dm, mul] of this.disp) dm.setAttribute('scale', (this.base * k * mul).toFixed(2));
      const on = R.enabled && this.filter && (this.o.target === 'before' || k > 0.004);
      this.el.classList.toggle('is-refracting', !!on);
    }
    setStrength(k, instant) {
      this.goal = k;
      if (instant) { this.strength.jump(k); this.paint(k); return; }
      LG.to(this.strength, k, this._render);
    }
    update(opts) {
      Object.assign(this.o, opts || {});
      if (opts && 'rest' in opts && !this.hovered) this.setStrength(this.o.rest);
      this.build();
    }
    onResize() {
      if (!R.enabled) return;
      const { w, h } = this.measure();
      if (w + 'x' + h === this.size || w < 4 || h < 4) return;
      clearTimeout(this.timer);
      /* ยังไม่มีฟิลเตอร์ (เช่น ซ่อนอยู่หรือกว้าง 0 ตอนเริ่ม) หรือเป็นหยดแก้วที่ขยับขนาด: สร้างใหม่โดยไม่ลดความแรง */
      if (!this.filter || this.o.target === 'self') {
        this.timer = setTimeout(() => this.build(), this.filter ? 140 : 0);
        return;
      }
      /* ระหว่างเปลี่ยนขนาด ลดความแรงลง แล้วสร้าง map ใหม่เมื่อนิ่ง ("ก่อตัว" กลับ) */
      const goal = this.goal;
      LG.to(this.strength, 0, this._render);
      this.goal = goal;
      this.timer = setTimeout(() => { this.build(); this.setStrength(this.goal); }, 140);
    }
    disable() {
      clearTimeout(this.timer);
      if (this.filter) { this.filter.remove(); this.filter = null; }
      this.el.classList.remove('is-refracting');
      this.el.style.removeProperty('--lg-filter');
    }
    release() {
      this.disable();
      if (this.ro) this.ro.disconnect();
      if (this._hv) {
        this.el.removeEventListener('pointerenter', this._hv.on);
        this.el.removeEventListener('pointerleave', this._hv.off);
      }
      handles.delete(this);
    }
  }

  let liveDrop = null;
  R.attach = function (el, opts) {
    if (el._lgHandle) { el._lgHandle.update(opts); return el._lgHandle; }
    const h = new Handle(el, opts);
    el._lgHandle = h;
    return h;
  };
  /* หยดแก้ว: ชิ้นเล็กที่หักเหเฉพาะตอนกด/ลาก ทีละชิ้น
     handle.press() → ความแรง 1 · handle.lift() → 0 */
  R.droplet = function (el, opts) {
    const h = R.attach(el, Object.assign({ target: 'self', dome: true, blur: 0, rest: 0, thickness: 24 }, opts || {}));
    h.press = function () {
      if (liveDrop && liveDrop !== h) liveDrop.lift();
      liveDrop = h;
      h.setStrength(1);
    };
    h.lift = function () {
      if (liveDrop === h) liveDrop = null;
      h.setStrength(0);
    };
    return h;
  };
  R.scan = function (scope) {
    const out = [];
    (scope || root.document).querySelectorAll('[data-lg-refract]').forEach(el => {
      const bz = parseFloat(el.getAttribute('data-lg-bezel'));
      out.push(R.attach(el, Object.assign({ hover: true }, isNaN(bz) ? {} : { bezel: bz })));
    });
    return out;
  };
  R.setEnabled = function (on) {
    on = !!on && R.supported;
    if (on === R.enabled) return;
    R.enabled = on;
    handles.forEach(h => (on ? h.build() : h.disable()));
  };
  R.init = function () {
    R.supported = capable();
    return R.supported;
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = R;
})(typeof window !== 'undefined' ? window : globalThis);
