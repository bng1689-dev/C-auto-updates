#!/usr/bin/env python3
"""v3.17.6 — ป้องกันก่อนเกิด: ล้างแคชและไม่ให้เว็บติดตั้ง Service Worker ทุกครั้งที่เปิด Chrome (กัน 'Loading chunk failed')
· โหมดผ่อนความเร็วหลังเว็บตอบ 503 (ช้าลง + โควตา 40 รายชื่อต่อ 9 นาที นาน 30 นาที แล้วกลับเป็นปกติเอง)

ส่วนที่เปิดเบราว์เซอร์จริงมีข้อเดียว: ตรวจว่า Chromium ยอมรับ service_workers='block' และเว็บลงทะเบียน Service Worker ไม่ได้
"""
import http.server
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3176_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "uploads")
from _app import CHROME  # noqa: E402

import engine  # noqa: E402
import worker  # noqa: E402

PASS = FAIL = 0
PORT = 8826


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


class FakeCDP:
    def __init__(self, sent):
        self.sent = sent

    def send(self, m, params=None):
        self.sent.append(m)

    def detach(self):
        self.sent.append("detach")


class FakeCtx:
    def __init__(self, sent, pages=1):
        self.pages = [object()] * pages
        self.sent = sent
        self.new_pages = 0

    def new_cdp_session(self, page):
        return FakeCDP(self.sent)

    def new_page(self):
        self.new_pages += 1

    def add_init_script(self, js):
        pass


def test_launch_options():
    print("เปิด Chrome: ไม่ให้เว็บติดตั้ง Service Worker + ล้างแคชก่อนเข้าเว็บ")
    seen, sent = {}, []

    class Chromium:
        def launch_persistent_context(self, **kw):
            seen.update(kw)
            return FakeCtx(sent)

    class P:
        chromium = Chromium()
    orig = (engine.kill_profile_browsers, engine.clean_profile_lock)
    engine.kill_profile_browsers = engine.clean_profile_lock = lambda *a, **k: None
    try:
        ctx = engine.launch_browser(P())
    finally:
        engine.kill_profile_browsers, engine.clean_profile_lock = orig
    check("service_workers='block' (กันหน้าเว็บรุ่นเก่าค้างใน Service Worker)", seen.get("service_workers") == "block",
          str(seen.get("service_workers")))
    check("ล้างแคช HTTP ผ่าน CDP ทุกครั้งที่เปิด Chrome", sent[:1] == ["Network.clearBrowserCache"], str(sent))
    check("ล้างเฉพาะแคช ไม่แตะคุกกี้/การเข้าสู่ระบบ", not any("Cookie" in m or "Storage" in m for m in sent), str(sent))
    check("ไม่เปิดแท็บเพิ่มเอง", ctx.new_pages == 0)
    empty = FakeCtx([], pages=0)
    check("ไม่มีแท็บ → ข้ามการล้างแคช ไม่เปิดแท็บใหม่", engine.fresh_site_cache(empty) is False and empty.new_pages == 0)


def test_calm_mode():
    print("โหมดผ่อนความเร็วหลังเจอ 503 (นาฬิกาจำลอง)")
    m = worker.RunManager()
    m.state = "running"
    clk = [50_000.0]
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
        check("ปกติ: โควตา 70 · ตัวคูณหน่วง 1.0", m._batch_limit() == 70 and engine.CALM_FACTOR == 1.0)
        m._enter_calm()
        check("เจอ 503 → โควตา 40 ต่อ 9 นาที · หน่วงช้าลง 1.6 เท่า",
              m._batch_limit() == 40 and engine.CALM_FACTOR == engine.CALM_SLOWDOWN == 1.6)
        check("ระดับความเร็วที่ผู้ใช้ตั้งไม่ถูกแตะ", engine.DELAY_FACTOR == engine.SPEED_FACTORS[engine.CURRENT_SPEED])
        n = 0
        while not rests and n < 80:
            m._throttle_batch()
            n += 1
        check("ระหว่างผ่อนความเร็ว: ค้นได้ 40 รายชื่อแล้วพัก", n == 41 and len(rests) == 1, f"n={n} rests={rests}")
        clk[0] += 20 * 60
        m._enter_calm()                                     # เจอ 503 อีก → นับ 30 นาทีใหม่
        clk[0] += 20 * 60
        check("เจอ 503 ซ้ำ → ยืดเวลา (ผ่าน 20 นาทีหลังครั้งล่าสุดยังผ่อนอยู่)", m._batch_limit() == 40)
        clk[0] += 11 * 60
        check("ครบ 30 นาทีโดยไม่เจอ 503 → กลับเป็นปกติเอง", m._batch_limit() == 70 and engine.CALM_FACTOR == 1.0)
        check("บันทึกการทำงานบอกทั้งตอนเข้าและออกโหมด",
              any("เข้าโหมดผ่อนความเร็ว" in x for x in m.log_lines) and any("กลับไปค้นความเร็วปกติ" in x for x in m.log_lines))
    finally:
        worker.time.time, worker.random.uniform = orig_time, orig_uni
        engine.set_calm(False)


