#!/usr/bin/env python3
"""v3.17.2 — เหตุผลการค้นเหลือคำเดียว "ค้น" · ความเร็วเหลือ ช้ามาก/ช้า/ปกติ · จำกัด 70 รายชื่อต่อ 9 นาที แล้วพัก 2–3 นาที

เจ้าของสั่ง: "ปรับแก้ตัวเลือก การกรอกเหตุผลค้นหา ให้เหลือแค่คำเดียวคือคำว่า ค้น และปรับแก้ความเร็ว ให้เหลือแค่ช้ามาก ช้า
และปกติเท่านั้น ใน 9 นาที ต้องค้นหาไม่เกิน 70 รายชื่อเท่านั้น หากครบ 70 รายชื่อใน 9 นาทีแล้ว ให้พัก 2-3 นาที
แล้วจึงเริ่มทำต่อวนลูปเหมือนเดิมซ้ำๆจนครบ"
"""
import os
import re
import shutil
import tempfile
import types
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3172_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "uploads")
from _app import APP  # noqa: E402

from backend import server  # noqa: E402
import engine  # noqa: E402
import worker  # noqa: E402

PASS = FAIL = 0
W = type(server.manager)


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def test_reason():
    print("เหตุผลการค้น")
    check("ค่าเริ่มต้นมีคำเดียว: ค้น", engine.get_search_reasons() == ["ค้น"] and engine.SEARCH_REASON_TEXT == "ค้น")
    engine.set_search_reasons(["ตรวจประวัติ", "เช็คคดี"])
    check("ค่าที่เคยบันทึกไว้ไม่ใช้แล้ว (ยังเป็น ค้น)", engine.get_search_reasons() == ["ค้น"])
    check("สุ่มเหตุผลได้แต่ ค้น", all(engine.pick_search_reason() == "ค้น" for _ in range(20)))
    src = (APP / "backend" / "engine.py").read_text(encoding="utf-8")
    check("ป๊อบอัพเหตุผลพิมพ์ ค้น เสมอ ไม่ใช้ค่าที่ส่งมา", "reason_text = SEARCH_REASON_TEXT" in src
          and "reason_text = reason if reason" not in src)


def test_speed():
    print("ความเร็ว")
    check("เหลือ 3 ระดับ: ช้ามาก / ช้า / ปกติ",
          engine.SPEED_LABELS == {1: "ช้ามาก", 2: "ช้า", 3: "ปกติ"} and set(engine.SPEED_FACTORS) == {1, 2, 3})
    check("ค่าเดิม 4–5 (เร็ว) ลดเป็น 3 (ปกติ) · ค่าเสียเป็นค่าเริ่มต้น",
          engine.clamp_speed(5) == 3 and engine.clamp_speed(4) == 3 and engine.clamp_speed(0) == 1
          and engine.clamp_speed("x") == engine.DEFAULT_SPEED)
    engine.set_speed(5)
    check("ตั้ง 5 → ใช้ระดับ ปกติ", engine.get_speed()["speed"] == 3 and engine.get_speed()["speed_label"] == "ปกติ")
    engine.set_speed(engine.DEFAULT_SPEED)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t


def fake(clock, stop=False):
    o = types.SimpleNamespace(BATCH_LIMIT=W.BATCH_LIMIT, BATCH_WINDOW=W.BATCH_WINDOW, BATCH_REST=W.BATCH_REST,
                              _search_times=[], message="", logs=[], sleeps=[], attempts=[])
    o._log = lambda m: o.logs.append(m)
    o._batch_limit = lambda: o.BATCH_LIMIT     # v3.17.6: โควตาที่ใช้จริง (โหมดผ่อนความเร็วทดสอบแยกใน test_v3176)

    def sleep(sec):
        o.sleeps.append(sec)
        clock.t += sec
        return not stop
    o._sleep_interruptible = sleep
    return o


