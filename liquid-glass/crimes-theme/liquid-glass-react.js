/* v3.17.0: แสงสะท้อนตามเมาส์บนการ์ดกระจก — ส่งพิกัดเป็นตัวแปร CSS เท่านั้น ไม่แตะฟังก์ชันของโปรแกรม */
(function () {
  try {
    if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var lit = null, raf = 0, ev = null;
    function paint() {
      raf = 0;
      var el = ev && ev.target && ev.target.closest ? ev.target.closest(".card,.tile") : null;
      if (el !== lit) { if (lit) lit.classList.remove("lg-lit"); lit = el; if (el) el.classList.add("lg-lit"); }
      if (!el) return;
      var r = el.getBoundingClientRect();
      el.style.setProperty("--lg-x", (ev.clientX - r.left) + "px");
      el.style.setProperty("--lg-y", (ev.clientY - r.top) + "px");
    }
    document.addEventListener("pointermove", function (e) { ev = e; if (!raf) raf = requestAnimationFrame(paint); }, { passive: true });
    document.addEventListener("pointerleave", function () { if (lit) lit.classList.remove("lg-lit"); lit = null; });
  } catch (e) { /* เอฟเฟกต์เสริมเท่านั้น — ล้มเหลวได้โดยไม่กระทบโปรแกรม */ }
})();
