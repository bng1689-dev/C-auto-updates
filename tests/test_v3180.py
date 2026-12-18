#!/usr/bin/env python3
"""v3.18.0 — แบ่งจอเท่ากัน · พับ Chrome = เตือน+พักค้น · เสียงครบ 50 นาที + กระดิ่ง 6 แบบ · เมนู/กราฟเคลื่อนไหว · คีย์เชิญ

เจ้าของสั่ง: Chrome เปิดลิงก์เดิม .../bdasearch/#/login · โปรแกรมกับเบราว์เซอร์คู่กันเท่า ๆ กันพอดี 1 จอ (13"–32")
            · พับได้แค่จอโปรแกรม พับ Chrome ต้องมีป๊อปอัพเตือนว่าโปรแกรมหยุดค้น · ครบ 50 นาทีมีเสียงผู้หญิงประกาศ
            · กระดิ่งเลือกได้ 5–6 เสียง · เมนูเป็นคลื่น · กราฟวงกลมโมชัน · คีย์เชิญ 1 คีย์ / 1 เครื่อง ใช้งานได้ทันที

ไม่เปิดเบราว์เซอร์: หน้าต่าง/Chrome ใช้ของจำลอง · คีย์เชิญทดสอบกับสคริปต์ศูนย์กลางตัวจริง (tools/hub_gas.js) บน Node
เครื่อง A = Super Admin (โปรเซสนี้) · เครื่อง B/C/D = เครื่องสมาชิก (โปรเซสแยก — รหัสประจำเครื่องต่างกัน)
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import wave
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3180_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "A")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "A_up")
os.environ["CRIMES_INVITE_OPTIONAL"] = ""        # ชุดนี้ทดสอบ 'ต้องมีคีย์เชิญ' ตามค่าเริ่มต้นจริงของโปรแกรม
from _app import APP  # noqa: E402

from backend import server  # noqa: E402
import auth  # noqa: E402
import db  # noqa: E402
import engine  # noqa: E402
import hub  # noqa: E402
import worker  # noqa: E402

HERE = Path(__file__).resolve().parent
STATE = TEST_DATA / "hub_sheet.json"
TOKEN = "test-hub-token-0123456789"
ADMIN = "test-admin-token-9876543210"
URL = "https://script.google.com/macros/s/TEST/exec"
PASS = FAIL = 0
W = worker.RunManager


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


# ───────────────────────── งานที่ 1: ลิงก์เดิม + แบ่งจอเท่ากัน ─────────────────────────
def test_split():
    print("แบ่งจอเท่ากันพอดีจอ")
    check("Chrome เปิดลิงก์เดิม .../bdasearch/#/login",
          engine.login_url() == "https://bdasearch.crimespolice.com/bdasearch/#/login", engine.login_url())
    real = engine.SEARCH_URL
    engine.SEARCH_URL = "http://127.0.0.1:9/bdasearch/#/bda/search/criteria/person"
    check("หน้าเข้าสู่ระบบคิดจากเว็บเดียวกับ SEARCH_URL (ชุดทดสอบชี้เว็บจำลองได้)",
          engine.login_url() == "http://127.0.0.1:9/bdasearch/#/login", engine.login_url())
    engine.SEARCH_URL = real
    # พื้นที่ทำงานแบบ logical (หัก taskbar 40–48 px) ของจอ 13" 14" 15.9" 16" 17" 24" 27" 32" ที่สเกล 100–200%
    screens = [(1280, 672), (1280, 680), (1366, 728), (1440, 860), (1536, 816), (1600, 860), (1707, 912), (1920, 1032),
               (1920, 1152), (2048, 1104), (2560, 1392), (2560, 1552), (3440, 1392), (3840, 2112)]
    bad = []
    for w, h in screens:
        for inset in ((0, 0, 0), (7, 7, 7), (8, 8, 8)):
            r = engine.split_halves(0, 0, w, h, inset=inset)
            if not r:
                bad.append((w, h, "ไม่แบ่ง"))
                continue
            (ax, ay, aw, ah), (cx, cy, cw, ch) = r
            il, ir, ib = inset
            a_vis = (ax + il, ax + aw - ir)            # ขอบที่มองเห็นจริงของหน้าต่างโปรแกรม
            c_vis = (cx + il, cx + cw - ir)
            vis_w = (a_vis[1] - a_vis[0], c_vis[1] - c_vis[0])
            ok = (a_vis[0] == 0 and c_vis[1] == w and a_vis[1] == c_vis[0]       # ชิดขอบจอ · ชิดกันกลางจอ ไม่ทับ ไม่เว้น
                  and abs(vis_w[0] - vis_w[1]) <= 1                             # กว้างเท่ากัน (จอเลขคี่ต่างได้ 1 px)
                  and ay == cy == 0 and ah - ib == h and ch - ib == h           # สูงพอดีพื้นที่ทำงาน ไม่ล้นล่าง
                  and vis_w[0] >= engine.APP_MIN_SIZE[0])                        # ไม่เล็กกว่าขนาดต่ำสุดของหน้าต่างโปรแกรม
            if not ok:
                bad.append((w, h, inset, r))
    check(f"{len(screens)} ขนาดจอ × ขอบหน้าต่าง 3 แบบ: สองหน้าต่างเท่ากัน ชิดขอบ ไม่ล้น ไม่ทับกัน", not bad, str(bad[:3]))
    r = engine.split_halves(1920, 0, 1920, 1040, inset=(7, 7, 7))
    check("จอที่สอง (เริ่มที่ x=1920): แบ่งในจอนั้น ไม่ข้ามไปจออื่น",
          r is not None and r[0][0] + 7 == 1920 and r[1][0] + r[1][2] - 7 == 3840, str(r))
    check("จอแคบกว่า 1200 px → ไม่แบ่ง (Chrome เต็มจอตามเดิม)",
          engine.split_halves(0, 0, 1024, 728) is None and engine.split_halves(0, 0, 1199, 800) is None)
    check("จอ 1200 px พอดี → แบ่งได้ ครึ่งละ 600", engine.split_halves(0, 0, 1200, 800) == ((0, 0, 600, 800), (600, 0, 600, 800)))
    check("ขนาดต่ำสุดของหน้าต่างโปรแกรมไม่เกินครึ่งจอ 13\" (640 px)", engine.APP_MIN_SIZE[0] <= 640)
    src = (APP / "desktop.py").read_text(encoding="utf-8")
    check("desktop.py ใช้ split_halves + พื้นที่ทำงานของจอที่โปรแกรมอยู่ + ชดเชยขอบล่องหน",
          "engine.split_halves(" in src and "MonitorFromWindow" in src and "DwmGetWindowAttribute" in src
          and "min_size=_APP_MIN_SIZE" in src)
    check("สเกลจอ 125%/150%: ใช้ DPI ของหน้าต่างจริง (GetDpiForWindow) ไม่ใช้ scr.scale — หน้าต่างไม่ใหญ่เกินจอ",
          "GetDpiForWindow" in src and 'getattr(scr, "scale"' not in src and "sc = (dpi or 96) / 96.0" in src)
    check("จอแคบเกินแบ่ง: ตรวจก่อนแตะหน้าต่าง (ไม่ลดหน้าต่างที่ขยายเต็มจออยู่)",
          src.index("if not area or not engine.split_halves(*area[:4]):") < src.index("window.restore()", src.index("def split():")))
    # จอ 1920×1080 ที่สเกล 150% = พื้นที่ logical 1280×672 → ครึ่งละ 640 พอดี (เดิมคิดเป็น 1920 แล้วล้นจอ)
    check("ตัวอย่างจอ 14\" 1920×1080 สเกล 150% → ครึ่งละ 640 px logical", engine.split_halves(0, 0, 1920 / 1.5, 1008 / 1.5)[0][2] == 640)
    wsrc = (APP / "backend" / "worker.py").read_text(encoding="utf-8")
    check("worker เปิด Chrome ที่หน้าเข้าสู่ระบบ ทั้งรอบแรกและรอบเข้าสู่ระบบใหม่",
          wsrc.count("page.goto(engine.login_url(),") == 2 and wsrc.count("page.goto(engine.SEARCH_URL,") == 1)   # 1 = กรณีเข้าสู่ระบบค้างอยู่


def test_resplit_on_login_load():
    print("เปิด/รีเฟรชหน้าเข้าสู่ระบบ → จัดจอคู่กันใหม่")
    handlers = {}
    page = types.SimpleNamespace(on=lambda ev, fn: handlers.setdefault(ev, []).append(fn))
    o = types.SimpleNamespace(_login_loaded=False, _split=False, splits=[])
    o._split_screen = lambda p: (o.splits.append(p), setattr(o, "_split", True))
    real = engine.is_login_page
    try:
        W._watch_login_load(o, page)
        W._watch_login_load(o, page)
        check("ผูกเหตุการณ์ load ครั้งเดียวต่อแท็บ", len(handlers.get("load", [])) == 1, str(handlers))
        engine.is_login_page = lambda p: True
        check("ยังไม่มีการโหลดหน้า → ไม่จัดจอ", W._resplit_on_login_load(o, page) is False and o.splits == [])
        handlers["load"][0]()                               # ผู้ใช้กดรีเฟรชในหน้าต่าง Chrome
        check("หน้าเข้าสู่ระบบถูกรีเฟรช → จัดจอคู่กันใหม่ 1 ครั้ง",
              W._resplit_on_login_load(o, page) is True and o.splits == [page])
        check("จัดแล้วไม่จัดซ้ำจนกว่าจะโหลดหน้าใหม่", W._resplit_on_login_load(o, page) is False and len(o.splits) == 1)
        engine.is_login_page = lambda p: False
        handlers["load"][0]()
        check("โหลดหน้าอื่นที่ไม่ใช่หน้าเข้าสู่ระบบ → ไม่จัดจอ",
              W._resplit_on_login_load(o, page) is False and len(o.splits) == 1)
        bad = types.SimpleNamespace(on=lambda *a: (_ for _ in ()).throw(RuntimeError("closed")))
        W._watch_login_load(o, bad)
        check("ผูกเหตุการณ์ไม่ได้ (แท็บปิดไปแล้ว) → ข้าม ไม่ล้ม", True)
    finally:
        engine.is_login_page = real


def test_already_logged_in():
    print("เปิดที่ #/login ทั้งที่ยังเข้าสู่ระบบค้างอยู่")
    class P:
        def __init__(self, url, has_pw):
            self.url, self.has_pw, self.gotos = url, has_pw, []

        def evaluate(self, js, *a):
            return self.has_pw

        def goto(self, url, **k):
            self.gotos.append(url)
            self.url = url
    o = types.SimpleNamespace(_login_nudged=False, _login_idle=0)
    pg = P("https://x/bdasearch/#/login", True)
    for _ in range(8):
        W._nudge_if_already_logged_in(o, pg)
    check("หน้า login มีช่องรหัสผ่าน (ยังไม่ได้เข้าสู่ระบบ) → ปล่อยไว้ให้ผู้ใช้กรอก ไม่พาไปไหน", pg.gotos == [])
    pg = P("https://x/bdasearch/#/login", False)
    res = [W._nudge_if_already_logged_in(o, pg) for _ in range(3)]
    check("ค้างที่ #/login ไม่มีช่องรหัสผ่าน: ยังไม่ถึง 4 รอบตรวจ → รอก่อน (หน้าอาจกำลังโหลด)", res == [False] * 3 and pg.gotos == [])
    check("ครบ 4 รอบตรวจ → เปิดหน้าค้นหาให้ 1 ครั้ง (ตัวตรวจ 'เข้าสู่ระบบแล้ว' ทำงานต่อได้)",
          W._nudge_if_already_logged_in(o, pg) is True and pg.gotos == [engine.SEARCH_URL])
    pg.url = "https://x/bdasearch/#/login"
    for _ in range(8):
        W._nudge_if_already_logged_in(o, pg)
    check("ทำครั้งเดียวต่อการเปิด Chrome — ไม่วนเปิดซ้ำ", len(pg.gotos) == 1)
    o2 = types.SimpleNamespace(_login_nudged=False, _login_idle=0)
    check("หน้าจำลองที่ไม่มี url/evaluate → ข้าม ไม่ล้ม", W._nudge_if_already_logged_in(o2, object()) is False)


# ───────────────────────── งานที่ 2: พับ Chrome = เตือน + พักค้น ─────────────────────────
class FakePage:
    def __init__(self):
        self.closed = False

    def is_closed(self):
        return self.closed


def _mgr():
    m = worker.RunManager()
    m.state = "running"
    m.current_file, m.row = "งาน.xlsx", 42
    m._page = FakePage()
    m.events, m.splits = [], []
    m.ui_hook = lambda e: m.events.append(e)
    m._split_screen = lambda p: m.splits.append(p)
    m._focus_app = lambda: None
    m.saves = []
    m._save_checked = lambda wb, xlsx, n=0: m.saves.append(n) or True
    return m


def test_chrome_min():
    print("พับหน้าต่าง Chrome ระหว่างค้น")
    real = (engine.get_browser_window_state, engine.set_browser_window, worker.ring_bell)
    win = {"state": "normal"}
    sets, rings = [], []

    def fake_set(page, rect=None, state=None):
        sets.append((rect, state))
        if state:
            win["state"] = state
        return True
    engine.get_browser_window_state = lambda page: win["state"]
    engine.set_browser_window = fake_set
    worker.ring_bell = lambda: rings.append(1) or True
    try:
        m = _mgr()
        ctx = {"found_since_save": 3, "since_save": 5}
        check("Chrome ไม่ได้ถูกพับ → ค้นต่อทันที ไม่บันทึก ไม่พัก",
              m._chrome_min_guard(None, None, ctx) is True and m.saves == [] and m.state == "running")
        win["state"] = "maximized"
        check("Chrome ขยายเต็มจอ → ไม่ถือว่าพับ", m._chrome_min_guard(None, None, ctx) is True and m.state == "running")

        # ① ผู้ใช้พับ Chrome → บันทึก · พัก · ป๊อปอัพ · แล้วคืนหน้าต่างเอง → ค้นต่อเอง
        win["state"] = "minimized"
        m._search_times = [1.0]
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._chrome_min_guard(None, None, ctx)))
        t.start()
        check("พับ Chrome → สถานะ paused เหตุ chrome_min",
              wait_for(lambda: m.state == "paused" and m.pause_reason == "chrome_min" and "หยุดค้น" in m.message),
              f"{m.state}/{m.pause_reason}")
        check("บันทึกผลที่ค้นแล้วก่อนพัก · ล้างตัวนับ", m.saves == [3] and ctx == {"found_since_save": 0, "since_save": 0},
              f"{m.saves} {ctx}")
        check("ข้อความบอกว่าโปรแกรมหยุดค้น และค้างที่แถวไหน",
              "หยุดค้น" in m.message and "งาน.xlsx แถว 42" in m.message, m.message)
        st = m.status()
        check("หน้าจอได้สถานะสำหรับป๊อปอัพ (pause_reason=chrome_min · paused_at)",
              st["pause_reason"] == "chrome_min" and st["paused_at"] == "งาน.xlsx แถว 42", str(st["paused_at"]))
        check("เด้งหน้าต่างโปรแกรมขึ้นให้เห็นป๊อปอัพ + กระดิ่ง", m.events == ["attention"] and rings == [1],
              f"{m.events} {rings}")
        check("ระหว่างเตือน 'ไม่' คืนหน้าต่าง Chrome เอง (ผู้ใช้ต้องเห็นคำเตือนก่อน)", sets == [] and m.splits == [], str(sets))
        check("ยังพักอยู่ตราบที่ Chrome ถูกพับ", t.is_alive() and "ok" not in out)
        win["state"] = "normal"                             # ผู้ใช้คืนหน้าต่าง Chrome เองจาก taskbar
        t.join(5)
        check("คืนหน้าต่าง Chrome → ค้นต่อเองจากแถวเดิม", out.get("ok") is True and m.state == "running"
              and m.pause_reason == "" and m.row == 42, f"{out} {m.state}")
        check("คืนแล้วจัดจอคู่กันเหมือนเดิม", m.splits == [m._page] and sets == [], f"{m.splits} {sets}")
        check("เวลาของเลขที่กำลังจะค้นนับใหม่จากตอนค้นจริง (ไม่กินโควตาช่วงพัก)", m._search_times[-1] > 1.0)
        check("ไม่มีแถวถูกนับเป็นผิดพลาดเพราะการพับ", m.errors == 0)

        # ② กดปุ่ม 'คืนหน้าต่าง Chrome แล้วค้นต่อ' ในป๊อปอัพ ขณะ Chrome ยังถูกพับ
        m = _mgr()
        win["state"] = "minimized"
        sets.clear()
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._chrome_min_guard(None, None, dict(ctx))))
        t.start()
        wait_for(lambda: m.state == "paused")
        m.resume()
        t.join(5)
        check("กดปุ่มในป๊อปอัพ → โปรแกรมคืนหน้าต่าง Chrome ให้ แล้วค้นต่อ",
              out.get("ok") is True and sets == [(None, "normal")] and win["state"] == "normal" and m.state == "running",
              f"{out} {sets}")

        # ③ โปรแกรมถูกย่ออยู่ก่อน (ย่อเมื่อเริ่มค้น) → เด้งมาเตือน แล้วกลับไปย่อเหมือนเดิมเมื่อค้นต่อ
        m = _mgr()
        m._app_min = True
        mins = []
        m._minimize_for_run = lambda force=False: mins.append(force)
        win["state"] = "minimized"
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._chrome_min_guard(None, None, dict(ctx))))
        t.start()
        wait_for(lambda: m.state == "paused" and "หยุดค้น" in m.message)
        check("โปรแกรมที่ย่ออยู่ถูกเด้งขึ้นมาเตือน", m.events == ["attention"] and m._app_min is False, str(m.events))
        win["state"] = "normal"
        t.join(5)
        check("ค้นต่อแล้วโปรแกรมกลับไปย่อเหมือนก่อนพัก (ไม่จัดจอทับ)", out.get("ok") is True and mins == [True]
              and m.splits == [], f"{mins} {m.splits}")

        # ④ กด 'หยุด' ระหว่างพัก
        m = _mgr()
        win["state"] = "minimized"
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._chrome_min_guard(None, None, dict(ctx))))
        t.start()
        wait_for(lambda: m.state == "paused")
        m._stop = True
        t.join(5)
        check("กด 'หยุด' ระหว่างพัก → เลิกค้น (ไม่ค้นต่อเอง)", out.get("ok") is False, str(out))

        # ⑤ อ่านสถานะหน้าต่างไม่ได้ / โหมดทีละขั้น / ไม่มีแท็บ → ไม่พัก
        m = _mgr()
        win["state"] = ""
        check("อ่านสถานะหน้าต่างไม่ได้ (Chromium สำรอง/รุ่นเก่า) → ถือว่าไม่ได้พับ งานค้นเดินต่อ",
              m._chrome_min_guard(None, None, dict(ctx)) is True and m.state == "running")
        win["state"] = "minimized"
        m.step_mode = True
        check("โหมดทีละขั้น → ไม่พักเพราะการพับ", m._chrome_min_guard(None, None, dict(ctx)) is True)
        m.step_mode, m._page = False, None
        check("ยังไม่มีแท็บ Chrome → ไม่พัก", m._chrome_min_guard(None, None, dict(ctx)) is True)
    finally:
        engine.get_browser_window_state, engine.set_browser_window, worker.ring_bell = real

    # ตัวอ่านสถานะจริง: CDP ล้ม → "" ไม่โยน exception
    class BadCtx:
        def new_cdp_session(self, page):
            raise RuntimeError("no cdp")
    check("get_browser_window_state: CDP ใช้ไม่ได้ → คืน '' ไม่ล้ม",
          engine.get_browser_window_state(types.SimpleNamespace(context=BadCtx())) == "")

    class Cdp:
        def send(self, method, params=None):
            return {"windowId": 7} if method == "Browser.getWindowForTarget" else {"bounds": {"windowState": "minimized"}}

        def detach(self):
            pass
    good = types.SimpleNamespace(context=types.SimpleNamespace(new_cdp_session=lambda p: Cdp()))
    check("get_browser_window_state: อ่าน windowState จาก DevTools", engine.get_browser_window_state(good) == "minimized")
    wsrc = (APP / "backend" / "worker.py").read_text(encoding="utf-8")
    check("ถอดสวิตช์ 'ย่อ Chrome ด้วยระหว่างค้น' (v3.17.3) ออกแล้ว — โปรแกรมไม่พับ Chrome เอง",
          "hide_chrome_on_run" not in wsrc and 'state="minimized"' not in wsrc)
    check("ตรวจการพับก่อนค้นทุกแถว (ทั้งรอบหลักและรอบลองแถวผิดพลาด ผ่าน _search_row)",
          wsrc.count("self._chrome_min_guard(wb, xlsx, ctx)") == 1 and "def _chrome_min_guard" in wsrc)


# ───────────────────────── งานที่ 3: เสียง ─────────────────────────
def test_sounds():
    print("กระดิ่ง 6 แบบ + เสียงประกาศครบ 50 นาที")
    kinds = list(worker.BELL_SOUNDS)
    check("มีเสียงกระดิ่งให้เลือก 6 แบบ", len(kinds) == 6 and len({v["label"] for v in worker.BELL_SOUNDS.values()}) == 6,
          str(kinds))
    wavs = {}
    ok = True
    for k in kinds:
        data = worker._bell_wav(k)
        wavs[k] = data
        with wave.open(io.BytesIO(data)) as w:
            dur = w.getnframes() / w.getframerate()
            frames = w.readframes(w.getnframes())
            ok = ok and w.getnchannels() == 1 and w.getsampwidth() == 2 and 0.8 <= dur <= 3.0 and any(frames)
    check("ทุกแบบเป็น WAV ที่เล่นได้ (mono 16-bit · 0.8–3 วินาที · มีเสียงจริง)", ok)
    check("แต่ละแบบเสียงต่างกันจริง", len({bytes(v) for v in wavs.values()}) == 6)
    check("ค่าเริ่มต้น = เสียงเดิมของ v3.14.0 (ไม่เปลี่ยนเสียงของเครื่องที่ไม่ได้ตั้งค่า)",
          worker._bell_wav() == wavs["bell"] and worker.DEFAULT_BELL == "bell")
    check("ค่าแปลก/ว่าง → กลับไปเสียงเริ่มต้น", worker.clamp_bell("x'; drop") == "bell" and worker.clamp_bell(None) == "bell"
          and worker.clamp_bell(" CHIME ") == "chime")
    check("ring_bell บนเครื่องที่ไม่มี winsound → เงียบ ไม่โยน exception", worker.ring_bell() is True
          and worker.ring_bell("deep") is True)

    real_voice, real_play = worker.voice_path, worker._play_sounds
    played = []
    worker._play_sounds = lambda items: played.append(list(items)) or True
    try:
        worker.voice_path = lambda name=worker.VOICE_SESSION_END: Path("/x/session-end-th.wav")
        names = worker.announce_session_end()
        wait_for(lambda: played)
        check("ครบ 50 นาที: กระดิ่ง แล้วเสียงประกาศ ต่อกันตามลำดับ", names == ["bell", "voice"] and len(played) == 1
              and isinstance(played[0][0], bytes) and str(played[0][1]).endswith("session-end-th.wav"), str(names))
        played.clear()
        check("ปิดกระดิ่ง → เหลือเสียงประกาศ", worker.announce_session_end(bell=False) == ["voice"])
        check("ปิดเสียงประกาศ → เหลือกระดิ่ง", worker.announce_session_end(voice=False) == ["bell"])
        worker.voice_path = lambda name=worker.VOICE_SESSION_END: None
        check("ชุดที่ไม่มีไฟล์เสียงประกาศ → ใช้กระดิ่งอย่างเดียว ไม่ล้ม", worker.announce_session_end() == ["bell"])
        check("ปิดทั้งสองอย่าง → ไม่เล่นอะไร", worker.announce_session_end(bell=False, voice=False) == [])
    finally:
        worker.voice_path, worker._play_sounds = real_voice, real_play
    # เสียงชุดใหม่แทนชุดเก่า — ไม่ต่อคิวค้าง (รีวิว v3.18.0)
    import types as _t
    calls = []
    fake = _t.ModuleType("winsound")
    fake.SND_MEMORY, fake.SND_FILENAME = 4, 0x20000

    def _ps(data, flags):
        calls.append(data)
        if data == b"first-1":
            worker._play_sounds([b"second"])       # ระหว่างเล่นชุดแรก มีเสียงชุดใหม่เข้ามา
    fake.PlaySound = _ps
    sys.modules["winsound"] = fake
    try:
        worker._play_sounds([b"first-1", b"first-2"])
        check("เสียงชุดใหม่เข้ามาระหว่างเล่น → ชุดเก่าเลิกเล่นรายการที่เหลือ (ไม่มีคิวค้าง)",
              calls == [b"first-1", b"second"], str(calls))
    finally:
        del sys.modules["winsound"]
    vp = worker.voice_path()
    if vp is not None:
        with wave.open(str(vp)) as w:
            dur = w.getnframes() / w.getframerate()
            check("ไฟล์เสียงประกาศที่ฝังมา: WAV แบบ PCM ที่ winsound เล่นได้ · ยาว 10–60 วินาที",
                  w.getsampwidth() == 2 and w.getnchannels() in (1, 2) and 10 <= dur <= 60, f"{dur:.1f}s")
    else:
        print("  · (ชุดนี้ยังไม่มีไฟล์เสียงประกาศ — ข้ามการตรวจไฟล์)")

    # รอบ 50 นาทีจริง: ประกาศตอนเริ่มขั้นตอน และไม่กริ๊งซ้ำตอนรอ LOGIN
    m = worker.RunManager()
    m._restore_app = lambda *a, **k: None
    m._minimize_for_run = lambda *a, **k: None
    m._split_screen = lambda *a, **k: None
    m.state = "running"
    m.current_file, m.row = "งาน.xlsx", 7
    m._ctx, m._page = types.SimpleNamespace(close=lambda: None), None
    m._session_start = time.time() - m.SESSION_LIMIT - 1
    m._save_checked = lambda wb, xlsx, n=0: True
    ann, rings = [], []
    real = (worker.announce_session_end, worker.ring_bell)
    worker.announce_session_end = lambda bell=True, voice=True: ann.append((bell, voice)) or ["bell", "voice"]
    worker.ring_bell = lambda: rings.append(1) or True
    try:
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("ok", m._session_break(None, None, {"found_since_save": 0,
                                                                                               "since_save": 0})))
        t.start()
        check("ครบ 50 นาที → พักรอบตามขั้นตอนเดิม (รอกด LOGIN)", wait_for(lambda: m.state == "paused"
                                                                       and m.pause_reason == "session"))
        check("ประกาศเสียง 1 ครั้งตามค่าที่ตั้ง (กระดิ่ง+เสียงพูดเปิดเป็นค่าเริ่มต้น)", ann == [(True, True)], str(ann))
        check("ไม่กริ๊งกระดิ่งซ้ำทับเสียงประกาศตอนเข้าสู่สถานะรอ LOGIN", rings == [], str(rings))
        m._stop = True
        t.join(5)
        m2 = _mgr()
        real_state = engine.get_browser_window_state
        engine.get_browser_window_state = lambda p: "minimized"
        t2 = threading.Thread(target=lambda: m2._pause_wait("network"))
        t2.start()
        wait_for(lambda: m2.state == "paused" and "เน็ตหลุด" in m2.message)
        check("การพักแบบอื่น (เช่นเน็ตหลุด) ยังกริ๊งกระดิ่งตามเดิม", rings == [1], str(rings))
        m2._stop = True
        t2.join(5)
        engine.get_browser_window_state = real_state
    finally:
        worker.announce_session_end, worker.ring_bell = real


def test_settings_api(c):
    print("ตั้งค่าเสียงในหน้า Setting")
    s = c.get("/api/settings").get_json()
    check("ค่าเริ่มต้น: กระดิ่งแบบเดิม · เสียงประกาศเปิด · มีรายการ 6 แบบให้เลือก",
          s.get("bell_sound") == "bell" and s.get("voice_enabled") is True and len(s.get("bell_sounds") or []) == 6
          and all(b.get("id") and b.get("label") for b in s["bell_sounds"]), str(s.get("bell_sounds")))
    check("ไม่มีสวิตช์ย่อ Chrome ในค่าตั้งแล้ว", "hide_chrome_on_run" not in s)
    s = c.post("/api/settings", json={"bell_sound": "marimba", "voice_enabled": False}).get_json()
    check("เลือกแบบเสียง/ปิดเสียงประกาศ → จำค่า", s.get("bell_sound") == "marimba" and s.get("voice_enabled") is False
          and auth.load_config().get("bell_sound") == "marimba")
    s = c.post("/api/settings", json={"bell_sound": "ไม่มีจริง", "hide_chrome_on_run": True}).get_json()
    check("ค่าเสียงที่ไม่รู้จัก → เสียงเริ่มต้น · คำสั่งย่อ Chrome ถูกเมิน",
          s.get("bell_sound") == "bell" and not auth.load_config().get("hide_chrome_on_run"))
    rung = []
    real = (worker.ring_bell, worker.announce_session_end)
    worker.ring_bell = lambda kind=None: rung.append(kind) or True
    try:
        r = c.post("/api/sound/test", json={"kind": "dingdong"})
        check("ปุ่มลองฟังกระดิ่ง → เล่นแบบที่เลือก", r.status_code == 200 and rung == ["dingdong"], str(rung))
        r = c.post("/api/sound/test", json={"kind": "nope"})
        check("ลองฟังเสียงที่ไม่มี → 400", r.status_code == 400)
        worker.announce_session_end = lambda bell=True, voice=True: ["voice"]
        check("ปุ่มลองฟังเสียงประกาศ → เล่น", c.post("/api/sound/test", json={"kind": "voice"}).status_code == 200)
        worker.announce_session_end = lambda bell=True, voice=True: []
        check("ลองฟังเสียงประกาศในชุดที่ไม่มีไฟล์ → 404 บอกเหตุ", c.post("/api/sound/test", json={"kind": "voice"}).status_code == 404)
    finally:
        worker.ring_bell, worker.announce_session_end = real
    c.post("/api/settings", json={"voice_enabled": True})


# ───────────────────────── งานที่ 4 + หน้าจอ ─────────────────────────
def test_frontend():
    print("หน้าจอโปรแกรม")
    html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
    check("ธีมเดิมของโปรแกรมยังอยู่ครบ (เจ้าของสั่งคงธีมไว้)",
          "ธีม Liquid Glass (สไตล์ iOS 26)" in html and '<style id="theme-aether-glass">' in html
          and html.count("</style>") == 2)
    check("เมนูเด้งเบา ๆ ทีละปุ่ม: ตัวจับเวลาเดียวสั่งทีละปุ่ม ช่วงเด้ง (560 ms) สั้นกว่าระยะห่างระหว่างปุ่ม (800 ms) จึงไม่ซ้อนกัน",
          '<script id="v3180-bounce">' in html and "STEP = 800" in html and "duration:560" in html
          and "b.animate(KF" in html and "REST = 1500" in html)
    check("ไม่เด้งปุ่มที่กำลังชี้/กด/โฟกัส (กดไม่พลาด) และเลิกใช้แบบคลื่นเดิม",
          ':hover,:active,:focus-visible' in html and "navWave" not in html and "--wave-i" not in html)
    check("กราฟวงกลม: ชิ้นกราฟนิ่ง มีแค่เส้นแสงวิ่งรอบวงด้วยความเร็วคงที่",
          'class="donut-line"' in html and "donutLine 3.6s linear infinite" in html
          and not any(k in html for k in ("donut-spin", "donut-sweep", "donutSpin", "donutBreath", "donutPulse")))
    check("เคารพการตั้งค่า 'ลดการเคลื่อนไหว' ของเครื่อง (เมนูไม่เด้ง · เส้นกราฟหยุด)",
          "prefers-reduced-motion: reduce" in html and ".donut-live .donut-line{animation:none;display:none}" in html
          and "!(mq && mq.matches)" in html)
    check("ลบหัวข้อ 'แดชบอร์ด' ตัวใหญ่ออก แต่แถวเครื่องมือยังอยู่",
          "<h1>แดชบอร์ด</h1>" not in html and 'class="vh-tools"' in html and 'id="monthSel"' in html and 'id="thClock"' in html)
    check("จอแคบ: การ์ดเมนูกะทัดรัด ใช้โลโก้ภาพเต็ม (ไม่ใช้ตราย่อ) ขนาดพอดี",
          "width:78px!important;max-width:78px!important" in html and ".sidebar .side-mark,body.side-mini .sidebar .side-mark" in html
          and ".side-logo{max-width:132px" in html)
    check("ลดแสงเรืองของธีม (ปุ่มหลัก · เมนูที่เลือก · วงแหวนแสง · โลโก้)",
          "v3.18.0: ลดแสงเรือง" in html and "drop-shadow(0 0 3px rgba(57,255,136,.22))" in html)
    check("ป๊อปอัพเตือนเมื่อ Chrome ถูกพับ + ปุ่มคืนหน้าต่าง", 'id="chromeMinModal"' in html and "โปรแกรมหยุดค้นชั่วคราว" in html
          and 'id="btnChromeMinRestore"' in html and "function renderChromeMin" in html
          and 's.pause_reason === "chrome_min"' in html)
    check("ถอดสวิตช์ย่อ Chrome ออกจากหน้า Setting", "setHideChrome" not in html and "hide_chrome_on_run" not in html)
    check("หน้า Setting เลือกเสียงกระดิ่ง + ลองฟัง + เปิด/ปิดเสียงประกาศ",
          all(k in html for k in ('id="setBellSound"', 'id="btnBellTest"', 'id="setVoice"', 'id="btnVoiceTest"',
                                  "/api/sound/test")))
    check("ฟอร์มสมัครมีช่องคีย์เชิญ และส่งไปกับคำขอ", 'id="rgInvite"' in html and "invite_key:" in html)
    check("หน้าสมาชิกมีการ์ดคีย์เชิญ (สร้าง · คัดลอก · ยกเลิก)",
          all(k in html for k in ('id="inviteCard"', 'id="btnInviteCreate"', 'id="btnInviteCopy"', "data-invite-revoke",
                                  "/api/hub/invites")))


# ───────────────────────── งานที่ 5: คีย์เชิญ ─────────────────────────
def raw_post(payload, tok=TOKEN, admin_token=None):
    body = hub.encode_payload(payload).decode("ascii")
    param = {"sign": hub.sign(body.encode("utf-8"), tok)}
    if admin_token:
        param["asign"] = hub.sign(body.encode("utf-8"), admin_token)
    req = {"method": "POST", "body": body, "parameter": param}
    r = subprocess.run(["node", str(HERE / "gas_harness.js"), str(STATE), TOKEN, ADMIN],
                       input=json.dumps(req), capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError("harness: " + r.stderr[-300:])
    return json.loads(r.stdout)


def fake_post(url, payload, tok, admin_token=None, timeout=None):
    return raw_post(payload, tok, admin_token)


def machine(cmds, data):
    env = dict(os.environ, CRIMES_DATA_DIR=str(TEST_DATA / data), CRIMES_UPLOAD_DIR=str(TEST_DATA / (data + "_up")),
               PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(HERE / "_hub_machine.py"), str(TEST_DATA / data), str(STATE), TOKEN, ADMIN],
                       input=json.dumps(cmds), env=env, capture_output=True, text=True, timeout=180)
    if r.returncode:
        raise RuntimeError(f"machine {data}: " + r.stderr[-800:])
    line = [ln for ln in r.stdout.splitlines() if ln.startswith("{")][-1]
    return json.loads(line)


def hub_members():
    res = hub.sync_members(URL, TOKEN, "probe", "3.18.0", [])
    return {m["username"]: m for m in res.get("members", [])}


def test_invite_unit():
    print("คีย์เชิญ (หน่วยย่อย)")
    keys = {hub.new_invite_key() for _ in range(200)}
    k = next(iter(keys))
    check("คีย์รูปแบบ XXXX-XXXX-XXXX-XXXX ไม่ซ้ำ ไม่มีอักขระกำกวม (0/O/1/I)",
          len(keys) == 200 and all(len(x) == 19 and x.count("-") == 3 and not set(x) & set("0O1Il") for x in keys), k)
    check("พิมพ์เล็ก/เว้นวรรค/ไม่มีขีด = คีย์เดียวกัน", hub.invite_hash(k) == hub.invite_hash(" " + k.lower().replace("-", " ") + " ")
          and hub.norm_invite(k.lower()) == k.replace("-", ""))
    check("แฮชเป็น hex 64 ตัว และไม่มีคีย์จริงอยู่ในแฮช", len(hub.invite_hash(k)) == 64 and hub.norm_invite(k) not in hub.invite_hash(k))
    check("รู้ว่าสคริปต์ศูนย์กลางรุ่นไหนรองรับคีย์เชิญ",
          hub.hub_supports_invites("3.18.0") and hub.hub_supports_invites("3.19.2") and hub.hub_supports_invites("4.0.0")
          and not hub.hub_supports_invites("3.11.0") and not hub.hub_supports_invites("") and not hub.hub_supports_invites("old"))
    a, b = auth.machine_id(), auth.machine_id()
    check("รหัสประจำเครื่อง: hex 32 ตัว คงที่ ไม่ใช่ install_id ตรง ๆ",
          a == b and len(a) == 32 and all(ch in "0123456789abcdef" for ch in a)
          and str(auth.load_config().get("install_id")) not in a)
    cand = db.registration_candidate("newbie", "pass99", "คนใหม่")
    check("แถวคำขอสมัครไม่ถูกเขียนลงเครื่อง และไม่มีรหัสผ่านจริง",
          db.get_user_by_username("newbie") is None and "pass99" not in json.dumps(cand)
          and cand["role"] == "member" and cand["permissions"] == "{}" and cand["active"] == 0 and cand["pending"] == 1)


def test_invites(c):
    print("คีย์เชิญกับศูนย์กลางตัวจริง — เครื่อง A = Super Admin")
    check("มี Node สำหรับรันสคริปต์ศูนย์กลางตัวจริง", shutil.which("node") is not None)
    code = hub.make_connect_code(URL, TOKEN)
    r = c.post("/api/hub/admin/bind", json={"admin_token": ADMIN, "password": "secret9"})
    check("(เตรียม) Superadmin ผูกสิทธิ์ผู้ดูแลศูนย์กลาง", r.status_code == 200, str(r.get_json()))
    server._members_sync_now("test")
    check("(เตรียม) Superadmin อยู่ในไดเรกทอรีกลาง", "admin1" in hub_members())

    r = c.get("/api/hub/invites")
    check("ยังไม่มีคีย์ → รายการว่าง", r.status_code == 200 and r.get_json().get("invites") == [], str(r.get_json()))
    r = c.post("/api/hub/invites", json={"count": 4, "label": "ชุดแรก"})
    d = r.get_json() or {}
    keys = d.get("keys") or []
    check("สร้าง 4 คีย์ → ได้คีย์เต็มครั้งนี้ครั้งเดียว", r.status_code == 200 and len(keys) == 4 and len(set(keys)) == 4, str(d))
    k1, k2, k3, k4 = keys
    lst = c.get("/api/hub/invites").get_json()["invites"]
    check("รายการแสดงแค่ 4 ตัวท้าย + สถานะ (ไม่มีคีย์เต็ม)",
          len(lst) == 4 and all(i["hint"] == hub.norm_invite(k)[-4:] for i, k in zip(lst, keys))
          and not any(hub.norm_invite(k) in json.dumps(lst) for k in keys) and all(not i["used_at"] for i in lst))
    sheet = STATE.read_text(encoding="utf-8")
    check("ชีตศูนย์กลางเก็บเฉพาะแฮช — ไม่มีคีย์จริง", not any(k in sheet or hub.norm_invite(k) in sheet for k in keys)
          and hub.invite_hash(k1) in sheet)
    res = raw_post({"v": 1, "kind": "invites", "op": "create",
                    "items": [{"key_hash": hub.invite_hash("AAAA-BBBB-CCCC-DDDD"), "hint": "DDDD"}]})
    check("สร้างคีย์โดยไม่มีลายเซ็นผู้ดูแล (รหัสร่วมอย่างเดียว) → ศูนย์กลางปฏิเสธ",
          res.get("ok") is False and len(c.get("/api/hub/invites").get_json()["invites"]) == 4, str(res))
    res = raw_post({"v": 1, "kind": "invites", "op": "list"})
    check("ดูรายการคีย์โดยไม่มีลายเซ็นผู้ดูแล → ปฏิเสธ (ไม่เผยแม้แต่ 4 ตัวท้าย)", res.get("ok") is False and "invites" not in res)

    print("เครื่อง B = เครื่องสมาชิกใหม่")
    out = machine([{"op": "join", "code": code},
                   {"op": "register", "u": "nokey", "p": "pass99", "as": "nokey"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "wrongkey", "p": "pass99", "invite": "ZZZZ-ZZZZ-ZZZZ-ZZZZ", "as": "wrong"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "short", "p": "pass99", "invite": "ABC", "as": "short"},
                   {"op": "clear_throttle"},
                   {"op": "user", "u": "wrongkey", "as": "wrong_local"},
                   {"op": "register", "u": "somchai", "p": "pass99", "name": "สมชาย", "invite": k1.lower(), "as": "good"},
                   {"op": "login_full", "u": "somchai", "p": "pass99", "as": "login"},
                   {"op": "me", "as": "me"},
                   {"op": "machine_id", "as": "mid"}], "B")
    check("ไม่มีคีย์ → สมัครไม่ได้ (400 ต้องใส่คีย์เชิญ)", out["nokey"][0] == 400 and out["nokey"][1].get("need_invite") is True,
          str(out["nokey"]))
    check("คีย์ผิด → 400 บอกว่าคีย์ไม่ถูกต้อง", out["wrong"][0] == 400 and "ไม่ถูกต้อง" in out["wrong"][1].get("error", ""),
          str(out["wrong"]))
    check("คีย์สั้นเกิน → 400 โดยไม่ต้องถามศูนย์กลาง", out["short"][0] == 400 and out["short"][1].get("need_invite") is True)
    check("คีย์ผิดไม่ทิ้งบัญชีค้างในเครื่อง และไม่ขึ้นไดเรกทอรีกลาง",
          not out["wrong_local"] and "wrongkey" not in hub_members() and "nokey" not in hub_members(), str(out["wrong_local"]))
    check("คีย์ถูก (พิมพ์เล็กก็ได้) → ลงทะเบียนสำเร็จ ใช้งานได้ทันที",
          out["good"][0] == 200 and out["good"][1].get("active") is True and out["good"][1].get("ready") is True
          and out["good"][1].get("pending") is False, str(out["good"]))
    check("เข้าสู่ระบบได้เลยโดยไม่ต้องรออนุมัติ", out["login"][0] == 200, str(out["login"]))
    check("เข้าใช้งานในชื่อบัญชีที่เพิ่งลงทะเบียน", out["me"] == [200, "somchai"], str(out["me"]))
    hm = hub_members()
    check("ไดเรกทอรีกลาง: บัญชีเปิดใช้งาน ไม่ค้างรออนุมัติ บทบาทสมาชิก ไม่มีสิทธิ์พิเศษ",
          hm["somchai"]["active"] == 1 and hm["somchai"]["pending"] == 0 and hm["somchai"]["role"] == "member"
          and str(hm["somchai"]["permissions"]).replace(" ", "") == "{}", str(hm.get("somchai")))
    lst = c.get("/api/hub/invites").get_json()["invites"]
    used = [i for i in lst if i["used_at"]]
    check("Super Admin เห็นว่าคีย์ถูกใช้โดยใคร เครื่องไหน", len(used) == 1 and used[0]["username"] == "somchai"
          and used[0]["hint"] == hub.norm_invite(k1)[-4:] and out["mid"].startswith(used[0]["machine_id"]), str(used))
    server._members_sync_now("test")
    u = db.get_user_by_username("somchai")
    check("เครื่อง Super Admin ได้บัญชีใหม่ทันทีที่ซิงก์ (จัดสิทธิ์/ระงับได้ตามปกติ)", bool(u and u["active"] and not u["pending"]))

    print("1 คีย์ / 1 เครื่อง / 1 บัญชี")
    out = machine([{"op": "register", "u": "second", "p": "pass99", "invite": k1, "as": "same_key"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "third", "p": "pass99", "invite": k2, "as": "other_key"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "somchai", "p": "not-his-pw", "invite": k1, "as": "dup_name"}], "B")
    check("เครื่องเดิมใช้คีย์เดิมสมัครบัญชีที่สอง → ปฏิเสธ (คีย์ถูกใช้แล้ว)",
          out["same_key"][0] == 400 and "ถูกใช้ไปแล้ว" in out["same_key"][1].get("error", ""), str(out["same_key"]))
    check("เครื่องเดิมใช้คีย์ใหม่อีกคีย์ → ปฏิเสธ (จำกัด 1 คีย์ต่อ 1 เครื่อง)",
          out["other_key"][0] == 400 and "1 คีย์ต่อ 1 เครื่อง" in out["other_key"][1].get("error", ""), str(out["other_key"]))
    check("ชื่อผู้ใช้ซ้ำกับบัญชีที่มีอยู่ (รหัสผ่านไม่ตรง) → ปฏิเสธก่อนถึงศูนย์กลาง", out["dup_name"][0] == 400, str(out["dup_name"]))
    out = machine([{"op": "join", "code": code},
                   {"op": "register", "u": "malee", "p": "pass99", "invite": k1, "as": "stolen"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "malee", "p": "pass99", "invite": k2, "as": "own"},
                   {"op": "login_full", "u": "malee", "p": "pass99", "as": "login"}], "C")
    check("เครื่องอื่นเอาคีย์ที่ใช้แล้วมาสมัคร → ปฏิเสธ", out["stolen"][0] == 400 and "ถูกใช้ไปแล้ว" in out["stolen"][1].get("error", ""),
          str(out["stolen"]))
    check("เครื่องอื่นใช้คีย์ของตัวเอง → สำเร็จ เข้าสู่ระบบได้", out["own"][0] == 200 and out["login"][0] == 200, str(out["own"]))
    hm = hub_members()
    check("คีย์ที่ถูกปฏิเสธไม่สร้างบัญชีที่ศูนย์กลาง", "second" not in hm and "third" not in hm and "malee" in hm)

    # คำตอบรอบแรกไปไม่ถึงเครื่อง → ผู้ใช้กดลงทะเบียนซ้ำด้วยชื่อ/รหัสเดิม (โปรแกรมสุ่ม salt ใหม่ทุกครั้ง)
    out = machine([{"op": "register", "u": "malee", "p": "pass99", "invite": k2, "as": "retry"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "malee", "p": "WRONG-pass", "invite": k2, "as": "retry_badpw"}], "C")
    check("กดลงทะเบียนซ้ำด้วยชื่อ+รหัสผ่านเดิม → ถือว่าสำเร็จ (ไม่ขึ้นว่าชื่อซ้ำ)", out["retry"][0] == 200
          and out["retry"][1].get("active") is True, str(out["retry"]))
    check("ชื่อเดิมแต่รหัสผ่านไม่ตรง → ยังถูกปฏิเสธ (ยึดบัญชีคนอื่นด้วยวิธีนี้ไม่ได้)", out["retry_badpw"][0] == 400,
          str(out["retry_badpw"]))
    # กรณีคำตอบหายจริง: ศูนย์กลางเปิดบัญชีแล้ว แต่เครื่องผู้สมัครยังไม่มีบัญชี → กดซ้ำ (salt ใหม่) ต้องสำเร็จ
    k7 = c.post("/api/hub/invites", json={"count": 1}).get_json()["keys"][0]
    mid_e = machine([{"op": "join", "code": code}, {"op": "machine_id", "as": "mid"}], "E")["mid"]
    salt7 = "ab" * 16
    lost = {"username": "lost", "display_name": "", "role": "member", "permissions": "{}", "active": 0, "pending": 1,
            "password_hash": db.hash_password_with("pass99", salt7), "salt": salt7, "rate_per_name": None, "deleted": 0,
            "rev": 0, "teams": "[]"}
    res = hub.sync_members(URL, TOKEN, "e-first-try", "3.18.0", [lost], invite={"key": k7, "machine_id": mid_e})
    out = machine([{"op": "register", "u": "lost", "p": "pass99", "invite": k7, "as": "again"},
                   {"op": "login_full", "u": "lost", "p": "pass99", "as": "login"},
                   {"op": "logout"}, {"op": "clear_throttle"},
                   {"op": "register", "u": "lost", "p": "other-pw", "invite": k7, "as": "thief"}], "E")
    check("คำตอบรอบแรกหาย (ศูนย์กลางเปิดบัญชีแล้ว เครื่องยังไม่มี) → กดซ้ำสำเร็จ เข้าสู่ระบบได้",
          not res.get("rejected") and out["again"][0] == 200 and out["again"][1].get("ready") is True and out["login"][0] == 200,
          f"{res.get('rejected')} {out['again']} {out['login']}")
    check("คนอื่นใช้ชื่อเดียวกันด้วยรหัสผ่านอื่น → ปฏิเสธ", out["thief"][0] == 400, str(out["thief"]))
    print("ยกเลิกคีย์ · ส่งซ้ำ · คำขอแบบเดิม")
    lst = c.get("/api/hub/invites").get_json()["invites"]
    id3 = next(i["id"] for i in lst if i["hint"] == hub.norm_invite(k3)[-4:])
    r = c.post("/api/hub/invites/revoke", json={"id": id3})
    check("ยกเลิกคีย์ที่ยังไม่ถูกใช้", r.status_code == 200
          and next(i for i in r.get_json()["invites"] if i["id"] == id3)["revoked"] == 1, str(r.get_json()))
    check("รหัสคีย์ที่ไม่ใช่ hex → 400", c.post("/api/hub/invites/revoke", json={"id": "x' or 1=1"}).status_code == 400)
    out = machine([{"op": "join", "code": code},
                   {"op": "register", "u": "wichai", "p": "pass99", "invite": k3, "as": "revoked"},
                   {"op": "clear_throttle"},
                   {"op": "register", "u": "wichai", "p": "pass99", "invite": k4, "as": "ok"}], "D")
    check("คีย์ที่ถูกยกเลิก → สมัครไม่ได้", out["revoked"][0] == 400 and "ไม่ถูกต้อง" in out["revoked"][1].get("error", ""),
          str(out["revoked"]))
    check("คีย์ถัดไปยังใช้ได้ตามปกติ", out["ok"][0] == 200, str(out["ok"]))
    # คำตอบรอบแรกไปไม่ถึงเครื่อง → เครื่องส่งคำขอเดิมซ้ำ (แฮช/salt เดิม · เครื่องเดิม · คีย์เดิม)
    row = hub_members()["wichai"]
    cand = {"username": "wichai", "display_name": "", "role": "member", "permissions": "{}", "active": 0, "pending": 1,
            "password_hash": row["password_hash"], "salt": row["salt"], "rate_per_name": None, "deleted": 0, "rev": 0,
            "teams": "[]"}
    mid_d = next(i for i in c.get("/api/hub/invites").get_json()["invites"] if i["username"] == "wichai")["machine_id"]
    full_mid = machine([{"op": "machine_id", "as": "mid"}], "D")["mid"]
    res = hub.sync_members(URL, TOKEN, "retry", "3.18.0", [cand], invite={"key": k4, "machine_id": full_mid})
    check("ส่งคำขอเดิมซ้ำจากเครื่องเดิม → ไม่ถูกปัดตก บัญชียังเปิดใช้งาน (ไม่ถูกดึงกลับเป็นรออนุมัติ)",
          res.get("ok") and not res.get("rejected") and hub_members()["wichai"]["active"] == 1
          and full_mid.startswith(mid_d), str(res.get("rejected")))
    res = hub.sync_members(URL, TOKEN, "evil", "3.18.0", [dict(cand, password_hash="ab" * 32)],
                           invite={"key": k4, "machine_id": full_mid})
    check("คนถือรหัสร่วมใช้คีย์ที่ใช้แล้วเขียนทับรหัสผ่านไม่ได้",
          res.get("rejected") and hub_members()["wichai"]["password_hash"] == row["password_hash"], str(res.get("rejected")))
    admin_try = dict(cand, username="hacker", role="super_admin", password_hash="cd" * 32, salt="ef" * 16)
    lst = c.post("/api/hub/invites", json={"count": 2}).get_json()
    k5, k6 = lst["keys"]
    res = hub.sync_members(URL, TOKEN, "evil", "3.18.0", [admin_try], invite={"key": k5, "machine_id": "ab" * 16})
    check("คีย์เชิญใช้ตั้งตัวเองเป็น Super Admin ไม่ได้ และคีย์ไม่ถูกกิน",
          "hacker" not in hub_members() and res.get("rejected") == [{"username": "hacker", "reason": "auth"}]
          and not next(i for i in c.get("/api/hub/invites").get_json()["invites"]
                       if i["hint"] == hub.norm_invite(k5)[-4:])["used_at"], str(res.get("rejected")))
    res = hub.sync_members(URL, TOKEN, "bad", "3.18.0", [dict(cand, username="nomid", password_hash="cd" * 32)],
                           invite={"key": k5, "machine_id": ""})
    check("ไม่ส่งรหัสประจำเครื่อง → ปฏิเสธ", res.get("rejected") == [{"username": "nomid", "reason": "invite"}],
          str(res.get("rejected")))
    # รอบก่อนคีย์ถูกจดว่าใช้แล้วแต่แถวสมาชิกไม่ถูกเขียน (ศูนย์กลางล้มกลางคัน) → ส่งซ้ำต้องสร้างบัญชีได้ ไม่ใช่ 'คีย์ถูกใช้แล้ว'
    sheet = json.loads(STATE.read_text(encoding="utf-8"))
    inv_rows = sheet["sheets"]["invites"]["rows"]
    k5h = hub.invite_hash(k5)
    row5 = next(r for r in inv_rows if r and r[0] == k5h)
    row5[4], row5[5], row5[6] = "cd" * 16, "orphan", "2026-12-18T00:00:00"
    STATE.write_text(json.dumps(sheet), encoding="utf-8")
    res = hub.sync_members(URL, TOKEN, "retry2", "3.18.0", [dict(cand, username="orphan", password_hash="cd" * 32)],
                           invite={"key": k5, "machine_id": "cd" * 16})
    check("คีย์ถูกจดว่าใช้แล้วแต่ยังไม่มีบัญชี (รอบก่อนล้ม) → ส่งซ้ำจากเครื่อง+ชื่อเดิมสร้างบัญชีได้",
          not res.get("rejected") and hub_members().get("orphan", {}).get("active") == 1, str(res.get("rejected")))
    res = hub.invites_admin(URL, "wrong-hub-token-xxxxxxxx", ADMIN, op="list")
    check("ลายเซ็นผิด/ศูนย์กลางปฏิเสธ → รายงานตามจริง ไม่บอกว่า 'สคริปต์รุ่นเก่า'",
          res.get("ok") is False and not res.get("old_hub") and "ลายเซ็น" in res.get("error", ""), str(res))
    res = hub.sync_members(URL, TOKEN, "old-app", "3.17.6", [dict(cand, username="legacy", password_hash="cd" * 32)])
    hm = hub_members()
    check("คำขอแบบเดิมที่ไม่มีคีย์ (โปรแกรมรุ่นก่อน) → เป็นคำขอรออนุมัติตามเดิม ใช้งานไม่ได้จนกว่า Super Admin อนุมัติ",
          res.get("applied") == 1 and hm["legacy"]["pending"] == 1 and hm["legacy"]["active"] == 0, str(hm.get("legacy")))
    # ยกเลิกคีย์ที่ใช้แล้ว = ปลดเครื่องนั้นให้รับคีย์ใหม่ได้ (บัญชีเดิมไม่ถูกลบ)
    id2 = next(i["id"] for i in c.get("/api/hub/invites").get_json()["invites"] if i["username"] == "malee")
    c.post("/api/hub/invites/revoke", json={"id": id2})
    out = machine([{"op": "register", "u": "malee2", "p": "pass99", "invite": k6, "as": "again"}], "C")
    check("ยกเลิกคีย์ที่ใช้แล้ว → เครื่องนั้นรับคีย์ใหม่ได้ · บัญชีเดิมยังอยู่",
          out["again"][0] == 200 and hub_members()["malee"]["active"] == 1, str(out["again"]))

    print("ศูนย์กลางรุ่นเก่า / ติดต่อไม่ได้ / สิทธิ์")
    real = hub.sync_members
    hub.sync_members = lambda *a, **k: {"ok": True, "ver": "3.11.0", "members": [], "rejected": []}
    c.post("/api/logout")
    with db.get_conn() as conn:
        conn.execute("DELETE FROM auth_throttle")
    r = c.post("/api/register", json={"username": "oldhub", "password": "pass99", "password2": "pass99", "invite_key": k5})
    check("สคริปต์ศูนย์กลางรุ่นเก่า → บอกให้ผู้ดูแลอัปเดตสคริปต์ ไม่ส่งคำขอ", r.status_code == 503
          and (r.get_json() or {}).get("old_hub") is True and "3.18.0" in r.get_json().get("error", ""), str(r.get_json()))
    hub.sync_members = lambda *a, **k: {"ok": False, "error": "timed out"}
    with db.get_conn() as conn:
        conn.execute("DELETE FROM auth_throttle")
    r = c.post("/api/register", json={"username": "offline", "password": "pass99", "password2": "pass99", "invite_key": k5})
    check("ติดต่อศูนย์กลางไม่ได้ → 503 ไม่มีบัญชีค้างในเครื่อง", r.status_code == 503 and db.get_user_by_username("offline") is None)
    hub.sync_members = real
    check("ยังไม่เข้าสู่ระบบ → จัดการคีย์ไม่ได้", c.get("/api/hub/invites").status_code in (401, 403)
          and c.post("/api/hub/invites", json={"count": 1}).status_code in (401, 403))
    c.post("/api/login", json={"username": "somchai", "password": "pass99"})
    check("สมาชิกธรรมดา → จัดการคีย์ไม่ได้", c.get("/api/hub/invites").status_code == 403
          and c.post("/api/hub/invites", json={"count": 1}).status_code == 403
          and c.post("/api/hub/invites/revoke", json={"id": id3}).status_code == 403)
    c.post("/api/logout")

    print("สคริปต์รุ่นเก่ากับการจัดการคีย์ · โควตาคีย์")
    real_post = hub._post
    # สคริปต์รุ่นก่อน 3.18.0 ไม่รู้จักก้อน invites: รับเป็นก้อนตัวเลขแล้วสะท้อน kind กลับมา (ok:true ไม่มี invites)
    hub._post = lambda url, payload, tok, admin_token=None, timeout=None: {"ok": True, "ver": "3.11.0", "stored": 0,
                                                                          "kind": payload.get("kind")}
    try:
        for op, kw in (("list", {}), ("create", {"items": [{"key_hash": "ab" * 32, "hint": "ABCD"}]})):
            res = hub.invites_admin(URL, TOKEN, ADMIN, op=op, **kw)
            check(f"สคริปต์รุ่นเก่า + {op} คีย์ → บอกให้อัปเดตสคริปต์ (ไม่ใช่รายการว่าง/โควตาเต็ม)",
                  res.get("ok") is False and res.get("old_hub") is True and "3.18.0" in res.get("error", ""), str(res))
    finally:
        hub._post = real_post
    lst = hub.invites_admin(URL, TOKEN, ADMIN, op="list")["invites"]
    live = len([i for i in lst if not i["revoked"] and not i["used_at"]])
    cap = 2000                                           # MAX_INVITES ใน tools/hub_gas.js
    check("(เตรียม) โควตาในสคริปต์ = 2000", "var MAX_INVITES = 2000;" in (HERE.parent / "tools" / "hub_gas.js").read_text(encoding="utf-8"))
    n = 0

    def batch(k):
        nonlocal n
        items = [{"key_hash": hub.invite_hash(f"QUOTA{n + i:011d}"), "hint": "QQQQ", "label": "quota"} for i in range(k)]
        n += k
        return hub.invites_admin(URL, TOKEN, ADMIN, op="create", items=items)
    need = cap - 5 - live                                # เติมจนเหลือที่ว่าง 5 คีย์
    while need > 0:
        k = min(100, need)
        r = batch(k)
        if not (r.get("ok") and r.get("added") == k):
            check("(เตรียม) เติมคีย์จนเกือบเต็มโควตา", False, str(r)[:200])
            break
        need -= k
    before = len(hub.invites_admin(URL, TOKEN, ADMIN, op="list")["invites"])
    r = batch(10)
    after_list = hub.invites_admin(URL, TOKEN, ADMIN, op="list")["invites"]
    check("สร้างเกินโควตา → ปฏิเสธทั้งชุด บอกเหตุ และไม่มีคีย์ถูกเพิ่มแม้แต่คีย์เดียว",
          r.get("ok") is False and "โควตา" in r.get("error", "") and len(after_list) == before, f"{r} {before}->{len(after_list)}")
    for i in [x for x in after_list if x["label"] == "quota" and not x["revoked"]][:5]:
        hub.invites_admin(URL, TOKEN, ADMIN, op="revoke", invite_id=i["id"])
    r = batch(10)
    check("ยกเลิกคีย์ที่ไม่ใช้ → โควตาว่างคืน สร้างชุดใหม่ได้ครบ", r.get("ok") is True and r.get("added") == 10, str(r)[:200])
    r = batch(1)
    check("เต็มโควตาพอดีแล้ว → คีย์ถัดไปถูกปฏิเสธ", r.get("ok") is False, str(r)[:200])


def main():
    test_split()
    test_resplit_on_login_load()
    test_already_logged_in()
    test_chrome_min()
    test_sounds()
    test_frontend()
    test_invite_unit()
    server.hub._post = fake_post
    server._hub_kick = lambda *a, **k: None
    server.app.config["TESTING"] = True
    c = server.app.test_client()
    r = c.post("/api/setup", json={"username": "admin1", "password": "secret9", "password2": "secret9",
                                   "display_name": "แอดมิน", "hub_code": hub.make_connect_code(URL, TOKEN)})
    check("(เตรียม) ตั้งค่าเครื่อง Super Admin", r.status_code == 200, str(r.get_json()))
    test_settings_api(c)
    test_invites(c)
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
