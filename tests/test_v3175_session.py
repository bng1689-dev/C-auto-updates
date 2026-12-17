#!/usr/bin/env python3
"""v3.17.5 — พักรอเมื่อ F5 ตอบ 503 · รอบใช้งาน 50 นาที (บันทึก → ออกจากระบบ → ปิด Chrome → รอ LOGIN → ค้นต่อ)

ไม่เปิดเบราว์เซอร์จริง: ใช้หน้า/คอนเท็กซ์จำลอง และแทนการเปิด Chrome/รอเข้าสู่ระบบด้วยตัวจำลอง
"""
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3175s_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "uploads")
from _app import APP  # noqa: F401,E402

import engine  # noqa: E402
import worker  # noqa: E402

PASS = FAIL = 0

F5_PAGE = ("The requested URL was rejected. Please consult with your administrator.\n"
           "Your support ID is ffd69216-f171-4b50-9ba0-cdb245d42444\n"
           "Error 503 - Service Unavailable\nF5 site: sin2-sg\n[Go Back]")


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


class TextPage:
    def __init__(self, text):
        self.text = text

    def evaluate(self, js, *a):
        return self.text


class FakeCtx:
    def __init__(self):
        self.closed = False
        self.pages = []

    def new_page(self):
        p = TextPage("")
        p.goto = lambda *a, **k: None
        self.pages.append(p)
        return p

    def close(self):
        self.closed = True


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def test_detect():
    print("ตรวจหน้า 503 และจัดกลุ่มข้อผิดพลาด")
    check("หน้า F5 503 ถูกตรวจพบ", engine.is_server_error_page(TextPage(F5_PAGE)) is True)
    check("หน้าเว็บปกติไม่ถูกนับเป็น 503",
          engine.is_server_error_page(TextPage("CRIMES Search\nUsername\nPassword")) is False)
    check("คำว่า Service Unavailable คำเดียวไม่พอ (ต้องเจอ ≥ 2 คำบ่งชี้)",
          engine.is_server_error_page(TextPage("ข่าว: Service Unavailable ช่วงเช้า")) is False)
    check("ข้อความ 503 ของ search_one_id = 'server'",
          engine.classify_error(engine.SERVER_BUSY_TEXT + " — พักรอแล้วค้นแถวนี้ใหม่") == "server")
    check("HTTP 503 จากการค้น = 'server'",
          engine.classify_error("เว็บ CRIMES ตอบการค้นผิดพลาด (HTTP 503) — ระบบจะย้อนกลับมาลองแถวนี้ใหม่") == "server")
    check("HTTP 500 ยังเป็น 'retry' ตามเดิม",
          engine.classify_error("เว็บ CRIMES ตอบการค้นผิดพลาด (HTTP 500) — ระบบจะย้อนกลับมาลองแถวนี้ใหม่") == "retry")


def quiet(m):
    m._restore_app = lambda *a, **k: None
    m._minimize_for_run = lambda *a, **k: None
    m._split_screen = lambda *a, **k: None


def test_server_rest():
    print("พักรอเมื่อเจอ 503")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    m.current_file, m.row = "งาน.xlsx", 57
    m.SERVER_REST_MIN = (0.02, 0.04)               # 1.2 / 2.4 วินาที (ของจริง 5/10/15 นาที)
    orig = worker.random.uniform
    worker.random.uniform = lambda a, b: 0.0
    try:
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._server_rest()))
        t.start()
        check("ระหว่างพัก: สถานะ paused · เหตุ server",
              wait_for(lambda: m.state == "paused" and m.pause_reason == "server"))
        check("ระหว่างพัก: ข้อความบอกนับถอยหลังและแถวที่จะค้นต่อ",
              wait_for(lambda: "เหลืออีก" in m.message and "งาน.xlsx แถว 57" in m.message), m.message)
        t.join(5)
        check("พักครบแล้วกลับไปค้นต่อเอง", out.get("ok") is True and m.state == "running"
              and m.pause_reason == "", f"{out} {m.state} {m.pause_reason}")
        # ครั้งที่สองติดกันพักนานขึ้น · กด 'ลองต่อทันที' จบการพักก่อนเวลา
        out.clear()
        t = threading.Thread(target=lambda: out.setdefault("ok", m._server_rest()))
        t0 = time.time()
        t.start()
        wait_for(lambda: m.pause_reason == "server" and "เหลืออีก" in m.message)
        m.resume()
        t.join(5)
        check("กด 'ลองต่อทันที' จบการพักก่อนเวลา", out.get("ok") is True and time.time() - t0 < 2.0,
              f"{time.time() - t0:.2f}s")
        check("นับครั้งที่เจอ 503 ติดกัน", m._server_hits == 2, str(m._server_hits))
        # กดหยุดระหว่างพัก → คืน False
        out.clear()
        t = threading.Thread(target=lambda: out.setdefault("ok", m._server_rest()))
        t.start()
        wait_for(lambda: m.pause_reason == "server")
        m.stop()
        t.join(5)
        check("กด 'หยุด' ระหว่างพัก = หยุดรอบ", out.get("ok") is False)
    finally:
        worker.random.uniform = orig


