#!/usr/bin/env python3
"""v3.17.3 — ธีม Dark Glassmorphism ตามแบบ Aether Analytics: กล่องกระจกใส + ลูกบอลแสงเบลอใต้การ์ด

เจ้าของสั่ง: พื้น #080C14 · ลูกบอลแสงเบลอ blur(120px) เขียวอมฟ้าและม่วงวางใต้การ์ด · การ์ดกระจก bg-white/5
backdrop-blur-md border-white/10 rounded-2xl เงาในนุ่ม · ขอบกระจก rgba(255,255,255,0.1) · ตัวอักษรขาวคม ป้ายเทาหม่น
· เขียว #2DD4BF = ค่าบวก/กราฟ · คราม #818CF8 = ข้อมูลรอง

ตรวจสองชั้น: ข้อความ CSS ในไฟล์ และค่าที่ Chromium คำนวณจริงบนหน้าจอ (ความใส/เบลอ/ขอบ/มุม/ลูกบอลแสง)
"""
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3173_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "uploads")
from _app import APP, CHROME  # noqa: E402

from backend import server  # noqa: E402

PASS = FAIL = 0
PORT = 8823


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def theme_css():
    html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
    th = html[html.index('<style id="theme-aether-glass">'):]
    return html, th[:th.index("</style>")]


def test_static():
    print("CSS ธีม (ข้อความในไฟล์)")
    html, th = theme_css()
    check("ชุดธีมมีชุดเดียว อยู่ก่อน </head> และหลังชุดหลัก",
          html.count('<style id="theme-aether-glass">') == 1
          and html.index("</style>") < html.index('<style id="theme-aether-glass">') < html.index("</head>"))
    check("พื้นน้ำเงินดำ #080C14 · ปิด mesh เดิมของ body/หน้าเข้าสู่ระบบ",
          "html{background:#080c14}" in th and "--bg:#080c14" in th
          and "html body,html body #screen-auth,html body .login-body{background:transparent!important" in th)
    check("ลูกบอลแสง: body::before/::after คงที่ใต้เนื้อหา (z-index:-1) · ไม่รับเมาส์ · เบลอในไล่สี (ไม่ใช้ filter ทั้งจอ)",
          "html body::before,html body::after{" in th and "position:fixed" in th and "z-index:-1" in th
          and "pointer-events:none" in th and not re.search(r"[;{]\s*(-webkit-)?filter\s*:[^;}]*blur\(\s*120px", th)
          and th.count("radial-gradient(circle 560px") == 2)
    check("ลูกบอลแสงสีเขียวอมฟ้า + ม่วง/คราม",
          "rgba(45,212,191," in th and "rgba(16,185,129," in th
          and "rgba(139,92,246," in th and "rgba(129,140,248," in th)
    check("กระจกการ์ด: เนื้อขาว ~5% · blur 12px · ขอบ rgba(255,255,255,.10) · มุม 16px · เงาใน",
          "--ag-glass:linear-gradient(180deg,rgba(255,255,255,.075),rgba(255,255,255,.035)" in th
          and "--ag-blur:blur(12px)" in th and "--ag-edge:rgba(255,255,255,.10)" in th
          and "border-radius:16px!important" in th and "inset 0 1px 0 rgba(255,255,255,.10)" in th)
    check("ไม่มีพื้นการ์ดทึบของรุ่นก่อน (rgba(11,16,28,.64) / blur 22px)",
          "rgba(11,16,28,.64)" not in th and "blur(22px)" not in th)
    check("สีรอง = คราม #818CF8 (ตัวแปร · โลโก้ · กราฟ) · เขียว #2DD4BF = สีหลัก",
          "--acc2:#818cf8" in th and "--acc:#2dd4bf" in th and "stop-color:#818cf8" in th
          and 'grad.addColorStop(1,"#8b8cff")' in html and 'ctx.fillStyle="#818cf8"' in html
          and '"#8b5cf6"' not in html[html.index("</head>"):])
    check("ป้ายเทาหม่น #94a3b8 · ตัวเลข KPI ขาว #f8fafc",
          "--mut:#94a3b8" in th and "-webkit-text-fill-color:#f8fafc!important" in th)
    check("ป๊อปอัปเข้มกว่าการ์ดเพื่อให้อ่านง่าย", "html body .modal-box{" in th and "blur(24px)" in th)
    check("ลดความโปร่งใส/คอนทราสต์สูง → การ์ดทึบ ไม่มีลูกบอลแสง (ชุดสุดท้ายของธีม)",
          th.rstrip().endswith("}") and th.rfind("@media (prefers-reduced-transparency:reduce)") > th.rfind("[data-scroll-reveal]")
          and "html body::before,html body::after{display:none}" in th and "background:#111a29!important" in th)
    check("will-change เฉพาะช่วงก่อนเผย (หลังเผยไม่ค้างชั้นแยก)",
          "[data-scroll-reveal]:not(.is-revealed){will-change:opacity,transform}" in th)