def run(o, clock, steps):
    """steps = รายการเวลาที่ใช้ค้นแต่ละเลข (วินาที) · จดเวลาที่ค้นจริงทุกครั้ง"""
    ok = True
    for step in steps:
        if W._throttle_batch(o):
            o.attempts.append(clock.t)
        else:
            ok = False
        clock.t += step
    return ok


def max_in_window(times, win=540):
    best, j = 0, 0
    for i, t in enumerate(times):
        while times[j] <= t - win:
            j += 1
        best = max(best, i - j + 1)
    return best


def test_throttle():
    print("จำกัด 70 รายชื่อต่อ 9 นาที")
    check("ค่าคงที่ 70 รายชื่อ · 9 นาที · พัก 2–3 นาที",
          W.BATCH_LIMIT == 70 and W.BATCH_WINDOW == 540 and W.BATCH_REST == (120, 180))
    real = worker.time
    clock = Clock()
    worker.time = types.SimpleNamespace(time=clock.time, sleep=lambda s: None)
    try:
        o = fake(clock)
        run(o, clock, [2.0] * 70)                # 70 รายชื่อใน 140 วินาที
        check("70 รายชื่อแรกไม่พัก", o.sleeps == [] and len(o._search_times) == 70)
        run(o, clock, [2.0])
        check("รายชื่อที่ 71 เร็วกว่า 9 นาที → พักจนเลขแรกพ้น 9 นาที (ยาวกว่า 2–3 นาที)",
              len(o.sleeps) == 1 and abs(o.sleeps[0] - 400) < 1e-6, o.sleeps)
        check("แจ้งว่ากำลังพักกี่นาที แล้วล้างข้อความพักเมื่อพักจบ",
              any("ครบ 70" in m and "พัก 6.7 นาที" in m for m in o.logs) and "กำลังพัก" not in o.message, (o.message, o.logs[-2:]))

        o = fake(clock)
        run(o, clock, [7.5] * 70 + [1.0])        # 70 รายชื่อใน 525 วินาที แล้วรายชื่อที่ 71
        check("ครบ 70 ใกล้ 9 นาที → พัก 2–3 นาที", len(o.sleeps) == 1 and 120 <= o.sleeps[0] <= 180, o.sleeps)

        o = fake(clock)
        run(o, clock, [8.0] * 69 + [1.0] * 5)    # 69 รายชื่อใน 552 วินาที — เลย 9 นาทีก่อนครบ 70
        check("ค้นช้าเกือบ 9 นาทีแล้วเร่ง → ยังนับรายชื่อใน 9 นาทีล่าสุด ไม่รีเซ็ตทิ้ง (ไม่เกิน 70)",
              max_in_window(o.attempts) <= 70 and len(o.attempts) == 74, (max_in_window(o.attempts), o.sleeps))

        # รีวิว PR #52: จังหวะเปลี่ยน (ช้าตอนต้น เร็วตอนท้าย แล้วเร็วต่อ) — ทุกช่วง 9 นาทีต้องไม่เกิน 70
        o = fake(clock)
        steps = [9.0] * 10 + [0.5] * 59 + [0.5] * 150 + [20.0] * 30 + [0.3] * 200
        run(o, clock, steps)
        check("จังหวะผสม: ทุกช่วง 9 นาทีมีไม่เกิน 70 รายชื่อ", max_in_window(o.attempts) <= 70,
              max_in_window(o.attempts))
        check("จังหวะผสม: ค้นครบทุกเลข (วนจนครบ)", len(o.attempts) == len(steps), len(o.attempts))
        check("ทุกครั้งที่พัก พักอย่างน้อย 2 นาที", all(s >= 120 for s in o.sleeps) and len(o.sleeps) >= 3, o.sleeps)

        o = fake(clock)
        run(o, clock, [1.0] * 210)               # ค้น 210 รายชื่อเร็ว ๆ
        check("วนลูปจนครบ: 210 รายชื่อ ค้นครบ และทุกช่วง 9 นาทีไม่เกิน 70",
              len(o.attempts) == 210 and max_in_window(o.attempts) <= 70, (len(o.attempts), o.sleeps))

        o = fake(clock, stop=True)
        run(o, clock, [1.0] * 70)
        check("กดหยุดระหว่างพัก → คืน False (หยุดรอบ)", W._throttle_batch(o) is False)
    finally:
        worker.time = real
    src = (APP / "backend" / "worker.py").read_text(encoding="utf-8")
    i, j = src.index("if not self._throttle_batch():"), src.index("cases = engine.search_one_id(")
    # v3.17.5: ระหว่างนับโควตากับการค้นมีการตรวจรอบ 50 นาที (พักรอบ/เข้าสู่ระบบใหม่ ไม่ได้ค้น) —
    # ยังต้องเป็นจุดค้นจุดเดียวหลังนับโควตา และอยู่ในฟังก์ชันเดียวกัน ไม่มีทางค้นข้ามการนับ
    gap = src[i:j]
    check("ตรวจโควตาก่อนค้นทุกเลข (รวมรอบลองใหม่)",
          0 < j - i < 1200 and "search_one_id" not in gap and "\n    def " not in gap
          and src.count("engine.search_one_id(") == 1, f"gap={j - i}")