def test_brace_filename():
    print("ชื่อไฟล์มีวงเล็บปีกกา")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    m.current_file, m.row = "รายชื่อ{ชุด2}.xlsx", 3
    m.SERVER_REST_MIN = (0.01,)
    orig = worker.random.uniform
    worker.random.uniform = lambda a, b: 0.0
    try:
        ok = m._server_rest()
    except Exception as e:
        ok = e
    finally:
        worker.random.uniform = orig
    check("พักรอ 503 ได้แม้ชื่อไฟล์มี { }", ok is True, repr(ok))


def test_session_break():
    print("ครบ 50 นาที: บันทึก → ออกจากระบบ → ปิด Chrome → รอ LOGIN → ค้นต่อ")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    m.current_file, m.row = "งาน.xlsx", 120
    old_ctx, new_ctx = FakeCtx(), FakeCtx()
    new_page = TextPage("")
    m._ctx, m._page = old_ctx, TextPage("")
    m._session_start = time.time() - m.SESSION_LIMIT - 1
    m._login_event.set()                                   # ค้างจากการเข้าสู่ระบบรอบแรก
    order = []
    m._save_checked = lambda wb, xlsx, n=0: order.append("save") or True
    orig_logout = engine.logout_crimes
    engine.logout_crimes = lambda page, note=None: order.append("logout") or True
    m._launch_with_retry = lambda p: order.append("launch") or new_ctx
    seen = {}

    def fake_await(ctx, page):
        seen["login_event_cleared"] = not m._login_event.is_set()
        seen["state"] = m.state
        seen["msg"] = m.message
        order.append("await_login")
        return new_page
    m._await_login = fake_await
    orig = (engine.dismiss_announcement, engine.enter_classic_mode)
    engine.dismiss_announcement = lambda *a, **k: False
    engine.enter_classic_mode = lambda *a, **k: {}
    try:
        check("ครบ 50 นาทีแล้ว = ถึงเวลาพักรอบ", m._session_due() is True)
        ctx = {"found_since_save": 2, "since_save": 1}
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._session_break(None, None, ctx)))
        t.start()
        check("รอ LOGIN: สถานะ paused · เหตุ session",
              wait_for(lambda: m.state == "paused" and m.pause_reason == "session"
                       and "LOGIN CRIMES อีกครั้ง" in m.message))
        check("ก่อนรอ: บันทึกผล → ออกจากระบบ ตามลำดับ", order[:2] == ["save", "logout"], str(order))
        check("ก่อนรอ: ปิด Chrome แล้ว", old_ctx.closed and m._ctx is None and not m.browser_open)
        check("ข้อความนำทางบอกขั้นต่อไปครบ (กด LOGIN · เข้าสู่ระบบ · ค้นต่อจากแถวที่ค้าง)",
              all(k in m.message for k in ("LOGIN CRIMES อีกครั้ง", "เข้าสู่ระบบ", "งาน.xlsx แถว 120")),
              m.message)
        check("ยังไม่เปิด Chrome ใหม่จนกว่าจะกด", "launch" not in order, str(order))
        m.resume()                                          # ปุ่ม '▶ LOGIN CRIMES อีกครั้ง'
        t.join(5)
        check("กดแล้ว: เปิด Chrome ใหม่ → รอเข้าสู่ระบบ", order[2:] == ["launch", "await_login"], str(order))
        check("ล้างสัญญาณเข้าสู่ระบบรอบก่อน (ต้องเข้าสู่ระบบใหม่จริง)", seen.get("login_event_cleared") is True)
        check("ระหว่างรอเข้าสู่ระบบ: สถานะ awaiting_login บอกแถวที่จะค้นต่อ",
              seen.get("state") == "awaiting_login" and "งาน.xlsx แถว 120" in seen.get("msg", ""))
        check("เข้าสู่ระบบแล้ว: ค้นต่อด้วย Chrome ใหม่ · เริ่มนับ 50 นาทีใหม่",
              out.get("ok") is True and m.state == "running" and m._ctx is new_ctx
              and m._page is new_page and not m._session_due())
        check("ตัวนับบันทึกถูกล้างหลังบันทึก", ctx["since_save"] == 0 and ctx["found_since_save"] == 0, str(ctx))
    finally:
        engine.logout_crimes = orig_logout
        engine.dismiss_announcement, engine.enter_classic_mode = orig