def _rgba(s):
    m = re.search(r"rgba?\(([^)]*)\)", s or "")
    if not m:
        return None
    parts = [float(x) for x in m.group(1).replace("/", ",").split(",") if x.strip()]
    return parts + [1.0] * (4 - len(parts))


def test_rim():
    print("ขอบกระจกสะท้อนแสง · ไอคอน/กราฟสด · ตัวอักษรเงา")
    html, th = theme_css()
    check("ขอบสะท้อนแสง: ::before ไล่ขาวสว่างมุมบนซ้าย→ล่างขวา แสดงเฉพาะขอบ (mask) ไม่รับเมาส์",
          "html body .card::before,html body .tile::before,html body .team-card::before{" in th
          and "rgba(255,255,255,.75)" in th and "mask-composite:xor" in th and "pointer-events:none;z-index:2" in th)
    check("ไอคอนช่องสถิติสีสด + เรืองแสงทุกสี", all(f"html body .tile-ic.{c}{{" in th for c in ("blue","green","amber","red","gray"))
          and "text-shadow:0 0 10px currentColor" in th)
    check("กราฟสีสดขึ้น: เส้นหนา 3 · เงาเรือง 18 · โดนัทสีสด",
          'ctx.lineWidth = 3;' in html and 'ctx.shadowBlur = 18;' in html and 'color:"#00f5a0"' in html and 'color:"#ff3b5c"' in html)
    check("ตัวเลข/หัวข้อขาวเงาสว่าง", "linear-gradient(180deg,#ffffff 35%,#d6e4ff)" in th and "text-shadow:0 0 14px rgba(255,255,255,.30)" in th)
    check("ลดความโปร่งใส → ไม่มีขอบสะท้อนแสง",
          "html body .card::before,html body .tile::before,html body .team-card::before{display:none}" in th)