def test_frontend():
    print("หน้าจอ")
    html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
    sel = html[html.index('<select id="cfgReason"'):]
    sel = sel[:sel.index("</select>")]
    check("ช่อง ② เหตุผลการค้นมีตัวเลือกเดียว: ค้น (เลือกไว้แล้ว)",
          re.findall(r'<option value="([^"]*)"', sel) == ["ค้น"] and "selected" in sel)
    for sid in ("cfgSpeed", "setSpeed"):
        sp = html[html.index(f'<select id="{sid}"'):]
        sp = sp[:sp.index("</select>")]
        vals = [v for v in re.findall(r'<option value="([^"]*)"', sp) if v]
        check(f"{sid}: เหลือ 1–3 (ช้ามาก/ช้า/ปกติ)", vals == ["1", "2", "3"] and "ช้ามาก" in sp
              and "เร็วสุด" not in sp and "· เร็ว<" not in sp, vals)
    check("ไม่มีช่องตั้งข้อความเหตุผลหลายข้อความแล้ว", 'id="setReasons"' not in html)
    check("ล้างหน้าหลังเริ่มรอบ → เหตุผลกลับเป็น ค้น", 'cr.value = "ค้น"' in html)
    check("ขอบการ์ดเรืองแสงตามเมาส์ (ปิดเองเมื่อลดภาพเคลื่อนไหว/จอสัมผัส)",
          ".gb-ring" in html and "conic-gradient" in html and '"pointermove"' in html
          and 'matchMedia("(prefers-reduced-motion:reduce)")' in html)
    th = html[html.index('<style id="theme-aether-glass">'):]
    th = th[:th.index("</style>")]
    check("ธีม Aether: ต่อท้ายก่อน </head> · พื้น #05080f + Aurora · กระจก blur 22px · ปุ่ม/ช่องกรอก/KPI/เมนู",
          html.index('<style id="theme-aether-glass">') < html.index("</head>")
          and "#05080f" in th and "rgba(16,185,129" in th and "rgba(245,184,46" in th and "background-attachment:fixed" in th
          and "rgba(11,16,28,.64)" in th and "blur(22px) saturate(145%)" in th and "rgba(57,255,136,.32)" in th
          and "linear-gradient(135deg,#39ff88,#10b981)" in th and "#031512" in th and "rgba(6,10,18,.72)" in th
          and "#f8fafc" in th and "tabular-nums" in th and ".nav-item.active .ic{color:#39ff88" in th)
    check("Scroll Reveal: ปิด animation เดิม · สถานะเริ่ม/แสดงผล · ลดภาพเคลื่อนไหว",
          ".view:not(.hidden) > *{animation:none!important}" in th and "translateY(24px)" in th
          and ".is-revealed{opacity:1;transform:translateY(0)}" in th and "prefers-reduced-motion:reduce" in th)
    sr = html[html.index('<script id="scroll-reveal-init">'):]
    sr = sr[:sr.index("</script>")]
    check("สคริปต์ Reveal: IntersectionObserver 0.08 · unobserve · stagger 80ms สูงสุด 320ms · MutationObserver · คลิกเมนู",
          "threshold: 0.08" in sr and "obs.unobserve(entry.target)" in sr and "* 80, 320" in sr
          and "MutationObserver" in sr and '".nav-item"' in sr and html.index('<script id="scroll-reveal-init">') < html.index("</body>"))
    check("รีวิว: เนื้อหาที่วาดใหม่ในการ์ดที่เผยแล้วไม่กระพริบ · ล้าง delay หลังเผย · คืนการยกการ์ดตอน hover",
          'parentElement.closest("[data-scroll-reveal]")' in sr and 'el.style.transitionDelay = ""' in sr
          and ".tile[data-scroll-reveal].is-revealed:hover{transform:translateY(-3px)}" in th)
    # v3.17.5: โทนสีตามโลโก้ AUTO SYSTEM+ — เขียวนีออน → มรกต → ทอง (แทน Teal→Emerald→Violet เดิม)
    check("โทนสีหลักทั้งระบบ (--grad/--acc · checkbox · ลิงก์) เป็น เขียวนีออน→มรกต→ทอง ตามโลโก้",
          "--grad:linear-gradient(135deg,#39ff88,#34d399 52%,#f5b82e)" in th
          and "accent-color:#39ff88" in th and ".link{color:#39ff88}" in th
          and not any(c in html for c in ("#2dd4bf", "#8b5cf6", "#ff2d95", "#00e5ff", "#8a2be2"))
          and 'src="/static/brand-logo.webp"' in html)
    check("กราฟ drawBars ใช้โทน #39ff88 → #34d399 → #f5b82e",
          'grad.addColorStop(0,"#39ff88"); grad.addColorStop(.55,"#34d399"); grad.addColorStop(1,"#f5b82e");' in html)


