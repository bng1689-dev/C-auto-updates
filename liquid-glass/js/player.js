/* การ์ดเครื่องเล่นเพลง: จำลองการเล่น (ไม่มีเสียง) — เวลาเดินจากนาฬิกาจริง ไม่ขึ้นกับ frame rate */
(function (root) {
  'use strict';
  const LG = root.LG = root.LG || {};
  const doc = root.document;

  function init(scope) {
    const card = scope.querySelector('[data-lg-player]');
    if (!card || !LG.data) return;
    const tracks = LG.data.tracks;
    const q = s => card.querySelector(s);
    const els = {
      cover: q('[data-lg-player-cover]'), title: q('[data-lg-player-title]'), artist: q('[data-lg-player-artist]'),
      elapsed: q('[data-lg-player-time="elapsed"]'), total: q('[data-lg-player-time="total"]'),
      toggle: q('[data-lg-player-act="toggle"]'), mute: q('[data-lg-player-act="mute"]'),
      seek: q('input[name="player-seek"]'), vol: q('input[name="player-volume"]'),
      status: q('[data-lg-player-status]'), viz: q('[data-lg-mount="player:viz"]')
    };
    const fmt = LG.fmt.time;
    const st = { index: 0, time: 0, playing: false, muted: false, startAt: 0, startTime: 0 };
    const now = () => (root.performance ? performance.now() : Date.now()) / 1000;

    /* visualizer: แท่ง 28 แท่ง ขยับด้วย transform เท่านั้น */
    const BARS = 28, bars = [];
    if (els.viz) {
      for (let i = 0; i < BARS; i++) { const b = doc.createElement('span'); b.className = 'lgp-viz__bar'; els.viz.appendChild(b); bars.push(b); }
    }
    /* วาด visualizer เฉพาะตอนการ์ดอยู่บนจอ */
    let vizVisible = true;
    if (root.IntersectionObserver && els.viz) new IntersectionObserver(en => { vizVisible = en[0].isIntersecting; }).observe(els.viz);
    const rest = i => 0.18 + 0.14 * Math.abs(Math.sin(i * 1.7));
    function drawViz(t) {
      const vol = st.muted ? 0 : (els.vol ? Number(els.vol.value) / 100 : 0.7);
      bars.forEach((b, i) => {
        let v = rest(i);
        if (st.playing && !LG.env.reducedMotion) {
          const a = Math.sin(t * (2.1 + (i % 5) * 0.37) + i * 0.9) * 0.5 + 0.5;
          const c = Math.sin(t * 5.3 + i * 0.45) * 0.5 + 0.5;
          v = 0.15 + (0.25 + 0.6 * vol) * (0.55 * a + 0.45 * c) * (1 - Math.abs(i - BARS / 2) / (BARS * 0.9));
        }
        b.style.transform = 'scaleY(' + v.toFixed(3) + ')';
      });
    }

    const track = () => tracks[st.index];
    function paintTime() {
      const d = track().duration;
      if (els.elapsed) els.elapsed.textContent = fmt(st.time);
      if (els.total) els.total.textContent = fmt(d);
      if (els.seek && !els.seek.matches(':active')) {
        els.seek.max = String(d);
        if (LG.controls) LG.controls.setValue(els.seek, Math.floor(st.time)); else els.seek.value = Math.floor(st.time);
      }
      if (els.seek) els.seek.setAttribute('aria-valuetext', fmt(st.time) + ' จาก ' + fmt(d));
    }
    function paintTrack() {
      const t = track();
      if (els.title) els.title.textContent = t.title;
      if (els.artist) els.artist.textContent = t.artist;
      if (els.cover) { els.cover.style.setProperty('--h1', t.hue[0]); els.cover.style.setProperty('--h2', t.hue[1]); }
      if (els.seek) {
        els.seek.max = String(t.duration);
        if (LG.controls) LG.controls.setValue(els.seek, 0); else els.seek.value = 0;
      }
      paintTime();
    }
    const iconSpring = LG.spring(1, 'release', { restDelta: 0.001 });
    function paintToggle() {
      const b = els.toggle; if (!b) return;
      b.setAttribute('aria-label', st.playing ? 'หยุดชั่วคราว' : 'เล่น');
      const use = b.querySelector('use');
      if (use) use.setAttribute('href', st.playing ? '#i-pause' : '#i-play');
      const svg = b.querySelector('svg');
      iconSpring.jump(0.6);
      LG.to(iconSpring, 1, v => { if (svg) svg.style.transform = 'scale(' + v.toFixed(3) + ')'; });
    }
    function announce(text) { if (els.status) els.status.textContent = text; }
    function emit() { LG.emit('lg:player', { playing: st.playing, index: st.index, time: st.time, duration: track().duration }); }

    let job = null, lastWhole = -1;
    function loop() {
      if (!st.playing) { job = null; return false; }
      const t = now();
      st.time = st.startTime + (t - st.startAt);
      if (st.time >= track().duration) { next(true); return !!st.playing; }
      if (Math.floor(st.time) !== lastWhole) { lastWhole = Math.floor(st.time); paintTime(); }
      if (vizVisible) drawViz(t);
      return true;
    }
    function play() {
      if (st.playing) return;
      st.playing = true; st.startAt = now(); st.startTime = st.time;
      card.classList.add('lgp-card--playing');
      paintToggle(); announce('กำลังเล่น: ' + track().title); emit();
      if (!job) { job = loop; LG.ticker.add(job); }
    }
    function pause() {
      if (!st.playing) return;
      st.time = st.startTime + (now() - st.startAt);
      st.playing = false;
      card.classList.remove('lgp-card--playing');
      paintToggle(); paintTime(); drawViz(0); announce('หยุดชั่วคราว'); emit();
    }
    function seek(s) {
      st.time = Math.max(0, Math.min(track().duration, s));
      st.startTime = st.time; st.startAt = now();
      paintTime(); emit();
    }
    function load(i, keepPlaying) {
      st.index = (i + tracks.length) % tracks.length;
      st.time = 0; st.startTime = 0; st.startAt = now(); lastWhole = -1;
      paintTrack();
      announce((keepPlaying ? 'กำลังเล่น: ' : 'เพลง: ') + track().title + ' โดย ' + track().artist);
      emit();
    }
    function next(auto) { const was = st.playing; load(st.index + 1, was); if (!was && !auto) drawViz(0); }
    function prev() {
      if (st.time > 3) { seek(0); return; }
      load(st.index - 1, st.playing);
    }
    function setMuted(m) {
      st.muted = m;
      if (els.mute) {
        els.mute.setAttribute('aria-pressed', String(m));
        const use = els.mute.querySelector('use');
        const v = els.vol ? Number(els.vol.value) : 70;
        if (use) use.setAttribute('href', m || v === 0 ? '#i-mute' : '#i-vol');
      }
      if (!st.playing) drawViz(0);
    }

    card.addEventListener('click', e => {
      const b = e.target.closest('[data-lg-player-act]');
      if (!b) return;
      const act = b.getAttribute('data-lg-player-act');
      if (act === 'toggle') { if (st.playing) pause(); else play(); }
      else if (act === 'next') next(false);
      else if (act === 'prev') prev();
      else if (act === 'mute') setMuted(!st.muted);
    });
    doc.addEventListener('lg:change', e => {
      const d = e.detail || {};
      if (d.name === 'player-seek') seek(Number(d.value));
      else if (d.name === 'player-volume') {
        if (els.vol) els.vol.setAttribute('aria-valuetext', d.value + '%');
        if (st.muted && d.value > 0) setMuted(false); else setMuted(st.muted);
      }
    });
    doc.addEventListener('visibilitychange', () => { if (!doc.hidden && st.playing && !job) { job = loop; LG.ticker.add(job); } });

    paintTrack();
    drawViz(0);

    LG.player = { play, pause, toggle: () => (st.playing ? pause() : play()), next: () => next(false), prev, seek, state: () => Object.assign({}, st) };
  }

  LG.modules.push({ name: 'player', init });
})(window);