def test_browser():
    print("ค่าที่ Chromium คำนวณจริง")
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    threading.Thread(target=lambda: server.app.run(port=PORT, threaded=True, use_reloader=False),
                     daemon=True).start()
    time.sleep(1.0)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=CHROME, headless=True)
        page = b.new_page(viewport={"width": 1366, "height": 860})
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(f"http://127.0.0.1:{PORT}", wait_until="domcontentloaded")
        page.wait_for_selector("#authSetupBox:not(.hidden)", timeout=8000)
        lc = page.evaluate("""()=>{const c=getComputedStyle(document.querySelector('.login-card'));
            return {bf:c.backdropFilter||c.webkitBackdropFilter, auth:getComputedStyle(document.getElementById('screen-auth')).backgroundColor}}""")
        check("หน้าเข้าสู่ระบบ: การ์ดกระจก blur 12px และพื้นหน้าโปร่งให้ลูกบอลแสงผ่าน",
              "blur(12px)" in (lc["bf"] or "") and (_rgba(lc["auth"]) or [0, 0, 0, 1])[3] == 0, str(lc))
        page.fill("#suUser", "admin1")
        page.fill("#suName", "แอดมิน")
        page.fill("#suPw", "secret9")
        page.fill("#suPw2", "secret9")
        page.click("#authSetupForm button[type=submit]")
        page.wait_for_selector("#screen-app:not(.hidden)", timeout=8000)
        page.wait_for_timeout(900)
        r = page.evaluate("""()=>{
            const t=document.querySelector('#view-dashboard .tile'), c=getComputedStyle(t);
            const b=getComputedStyle(document.body,'::before'), a=getComputedStyle(document.body,'::after');
            return {bgImg:c.backgroundImage, bf:c.backdropFilter||c.webkitBackdropFilter, bc:c.borderTopColor,
                    bw:c.borderTopWidth, rad:c.borderTopLeftRadius, sh:c.boxShadow,
                    html:getComputedStyle(document.documentElement).backgroundColor,
                    body:getComputedStyle(document.body).backgroundColor,
                    bF:b.filter, bP:b.position, bZ:b.zIndex, bPE:b.pointerEvents, bImg:b.backgroundImage,
                    aF:a.filter, aImg:a.backgroundImage,
                    side:getComputedStyle(document.querySelector('.sidebar')).backdropFilter}}""")
        alphas = [float(x) for x in re.findall(r"rgba\(255, 255, 255, ([0-9.]+)\)", r["bgImg"])]
        check("การ์ด KPI: พื้นขาวใส 3–8% (ไม่ทึบ)", alphas and all(0.02 <= x <= 0.08 for x in alphas), r["bgImg"])
        check("การ์ด KPI: backdrop blur 12px", "blur(12px)" in (r["bf"] or ""), r["bf"])
        bc = _rgba(r["bc"])
        check("การ์ด KPI: ขอบกระจกบาง 1px สีขาวโปร่ง (0.10–0.16)", r["bw"] == "1px" and bc and bc[:3] == [255, 255, 255]
              and 0.09 <= bc[3] <= 0.161, f'{r["bw"]} {r["bc"]}')
        check("การ์ด KPI: มุม 16px + เงาใน (inset)", r["rad"] == "16px" and "inset" in r["sh"], f'{r["rad"]} {r["sh"]}')
        check("พื้นหน้า = rgb(8, 12, 20) · body โปร่ง", r["html"] == "rgb(8, 12, 20)"
              and (_rgba(r["body"]) or [0, 0, 0, 1])[3] == 0, f'{r["html"]} {r["body"]}')
        check("ลูกบอลแสง ::before/::after: fixed · z-index -1 · ไม่รับเมาส์ · มีสี · ไม่มี filter (ไม่ถ่วงเฟรม)",
              r["bF"] == "none" and r["aF"] == "none" and r["bP"] == "fixed" and r["bZ"] == "-1"
              and r["bPE"] == "none" and "radial-gradient" in r["bImg"] and "radial-gradient" in r["aImg"], str(r))
        check("เมนูซ้ายเป็นกระจกใส (blur 12px)", "blur(12px)" in (r["side"] or ""), r["side"])
        # กระจกต้อง 'ดูดสี' จากลูกบอลแสงจริง: พิกเซลในการ์ดใต้ลูกบอลเขียวมีเขียว > แดง ชัดเจน
        png = page.locator("#view-dashboard .tile").first.screenshot()
        # อ่านพิกเซลด้วย canvas ของ Chromium เอง (ไม่พึ่ง Pillow) — ภาพหน้าจอจริงของการ์ด
        import base64
        px = page.evaluate("""async (u)=>{const im=new Image(); im.src=u; await im.decode();
            const c=document.createElement('canvas'); c.width=im.width; c.height=im.height;
            const x=c.getContext('2d'); x.drawImage(im,0,0); const out=[];
            for(const fx of [.55,.7,.85]) for(const fy of [.25,.8]){
              const d=x.getImageData(Math.floor(im.width*fx),Math.floor(im.height*fy),1,1).data; out.push([d[0],d[1],d[2]]);}
            return out}""", "data:image/png;base64," + base64.b64encode(png).decode())
        g = sum(p[1] for p in px) / len(px)
        rr = sum(p[0] for p in px) / len(px)
        check("กระจกดูดสีลูกบอลแสง: เนื้อการ์ด KPI แรกอมเขียว (G > R + 12)", g > rr + 12, str(px))
        b.close()
        real = [e for e in errs if "favicon" not in e]
        check("ไม่มี JavaScript error", not real, str(real))


def main():
    test_static()
    test_rim()
    test_browser()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