def test_unfinished():
    print("โหลดงานที่ยังไม่เสร็จ + ทำต่อจากไฟล์ที่โหลด")
    import openpyxl
    from urllib.parse import quote, unquote
    su = server._strip_unfinished
    check("ตัดคำท้าย _ยังไม่เสร็จ ออกตอนอัปโหลดคืน",
          su("งาน_ยังไม่เสร็จ.xlsx") == "งาน.xlsx" and su("งาน_ยังไม่เสร็จ (1).xlsx") == "งาน.xlsx"
          and su("งาน ยังไม่เสร็จ.xlsx") == "งาน.xlsx")
    check("ชื่อปกติ/ชื่อที่มีแต่คำนี้/ไม่มีตัวคั่น ไม่ถูกแตะ", su("งาน.xlsx") == "งาน.xlsx"
          and su("ยังไม่เสร็จ.xlsx") == "ยังไม่เสร็จ.xlsx" and su("รายชื่อที่ยังไม่เสร็จ.xlsx") == "รายชื่อที่ยังไม่เสร็จ.xlsx")
    src = (APP / "backend" / "worker.py").read_text(encoding="utf-8")
    check("ระหว่างพักกด หยุด ได้ · บันทึกไฟล์ได้ระหว่างพัก",
          "self._sleep_interruptible(rest)" in src and "_service_save" in src)
    check("หน้าจอบอกว่าพักกี่นาที (นับถอยหลัง) และล้างข้อความเมื่อพักจบ",
          "พัก {mins:.1f} นาที" in src and "เหลืออีก {m}:{sec:02d} นาที" in src and "self.message = prev if prev" in src and "_rest_until" in src)
    html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
    check("กดหยุดแล้วยังมีปุ่มโหลดไฟล์ที่ทำถึงปัจจุบัน",
          '["stopped","done","error","idle"].includes(s.state) && s.current_path' in html)

    server.app.config["TESTING"] = True
    c = server.app.test_client()
    r = c.post("/api/setup", json={"username": "admin1", "password": "secret9", "password2": "secret9",
                                   "display_name": "แอดมิน"})
    check("ตั้งเครื่อง", r.status_code == 200, r.get_data(as_text=True)[:200])

    def mk(name, results):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.cell(row=1, column=2, value="เลขบัตร")
        for i, res in enumerate(results):
            ws.cell(row=2 + i, column=2, value=str(1100000000000 + i * 7))
            if res:
                ws.cell(row=2 + i, column=6, value=res)
        fp = TEST_DATA / name
        wb.save(fp)
        return fp

    def up(fp, name):
        with open(fp, "rb") as fh:
            r = c.post("/api/upload", data={"file": (fh, name)}, content_type="multipart/form-data")
        return r.status_code, r.get_json() or {}

    def dl_name(path):
        r = c.get("/api/download?path=" + quote(path))
        cd = r.headers.get("Content-Disposition", "")
        m = re.search(r"filename\*=UTF-8''([^;]+)", cd)
        return r.status_code, unquote(m.group(1)) if m else cd

    st, j = up(mk("งาน.xlsx", [" - ", "", "", " - "]), "งาน.xlsx")
    check("อัปโหลดงาน 4 แถว", st == 200, str(j)[:200])
    path = (j.get("job") or {}).get("path", "")
    code, nm = dl_name(path)
    check("โหลดกลางทาง → ชื่อลงท้าย _ยังไม่เสร็จ (ไม่ใส่ตัวเลข)",
          code == 200 and nm.endswith("_ยังไม่เสร็จ.xlsx") and "ชื่อ)" not in nm, f"{code} {nm}")

    st, j2 = up(mk("งาน_ยังไม่เสร็จ.xlsx", [" - ", " - ", "", ""]), "งาน_ยังไม่เสร็จ.xlsx")
    p2 = (j2.get("job") or {}).get("path", "")
    check("อัปโหลดไฟล์ _ยังไม่เสร็จ คืน → เก็บเป็นชื่อเดิม (ทำต่อไฟล์เดิม)",
          st == 200 and Path(p2).name == "งาน.xlsx", f"{st} {p2}")
    pr = engine.scan_progress(p2, "B", engine.RESULT_COL)
    check("แถวที่ค้นแล้วไม่ค้นซ้ำ (เหลือ 2 แถว)", pr.get("pending") == 2, str(pr))

    st, j4 = up(mk("งาน_ยังไม่เสร็จ (1).xlsx", [" - ", "", "", ""]), "งาน_ยังไม่เสร็จ (1).xlsx")
    check("ไฟล์เก่าที่ผลน้อยกว่าในเครื่อง → ไม่เขียนทับ (409)", st == 409 and "ไม่เขียนทับ" in j4.get("error", ""), str(j4))
    check("ไฟล์ในเครื่องยังอยู่ครบ", engine.scan_progress(p2, "B", engine.RESULT_COL).get("ok") == 2)
    orig = W.is_busy
    W.is_busy = lambda self: True
    try:
        st, j5 = up(mk("งาน_ยังไม่เสร็จ.xlsx", [" - ", " - ", " - ", ""]), "งาน_ยังไม่เสร็จ.xlsx")
    finally:
        W.is_busy = orig
    check("ระหว่างกำลังค้นไฟล์นั้น → ไม่รับไฟล์คืน (409)", st == 409 and "หยุด" in j5.get("error", ""), str(j5))
    check("ไม่มีไฟล์ชั่วคราวค้าง", not list(Path(p2).parent.glob(".upload_*")))

    st, j3 = up(mk("เสร็จ.xlsx", [" - ", " - "]), "เสร็จ.xlsx")
    code, nm = dl_name((j3.get("job") or {}).get("path", ""))
    check("งานครบทุกแถว → ไม่มีคำ ยังไม่เสร็จ", code == 200 and "ยังไม่เสร็จ" not in nm, f"{code} {nm}")


def main():
    test_reason()
    test_speed()
    test_throttle()
    test_frontend()
    test_unfinished()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
