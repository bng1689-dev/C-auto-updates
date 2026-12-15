#!/usr/bin/env python3
"""v3.17.0 — แบ่งจอ (โปรแกรมซ้าย · Chrome ขวา) + ธีม Liquid Glass ฉบับเกลา

  · engine.set_browser_window จัดตำแหน่ง/ขนาดหน้าต่าง Chrome จริงผ่าน DevTools ได้ และคืน False เมื่อทำไม่ได้
  · worker แบ่งจอเมื่อมีหน้าต่างโปรแกรม · จอแคบ/ไม่มีหน้าต่าง/หน้าต่างค้าง → ไม่แตะ Chrome และไม่ค้าง
  · ย่อโปรแกรมระหว่างค้น → Chrome กลับเต็มจอ
  · หน้าจอโปรแกรมมีธีมและสคริปต์ปฏิกิริยาครบชุดเดียว
"""
import os
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3170_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
from _app import APP, CHROME  # noqa: E402

from backend import server  # noqa: E402
import engine  # noqa: E402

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


def fake_worker(hook):
    o = types.SimpleNamespace(split_hook=hook, _split=None, _app_min=False, step_mode=False,
                              _page=object(), events=[], logs=[])
    o._ui = lambda e: o.events.append(e)
    o._log = lambda m: o.logs.append(m)
    return o


def test_worker_split():
    print("แบ่งจอใน worker")
    calls = []
    real = engine.set_browser_window
    engine.set_browser_window = lambda page, rect=None, state=None: calls.append((rect, state)) or True
    try:
        o = fake_worker(lambda: (960, 0, 960, 1040))
        W._split_screen(o, "PAGE")
        check("มีหน้าต่างโปรแกรม → ส่งพื้นที่ครึ่งขวาให้ Chrome", calls == [((960, 0, 960, 1040), None)], calls)
        check("จำไว้ว่าแบ่งจออยู่", o._split is True)

        W._minimize_for_run(o, force=True)
        check("ย่อโปรแกรม → ส่งเหตุการณ์ minimize", o.events == ["minimize"], o.events)
        check("ย่อโปรแกรม → Chrome กลับเต็มจอ", calls[-1] == (None, "maximized"), calls)
        check("หลังให้ Chrome เต็มจอแล้ว เลิกจำสถานะแบ่งจอ", o._split is False)

        calls.clear()
        o = fake_worker(lambda: None)
        W._split_screen(o, "PAGE")
        check("จอแคบเกินแบ่ง (hook คืน None) → ไม่แตะ Chrome", calls == [] and o._split is False, calls)

        o = fake_worker(None)
        W._split_screen(o, "PAGE")
        W._minimize_for_run(o, force=True)
        check("ไม่มีหน้าต่างโปรแกรม (โหมดเบราว์เซอร์) → ไม่แตะ Chrome", calls == [], calls)

        o = fake_worker(lambda: time.sleep(10))
        t0 = time.time()
        W._split_screen(o, "PAGE")
        check("หน้าต่างโปรแกรมค้าง → รอไม่เกิน ~3 วินาทีแล้วค้นต่อ", time.time() - t0 < 4.5 and calls == [],
              f"{time.time() - t0:.1f}s")

        def boom():
            raise RuntimeError("window gone")
        o = fake_worker(boom)
        W._split_screen(o, "PAGE")
        check("hook ผิดพลาด → ไม่ล้ม ไม่แตะ Chrome", calls == [] and o._split is False, calls)
    finally:
        engine.set_browser_window = real


def test_real_chrome():
    print("จัดหน้าต่าง Chromium จริงผ่าน DevTools")
    from playwright.sync_api import sync_playwright
    prof = TEST_DATA / "prof"
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(prof), executable_path=CHROME, headless=True,
                                                   args=["--no-first-run"])
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            ok = engine.set_browser_window(page, rect=(100, 50, 900, 700))
            cdp = ctx.new_cdp_session(page)
            wid = cdp.send("Browser.getWindowForTarget")["windowId"]
            b = cdp.send("Browser.getWindowBounds", {"windowId": wid})["bounds"]
            check("ตั้งตำแหน่ง/ขนาดได้", ok and (b["left"], b["top"], b["width"], b["height"]) == (100, 50, 900, 700), b)
            ok = engine.set_browser_window(page, state="normal")
            check("สั่งสถานะหน้าต่างได้", ok)
            ctx.close()
        finally:
            try:
                ctx.close()
            except Exception:
                pass
    check("หน้าที่ปิดไปแล้ว → คืน False ไม่โยน error", engine.set_browser_window(page, rect=(0, 0, 800, 600)) is False)


def test_frontend():
    print("หน้าจอโปรแกรม")
    html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
    check("ธีม Liquid Glass มีชุดเดียว", html.count("ธีม Liquid Glass (สไตล์ iOS 26)") == 1)
    check("ฉบับเกลา v3.17.0 อยู่ในธีม", "v3.17.0: เกลาให้ประณีต" in html)
    check("สคริปต์ปฏิกิริยามีชุดเดียว", html.count('<script id="lg-react">') == 1)
    # v3.17.2: เพิ่มชุด override ธีม Aether (<style id="theme-aether-glass">) ได้อีกหนึ่งชุด ต่อท้ายก่อน </head>
    first_close = html.index("</style>")
    check("ธีมอยู่ก่อน </style> แรก (มีชุด override Aether เพิ่มได้ชุดเดียว)",
          html.index("v3.17.0: เกลา") < first_close
          and (html.count("</style>") == 1
               or (html.count("</style>") == 2 and html.count('<style id="theme-aether-glass">') == 1
                   and html.index('<style id="theme-aether-glass">') > first_close)))
    check("ทุกเอฟเฟกต์เคารพการลดการเคลื่อนไหว", html.count("prefers-reduced-motion") >= 3)
    style = html[:html.index("</style>")]
    check("พื้นทึบเพื่อการเข้าถึงอยู่หลังชั้นกระจกทุกชั้น (ชนะเสมอ)",
          style.rindex("prefers-reduced-transparency") > style.rindex("v3.17.0: ตอบสนอง")
          and style.rindex("prefers-reduced-transparency") > style.rindex("v3.17.0: เกลา"))
    js = html[html.index('<script id="lg-react">'):]
    check("แสงตามเมาส์ฟังการเปลี่ยนค่าลดการเคลื่อนไหวระหว่างเปิดโปรแกรม", "addEventListener(\"change\"" in js and "mq.matches" in js)
    src = (APP / "desktop.py").read_text(encoding="utf-8")
    check("desktop.py ต่อ split_hook ให้ worker", "server.manager.split_hook = _make_split_hook(win)" in src)
    check("โหมดเบราว์เซอร์ล้าง split_hook", "server.manager.split_hook = None" in src)


def main():
    test_worker_split()
    test_real_chrome()
    test_frontend()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
