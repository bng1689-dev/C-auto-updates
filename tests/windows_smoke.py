#!/usr/bin/env python3
"""ตรวจบน Windows จริง (รันใน CI windows-latest ด้วย Python ของชุดติดตั้งที่เพิ่งติดตั้ง) — ไม่อยู่ใน run_all

    <ที่ติดตั้ง>\\runtime\\python.exe tests\\windows_smoke.py <ที่ติดตั้ง>\\app

ตรวจสิ่งที่เครื่อง Linux ทดสอบไม่ได้ (v3.18.0):
  • โปรแกรมที่ติดตั้งแล้ว import ได้ · รหัสประจำเครื่องมาจาก MachineGuid · เสียงกระดิ่ง/เสียงประกาศเรียกผ่าน winsound ไม่ล้ม
  • หน้าต่างโปรแกรมจริง (pywebview) + Chromium จริง: แบ่งจอครึ่งละเท่ากัน วัดกรอบที่มองเห็นจริงจาก DWM
  • อ่าน/สั่งสถานะหน้าต่าง Chromium ผ่าน DevTools: ย่อ → อ่านได้ว่า minimized → คืน
"""
import ctypes
import os
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

APP = Path(sys.argv[1]).resolve()
EXPECT_DPI = int(sys.argv[2]) if len(sys.argv) > 2 else 0      # 120 = 125% · 144 = 150% (0 = ไม่ตรวจ)
os.environ["CRIMES_DATA_DIR"] = tempfile.mkdtemp(prefix="crimes_win_smoke_")
os.environ["CRIMES_UPLOAD_DIR"] = tempfile.mkdtemp(prefix="crimes_win_smoke_up_")
os.environ["CRIMES_NO_DEFAULT_HUB"] = "1"            # ห้ามยิงศูนย์กลางจริงจาก CI
for p in (str(APP), str(APP / "backend")):
    sys.path.insert(0, p)

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [ok] {name}", flush=True)
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}", flush=True)


def frame_rect(hwnd):
    """กรอบหน้าต่างที่ 'มองเห็นจริง' (DWM extended frame bounds) หน่วยพิกเซลจริง"""
    r = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r))
    return r.left, r.top, r.right, r.bottom


def work_area_of(hwnd):
    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]
    u32 = ctypes.windll.user32
    u32.MonitorFromWindow.restype = ctypes.c_void_p
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    u32.GetMonitorInfoW(ctypes.c_void_p(u32.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)), ctypes.byref(mi))
    w = mi.rcWork
    return w.left, w.top, w.right, w.bottom


def chrome_hwnds(pids):
    u32 = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _l):
        pid = ctypes.c_ulong()
        u32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        cls = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(ctypes.c_void_p(hwnd), cls, 64)
        if cls.value == "Chrome_WidgetWin_1" and u32.IsWindowVisible(ctypes.c_void_p(hwnd)) and pid.value in pids:
            r = wintypes.RECT()
            u32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(r))
            if r.right - r.left > 300:
                out.append(hwnd)
        return True
    u32.EnumWindows(cb, 0)
    return out


def main_checks(window, done):
    try:
        import auth
        import engine
        import worker
        print("โปรแกรมที่ติดตั้ง", flush=True)
        check("VERSION = 3.18.x", (APP / "VERSION").read_text(encoding="utf-8").strip().startswith("3.18."))
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            guid = str(winreg.QueryValueEx(k, "MachineGuid")[0]).strip().lower()
        import hashlib
        want = hashlib.sha256(("crimes-machine-v1:" + guid).encode("utf-8")).hexdigest()[:32]
        check("รหัสประจำเครื่องมาจาก MachineGuid ของ Windows (ไม่ตกไปใช้ install_id)", auth.machine_id() == want,
              auth.machine_id())
        vp = worker.voice_path()
        check("มีไฟล์เสียงประกาศในชุดที่ติดตั้ง", vp is not None and vp.stat().st_size > 100000, str(vp))
        import winsound  # noqa: F401
        t0 = time.time()
        ok = worker._play_sounds([worker._bell_wav("desk")])
        print(f"    (เล่นกระดิ่งผ่าน winsound: {'ออกเสียงได้' if ok else 'เครื่อง CI ไม่มีอุปกรณ์เสียง'} · {time.time() - t0:.1f} วิ)")
        check("เรียก winsound เล่นกระดิ่งแล้วไม่ล้ม ไม่ค้าง", time.time() - t0 < 10)
        check("ring_bell / announce_session_end ทำงานได้บน Windows", worker.ring_bell("chime") is True
              and "bell" in worker.announce_session_end(voice=False))

        print("แบ่งจอ: หน้าต่างโปรแกรมจริง + Chromium จริง", flush=True)
        import desktop
        t0 = time.time()
        while not desktop._window_shown(window) and time.time() - t0 < 30:
            time.sleep(0.2)
        time.sleep(1.5)
        hwnd = int(window.native.Handle.ToInt64())
        area = desktop._work_area(window)
        print("    _work_area (logical):", area, flush=True)
        wl, wt, wr, wb = work_area_of(hwnd)
        dpi = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd))
        sc = dpi / 96.0
        print(f"    พื้นที่ทำงานจริง: {(wl, wt, wr, wb)} px · DPI {dpi} (สเกล {sc:.2f})", flush=True)
        if EXPECT_DPI:
            check(f"จอถูกตั้งสเกลตามที่ต้องการทดสอบ (DPI {EXPECT_DPI})", dpi == EXPECT_DPI, f"ได้ {dpi}")
        check("_work_area คืนพื้นที่ทำงานแบบ logical ตรงกับของจริง ÷ สเกล",
              area is not None and abs(area[2] - (wr - wl) / sc) < 1.5 and abs(area[3] - (wb - wt) / sc) < 1.5, str(area))
        split = desktop._make_split_hook(window)
        rect = split()
        print("    split() → พื้นที่ของ Chrome (logical):", rect, flush=True)
        if rect is None:
            check("จอของเครื่อง CI กว้างพอให้แบ่ง (≥ 1200 px logical)", (wr - wl) / sc < engine.SPLIT_MIN_SCREEN_W,
                  f"กว้าง {(wr - wl) / sc}")
            return
        time.sleep(1.2)
        al, at, ar, ab = frame_rect(hwnd)
        mid = wl + (wr - wl) // 2
        tol = max(3, int(round(2 * sc)))
        print(f"    กรอบโปรแกรมที่มองเห็น: {(al, at, ar, ab)} · เส้นกลางจอ x={mid} · คลาดได้ {tol}px", flush=True)
        check("โปรแกรม: ชิดขอบซ้ายและขอบบนของพื้นที่ทำงาน", abs(al - wl) <= tol and abs(at - wt) <= tol, f"{al},{at}")
        check("โปรแกรม: ขอบขวาอยู่ที่กึ่งกลางจอ (กว้างครึ่งจอ)", abs(ar - mid) <= tol, f"{ar} vs {mid}")
        check("โปรแกรม: ขอบล่างพอดีพื้นที่ทำงาน ไม่ทับ taskbar", abs(ab - wb) <= tol, f"{ab} vs {wb}")

        _chrome_part(window, rect, engine)
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("ไม่มีข้อผิดพลาดระหว่างตรวจ", False, repr(e))
    finally:
        done.set()
        try:
            window.destroy()
        except Exception:
            pass