def test_session_stop():
    print("กด 'หยุด' ระหว่างรอ LOGIN อีกครั้ง")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    m._ctx, m._page = FakeCtx(), None
    m._session_start = time.time() - m.SESSION_LIMIT - 1
    m._save_checked = lambda *a, **k: True
    m._launch_with_retry = lambda p: (_ for _ in ()).throw(AssertionError("ไม่ควรเปิด Chrome"))
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("ok", m._session_break(None, None,
                                                                            {"found_since_save": 0,
                                                                             "since_save": 0})))
    t.start()
    wait_for(lambda: m.pause_reason == "session" and "LOGIN CRIMES อีกครั้ง" in m.message)
    m.stop()
    t.join(5)
    check("หยุดแล้วไม่เปิด Chrome ใหม่ · คืน False", out.get("ok") is False and m._ctx is None)


def test_quota_after_login():
    print("โควตา 70 รายชื่อ/9 นาที หลังรอ LOGIN นานเกิน 9 นาที (นาฬิกาจำลอง)")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    clk = [10_000.0]
    rests = []

    def fake_sleep(sec):
        rests.append(sec)
        clk[0] += sec
        return True
    m._sleep_interruptible = fake_sleep
    orig_time, orig_uni = worker.time.time, worker.random.uniform
    worker.time.time = lambda: clk[0]
    worker.random.uniform = lambda a, b: a
    try:
        for _ in range(69):                       # ค้นไป 69 เลขแล้ว
            m._throttle_batch()
        check("เลขที่ 70 ผ่านโควตา (จดเวลาไว้ก่อนพักรอบ 50 นาที)", m._throttle_batch() and not rests)
        clk[0] += 10 * 60                         # ปิด Chrome · รอกด LOGIN · เข้าสู่ระบบ นาน 10 นาที
        m._refresh_pending_search()               # _search_row เรียกหลัง _session_break สำเร็จ
        check("เวลาของเลขที่ค้างถูกย้ายมาเป็นตอนค้นจริง", m._search_times[-1] == clk[0])
        n = 0
        while not rests and n < 80:               # ค้นต่อเรื่อย ๆ ที่เวลาเดียวกัน จนต้องพัก
            m._throttle_batch()
            n += 1
        check("หลังเข้าสู่ระบบใหม่ ค้นเพิ่มได้ไม่เกิน 69 เลขก่อนต้องพัก (รวมเลขที่ค้างเป็น 70)",
              n == 70 and len(rests) == 1, f"n={n} rests={rests}")
    finally:
        worker.time.time, worker.random.uniform = orig_time, orig_uni


class SearchPage:
    url = "https://bdasearch.crimespolice.com/bdasearch/#/search"

    def is_closed(self):
        return False


def test_503_after_recovery():
    print("กู้กล่อง chunk แล้วหน้ากลายเป็น 503 → พักรอ (ไม่เขียน ERROR)")
    calls = {"n": 0}

    def server_page(page):
        calls["n"] += 1
        return calls["n"] >= 3                    # 2 ครั้งแรกปกติ · หลังกู้/โหลดหน้าใหม่กลายเป็น 503
    names = ("open_search_page", "sleep_range", "dismiss_announcement", "settle_chunk_error", "is_new_ui",
             "_find_id_input_selector", "enter_classic_mode", "is_login_page", "capture_diagnostics",
             "is_server_error_page")
    orig = {n: getattr(engine, n) for n in names}
    engine.open_search_page = engine.sleep_range = lambda *a, **k: None
    engine.dismiss_announcement = lambda *a, **k: True
    engine.settle_chunk_error = lambda *a, **k: True
    engine.is_new_ui = engine.is_login_page = lambda *a, **k: False
    engine._find_id_input_selector = engine.capture_diagnostics = lambda *a, **k: None
    engine.enter_classic_mode = lambda *a, **k: {}
    engine.is_server_error_page = server_page
    try:
        err = ""
        try:
            engine.search_one_id(SearchPage(), "1101700203451")
        except RuntimeError as e:
            err = str(e)
        check("ไม่พบช่องเลขบัตรเพราะหน้า 503 → ข้อความ 503 (ไม่ใช่ 'หน้าไม่พร้อม')",
              engine.SERVER_BUSY_TEXT in err and "ยังไม่พร้อม" not in err, err[:100])
        check("จัดเป็น 'server' → worker พักรอแล้วค้นแถวเดิม", engine.classify_error(err) == "server")
    finally:
        for n, f in orig.items():
            setattr(engine, n, f)