def test_sleep_uses_calm():
    print("ทุกจังหวะหน่วงคูณตัวคูณผ่อนความเร็ว")
    got = []
    orig = (engine.time.sleep, engine.random.random, engine.random.triangular)
    engine.time.sleep = got.append
    engine.random.random = lambda: 0.99                    # ไม่สุ่มเว้นจังหวะยาว
    engine.random.triangular = lambda lo, hi, mode: 1.0
    try:
        engine.sleep_range(1.0, 1.0)
        engine.set_calm(True)
        engine.sleep_range(1.0, 1.0)
    finally:
        engine.set_calm(False)
        engine.time.sleep, engine.random.random, engine.random.triangular = orig
    base = engine.DELAY_FACTOR
    check("sleep_range ช้าลง 1.6 เท่าระหว่างผ่อนความเร็ว",
          len(got) == 2 and abs(got[0] - base) < 1e-9 and abs(got[1] - base * 1.6) < 1e-9, str(got))


# หน้าเว็บพยายามติดตั้ง Service Worker ที่ตอบ /data เองแทนเซิร์ฟเวอร์ (แบบเดียวกับที่เก็บหน้าเว็บรุ่นเก่าไว้)
SW_PAGE = b"""<html><body><script>
navigator.serviceWorker.register('/sw.js').catch(() => {});
</script></body></html>"""
SW_JS = (b"self.addEventListener('install', e => self.skipWaiting());"
         b"self.addEventListener('activate', e => e.waitUntil(clients.claim()));"
         b"self.addEventListener('fetch', e => { if (e.request.url.endsWith('/data')) "
         b"e.respondWith(new Response('from-sw')); });")


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body, ctype = {"/sw.js": (SW_JS, "text/javascript"),
                       "/data": (b"from-server", "text/plain")}.get(self.path, (SW_PAGE, "text/html"))
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_real_chromium():
    print("Chromium จริง: เปิดด้วย service_workers='block' แล้ว Service Worker ไม่ได้ควบคุมหน้าเว็บ")
    from playwright.sync_api import sync_playwright
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    prof = TEST_DATA / "profile"
    try:
        with sync_playwright() as p:
            kw = dict(user_data_dir=str(prof), headless=True, service_workers="block")
            if CHROME:
                kw["executable_path"] = CHROME
            ctx = p.chromium.launch_persistent_context(**kw)
            ok = engine.fresh_site_cache(ctx)
            page = ctx.pages[0]
            page.goto(f"http://127.0.0.1:{PORT}/")
            time.sleep(2)                                  # ให้เวลา Service Worker (ถ้ามี) ติดตั้งและเข้าคุมหน้า
            page.reload()
            time.sleep(1)
            data = page.evaluate("fetch('/data').then(r => r.text())")
            ctrl = page.evaluate("!!navigator.serviceWorker.controller")
            ctx.close()
    finally:
        srv.shutdown()
    check("ล้างแคชผ่าน CDP บน Chromium จริงได้", ok is True)
    check("Service Worker ไม่ได้คุมหน้าเว็บ — ทุกคำขอไปถึงเซิร์ฟเวอร์ (ไม่ได้ไฟล์ค้างรุ่นเก่า)",
          data == "from-server" and ctrl is False, f"data={data} controller={ctrl}")


def main():
    test_launch_options()
    test_calm_mode()
    test_sleep_uses_calm()
    test_real_chromium()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