def _chrome_part(window, rect, engine):
    """ส่วน Chromium: หาหน้าต่างที่เพิ่งเปิดด้วยการเทียบรายการหน้าต่างก่อน/หลัง"""
    try:
        from playwright.sync_api import sync_playwright
        hwnd = int(window.native.Handle.ToInt64())
        wl, wt, wr, wb = work_area_of(hwnd)
        sc = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd)) / 96.0
        mid = wl + (wr - wl) // 2
        tol = max(3, int(round(2 * sc)))
        before = set(chrome_hwnds(_all_pids()))
        with sync_playwright() as p:
            br = p.chromium.launch(headless=False, args=["--no-first-run", "--no-default-browser-check"])
            page = br.new_context(no_viewport=True).new_page()
            page.goto("about:blank")
            time.sleep(1.0)
            check("สั่งจัดหน้าต่าง Chromium ผ่าน DevTools ได้", engine.set_browser_window(page, rect=rect) is True)
            time.sleep(1.5)
            new = [h for h in chrome_hwnds(_all_pids()) if h not in before]
            check("พบหน้าต่าง Chromium ที่เพิ่งเปิด", len(new) >= 1, str(new))
            if new:
                cl, ct, cr, cb = frame_rect(new[0])
                print(f"    กรอบ Chromium ที่มองเห็น: {(cl, ct, cr, cb)}", flush=True)
                check("Chromium: ขอบซ้ายอยู่ที่กึ่งกลางจอ (ชิดโปรแกรม ไม่ทับ ไม่เว้น)", abs(cl - mid) <= tol, f"{cl} vs {mid}")
                check("Chromium: ขอบขวาชิดขอบขวาของพื้นที่ทำงาน ไม่ล้นจอ", abs(cr - wr) <= tol, f"{cr} vs {wr}")
                check("Chromium: ขอบบน/ล่างพอดีพื้นที่ทำงาน", abs(ct - wt) <= tol and abs(cb - wb) <= tol, f"{ct},{cb} vs {wt},{wb}")
            print("พับ Chromium → อ่านสถานะได้ → คืน", flush=True)
            check("สถานะปกติอ่านได้ว่าไม่ได้พับ", engine.get_browser_window_state(page) in ("normal", "maximized"),
                  engine.get_browser_window_state(page))
            engine.set_browser_window(page, state="minimized")
            time.sleep(1.0)
            check("พับแล้วอ่านได้ว่า minimized", engine.get_browser_window_state(page) == "minimized",
                  engine.get_browser_window_state(page))
            check("ยังสั่งงานหน้าเว็บได้ขณะถูกพับ (งานที่ค้นค้างแถวสุดท้ายจบได้)", page.evaluate("1+1") == 2)
            engine.set_browser_window(page, state="normal")
            time.sleep(1.0)
            check("คืนหน้าต่างแล้วสถานะกลับเป็น normal", engine.get_browser_window_state(page) == "normal",
                  engine.get_browser_window_state(page))
            br.close()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("ไม่มีข้อผิดพลาดระหว่างตรวจ Chromium", False, repr(e))


def _all_pids():
    """pid ทั้งหมดในเครื่อง (ใช้กรองหน้าต่าง Chromium — เทียบก่อน/หลังเปิดด้วย hwnd อยู่แล้ว)"""
    arr = (ctypes.c_ulong * 8192)()
    got = ctypes.c_ulong()
    ctypes.windll.psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(got))
    return set(arr[: got.value // ctypes.sizeof(ctypes.c_ulong)])


def main():
    import webview
    import engine
    done = threading.Event()
    win = webview.create_window("AUTO SYSTEM+ smoke", html="<h1>smoke</h1>", width=1000, height=700,
                                min_size=engine.APP_MIN_SIZE)

    def run():
        main_checks(win, done)
    threading.Thread(target=lambda: (done.wait(240), os._exit(3) if not done.is_set() else None), daemon=True).start()
    webview.start(run)
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}", flush=True)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