def test_save_failed_messages():
    print("บันทึกไฟล์ไม่สำเร็จ: ข้อความพักต้องไม่บอกว่าบันทึกแล้ว · ลองบันทึกซ้ำระหว่างพัก")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    m.current_file, m.row = "งาน.xlsx", 88
    m._ctx, m._page = FakeCtx(), TextPage("")
    m._session_start = time.time() - m.SESSION_LIMIT - 1
    m.SAVE_RETRY = 0.3
    saves = []
    ok_after = {"n": 3}                                    # 2 ครั้งแรกล้ม (ก่อนพัก) · ครั้งที่ 3 (ระหว่างพัก) สำเร็จ
    m._save_checked = lambda wb, xlsx, n=0: saves.append(1) or len(saves) >= ok_after["n"]
    m._wb, m._xlsx = object(), Path("งาน.xlsx")
    orig_logout = engine.logout_crimes
    engine.logout_crimes = lambda page, note=None: True
    out, seen = {}, {}
    t = threading.Thread(target=lambda: out.setdefault("ok", m._session_break(
        None, None, {"found_since_save": 1, "since_save": 1})))
    try:
        t.start()
        wait_for(lambda: m.pause_reason == "session")
        seen["msg"] = m.message
        check("ก่อนพักลองบันทึกซ้ำ 1 ครั้ง (รวม 2)", len(saves) >= 2, str(len(saves)))
        check("ข้อความพักบอกว่าบันทึกไม่สำเร็จ ไม่อ้างว่าบันทึกแล้ว",
              "บันทึกไฟล์ไม่สำเร็จ" in seen["msg"] and "ถูกบันทึกแล้ว" not in seen["msg"], seen["msg"][:120])
        check("ระหว่างพักลองบันทึกซ้ำจนสำเร็จ แล้วข้อความเปลี่ยนเป็นบันทึกแล้ว",
              wait_for(lambda: "ถูกบันทึกแล้ว" in m.message and "ไม่สำเร็จ" not in m.message), m.message[:120])
        m.stop()
        t.join(5)
        m2 = worker.RunManager()
        quiet(m2)
        m2.state = "running"
        m2.current_file, m2.row = "งาน.xlsx", 9
        m2.SERVER_REST_MIN = (0.005,)
        labels = []
        m2._sleep_interruptible = lambda sec, wake=None: labels.append(m2._rest_label) or True
        m2._server_rest(saved=False)
        check("พัก 503 หลังบันทึกไม่สำเร็จ: ไม่อ้างว่า 'บันทึกไว้ ไม่สูญหาย'",
              labels and "ไม่สูญหาย" not in labels[0] and "บันทึกไฟล์ไม่สำเร็จ" in labels[0], str(labels)[:120])
    finally:
        engine.logout_crimes = orig_logout


def test_relogin_clock():
    print("หลุด login: เริ่มนับ 50 นาทีตอนเข้าสู่ระบบใหม่ ไม่ใช่ตอนกด 'ค้นต่อ'")
    m = worker.RunManager()
    quiet(m)
    m.state = "running"
    m.current_file, m.row = "งาน.xlsx", 5
    m._page = TextPage("")
    st = {"login": True}
    orig = engine.is_login_page
    engine.is_login_page = lambda page: st["login"]
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("ok", m._pause_wait("auth")))
    try:
        t.start()
        wait_for(lambda: m.pause_reason == "auth")
        time.sleep(0.5)                                     # ยังอยู่หน้าเข้าสู่ระบบ
        st["login"] = False                                 # ผู้ใช้เข้าสู่ระบบใหม่ใน Chrome
        check("ตรวจพบการเข้าสู่ระบบใหม่ระหว่างพัก", wait_for(lambda: m._relogin_seen > 0, 4.0))
        seen_at = m._relogin_seen
        time.sleep(1.0)                                     # ปล่อยพักไว้ต่ออีกพักหนึ่งก่อนกด 'ค้นต่อ'
        m.resume()
        t.join(5)
        check("กด 'ค้นต่อ' แล้วกลับมาทำงาน", out.get("ok") is True)
        check("เวลาเริ่มรอบ = ตอนเข้าสู่ระบบใหม่ (ก่อนกด 'ค้นต่อ')",
              seen_at and time.time() - seen_at >= 0.9, f"{time.time() - seen_at:.2f}s")
    finally:
        engine.is_login_page = orig


def main():
    test_detect()
    test_server_rest()
    test_brace_filename()
    test_session_break()
    test_session_stop()
    test_quota_after_login()
    test_503_after_recovery()
    test_save_failed_messages()
    test_relogin_clock()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
