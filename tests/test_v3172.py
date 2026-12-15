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
        check("แจ้งบนหน้าจอว่ากำลังพัก", "พัก" in o.message and any("ครบ 70" in m for m in o.logs))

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
    check("ตรวจโควตาก่อนค้นทุกเลข (รวมรอบลองใหม่)", 0 < j - i < 200)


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


def main():
    test_reason()
    test_speed()
    test_throttle()
    test_frontend()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
