#!/usr/bin/env python3
"""v3.17.5 — เว็บ CRIMES เด้ง 'Loading chunk N failed': ระบบกด 'ยืนยัน' · ล้างแคช · โหลดหน้าใหม่เอง

หน้าจำลองบน Chromium จริง: ครั้งแรกเด้งกล่องข้อผิดพลาด ครั้งที่สองขึ้นหน้าเข้าสู่ระบบปกติ
"""
import http.server
import threading
import time

from _app import CHROME  # noqa: F401,E402

import engine  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

PASS = FAIL = 0
PORT = 8825
HITS = {"n": 0}

# ปุ่ม 'ยืนยัน' ล่อวางไว้ 'ก่อน' กล่องข้อผิดพลาด (ปู่ของปุ่มล่อคือ body ซึ่งมีข้อความ chunk error อยู่ด้วย — รีวิว PR #53)
BROKEN = """<html><body><div><button onclick="sessionStorage.ok='wrong'">ยืนยัน</button></div>
<div class="err-box"><div>Loading chunk 7 failed.
(error: https://bdasearch.crimespolice.com/bdasearch/7-es2015.x.js)</div>
<button onclick="sessionStorage.ok='popup';this.parentElement.remove()">ยืนยัน</button></div></body></html>"""
TWICE = {"n": 0}
AGAIN = {"n": 0}      # /again: กล่องเด้งซ้ำขณะยังอยู่ในช่วงเว้น 45 วิ → ต้องรอครบแล้วแก้ ไม่ค้นทับกล่อง      # /twice: กล่องเด้งซ้ำหลังโหลดใหม่ครั้งแรก → ต้องโหลดใหม่ 2 ครั้งในชุดเดียว
OK = "<html><body><h1>CRIMES Search</h1><input id=user></body></html>"
# v3.17.5: เว็บหลังเข้าสู่ระบบ — 'ออกจากระบบ' ซ่อนในเมนูผู้ใช้บนแถบหัวเว็บ (มีไอคอนข้างคำ) · ในหน้ามีการ์ด profile ล่อไว้
PAGES = {
    "/app": """<html><body><nb-layout-header style="display:block">
<nb-user style="display:block" onclick="document.getElementById('m').style.display='block'">ผู้ใช้</nb-user>
<ul id="m" style="display:none"><li><a href="/login"><span>exit_to_app</span> ออกจากระบบ</a></li></ul>
</nb-layout-header><div class="profile-card" onclick="sessionStorage.bad='profile'">ข้อมูลบุคคล ออกจากระบบ ทะเบียน
ประวัติ รายละเอียดคดีทั้งหมดของบุคคลนี้ยาวมากเกินสี่สิบตัวอักษร</div></body></html>""",
    "/login": "<html><body><h1>CRIMES Search</h1><input type=password></body></html>",
}


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in PAGES:        # หน้าจำลองสำหรับทดสอบการออกจากระบบ (v3.17.5)
            body = PAGES[self.path].encode()
        elif self.path == "/twice":
            TWICE["n"] += 1
            body = (BROKEN if TWICE["n"] <= 2 else OK).encode()
        elif self.path == "/again":
            AGAIN["n"] += 1
            body = (BROKEN if AGAIN["n"] == 1 else OK).encode()
        elif self.path == "/stuck":
            body = BROKEN.encode()
        elif self.path != "/":        # favicon ฯลฯ ไม่นับเป็นการโหลดหน้า
            self.send_response(404)
            self.end_headers()
            return
        else:
            HITS["n"] += 1
            body = (BROKEN if HITS["n"] == 1 else OK).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    logs = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch()
        page = b.new_page()
        page.goto(f"http://127.0.0.1:{PORT}/")
        sent = []
        real_cdp = page.context.new_cdp_session

        def spy_cdp(pg):
            s = real_cdp(pg)
            real_send = s.send
            s.send = lambda m, params=None: (sent.append(m), real_send(m, params))[1]
            return s
        page.context.new_cdp_session = spy_cdp
        got = engine.dismiss_announcement(page, note=logs.append)
        check("ล้างแคชผ่าน CDP (Network.clearBrowserCache)", "Network.clearBrowserCache" in sent, str(sent))
        check("เจอ 'Loading chunk failed' แล้วคืน True", got is True)
        check("โหลดหน้าใหม่แล้วได้หน้าปกติ", page.locator("#user").count() == 1 and HITS["n"] == 2,
              f"hits={HITS['n']}")
        check("กด 'ยืนยัน' ในกล่องข้อผิดพลาด (ไม่ใช่ปุ่มอื่นบนหน้า)", page.evaluate("sessionStorage.ok") == "popup",
              str(page.evaluate("sessionStorage.ok")))
        check("แจ้งในบันทึก", any("Loading chunk failed" in m for m in logs), str(logs))
        check("หน้าปกติไม่ถูกโหลดซ้ำ", engine.recover_chunk_error(page) is False and HITS["n"] == 2)
        # กล่องเด้งซ้ำหลังโหลดใหม่ครั้งแรก: ชุดเดียวต้องโหลดใหม่ได้ครบ 2 ครั้ง (เว้น 45 วิ ตรวจนอกวงลองซ้ำ)
        engine._CHUNK_LAST[0] = 0.0
        page.goto(f"http://127.0.0.1:{PORT}/twice")
        got2 = engine.recover_chunk_error(page, note=logs.append)
        check("ต้องโหลดใหม่ 2 ครั้ง: ลองครบทั้งสองครั้งแล้วได้หน้าปกติ",
              got2 is True and TWICE["n"] == 3 and page.locator("#user").count() == 1, f"loads={TWICE['n']}")
        # ช่วงเว้น 45 วิ: เจอกล่องแต่ห้ามกดปิดทิ้ง และไม่โหลดหน้าใหม่
        page.goto(f"http://127.0.0.1:{PORT}/stuck")
        page.evaluate("sessionStorage.removeItem('ok')")
        got3 = engine.recover_chunk_error(page, note=logs.append)
        check("ช่วงเว้น 45 วิ: ไม่กดปิดกล่อง · คืน False",
              got3 is False and page.evaluate("sessionStorage.ok") is None
              and page.get_by_text("Loading chunk 7 failed").count() == 1)
        # กล่องเด้งซ้ำในช่วงเว้น (เหลือ ~3 วิ): settle_chunk_error ต้องรอจนครบแล้วแก้ ก่อนให้ค้นต่อ
        engine._CHUNK_LAST[0] = time.time() - 42
        page.goto(f"http://127.0.0.1:{PORT}/again")
        page.evaluate("sessionStorage.removeItem('ok')")
        t0 = time.time()
        ready = engine.settle_chunk_error(page, note=logs.append)
        took = time.time() - t0
        check("กล่องเด้งซ้ำช่วงเว้น 45 วิ: รอครบแล้วแก้ หน้าพร้อมก่อนค้น",
              ready is True and took >= 2.5 and AGAIN["n"] == 2 and page.locator("#user").count() == 1
              and not engine.chunk_popup_open(page), f"ready={ready} took={took:.1f}s loads={AGAIN['n']}")
        check("กล่องเด้งซ้ำ: กด 'ยืนยัน' ในกล่องที่ถูกต้อง", page.evaluate("sessionStorage.ok") == "popup")
        engine._CHUNK_LAST[0] = time.time()
        page.goto(f"http://127.0.0.1:{PORT}/stuck")
        check("กล่องค้างเกินเวลารอ → คืน False (ผู้เรียกไม่ค้นทับกล่อง)",
              engine.settle_chunk_error(page, max_wait=1) is False)
        # v3.17.5: ออกจากระบบผ่านเมนูผู้ใช้ — ต้องไม่กดการ์ดข้อมูลบุคคล
        page.goto(f"http://127.0.0.1:{PORT}/app")
        out = engine.logout_crimes(page, note=logs.append)
        check("ออกจากระบบผ่านเมนูผู้ใช้แล้วกลับหน้าเข้าสู่ระบบ", out is True and "/login" in page.url, page.url)
        check("ไม่กดการ์ดข้อมูลบุคคลที่มีคำว่าออกจากระบบ", page.evaluate("sessionStorage.bad") is None)
        b.close()
    srv.shutdown()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


raise SystemExit(main())
