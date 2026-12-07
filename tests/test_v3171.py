#!/usr/bin/env python3
"""v3.17.1 — กู้รหัสผ่าน Superadmin ด้วยตัวติดตั้ง + รหัสเริ่มติดตั้ง

  · ไฟล์ superadmin_reset.json (แฮชรหัสกู้ ใช้ครั้งเดียว หมดอายุ) → หน้าเข้าสู่ระบบมีกล่องกู้รหัส
  · รหัสกู้ผิด → 401 นับครั้งผิด · ถูก → ตั้งรหัสใหม่ เข้าได้ทันที รหัสเก่าใช้ไม่ได้ ไฟล์ถูกลบ
  · ไฟล์หมดอายุ/เสีย → ใช้ไม่ได้และถูกลบ · เชื่อมศูนย์กลาง → ต้องมีรหัสผู้ดูแลศูนย์กลางที่ศูนย์กลางยืนยัน
  · ตัวติดตั้งมีโหมด -ResetSuperadmin + กู้รหัส Superadmin.bat · ไฟล์นี้ห้ามอยู่ในแพ็กเกจอัปเดต
"""
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3171_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
from _app import APP  # noqa: E402

from backend import server  # noqa: E402
import config  # noqa: E402
import db  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PASS = FAIL = 0
OLD_PW, NEW_PW = "old-pass-1", "new-pass-2"


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


RESET = config.BASE_DIR / server.SA_RESET_FILE_NAME


def write_reset(code, expires_in=1800, username="Superadmin"):
    salt = secrets.token_bytes(16)
    it = 120000
    h = hashlib.pbkdf2_hmac("sha256", code.encode(), salt, it, 32).hex()
    RESET.write_text(json.dumps({"v": 1, "username": username, "iterations": it, "code_hash": h,
                                 "salt": salt.hex(), "expires": int(time.time()) + expires_in}), encoding="utf-8")


def seed_superadmin():
    salt = secrets.token_hex(16)
    p = config.BASE_DIR / db.SEED_FILE_NAME
    p.write_text(json.dumps({"username": "Superadmin", "password_hash": db._hash_pw(OLD_PW, salt), "salt": salt}),
                 encoding="utf-8")
    return db.seed_first_user(p)


def login(c, pw):
    return c.post("/api/login", json={"username": "Superadmin", "password": pw})


def test_standalone():
    print("เครื่องเดี่ยว (ไม่เชื่อมศูนย์กลาง)")
    check("สร้าง Superadmin", seed_superadmin().get("seeded"))
    c = server.app.test_client()
    check("ไม่มีไฟล์กู้ → state ไม่โชว์กล่องกู้", c.get("/api/auth/state").get_json()["superadmin_reset"] is False)
    check("ไม่มีไฟล์กู้ → endpoint 404", c.post("/api/auth/superadmin-reset", json={}).status_code == 404)

    write_reset("ABCDEFGHJKLM")
    check("มีไฟล์กู้ → state โชว์กล่องกู้", c.get("/api/auth/state").get_json()["superadmin_reset"] is True)
    r = c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "ZZZZ-ZZZZ-ZZZZ", "password": NEW_PW, "password2": NEW_PW})
    check("รหัสกู้ผิด → 401", r.status_code == 401, r.status_code)
    r = c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "ABCD-EFGH-JKLM", "password": NEW_PW, "password2": "x"})
    check("รหัสใหม่สองช่องไม่ตรง → 400", r.status_code == 400)
    check("ไฟล์กู้ยังอยู่หลังกรอกผิด", RESET.exists())
    db.reset_auth_fails("sareset")
    r = c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "abcd-efgh-jklm", "password": NEW_PW, "password2": NEW_PW})
    check("รหัสกู้ถูก (พิมพ์เล็ก/มีขีดได้) → สำเร็จ", r.status_code == 200 and r.get_json().get("ok"), r.get_data(as_text=True)[:200])
    check("เข้าระบบให้ทันที", c.get("/api/me").status_code == 200)
    check("ไฟล์กู้ถูกลบ (ใช้ครั้งเดียว)", not RESET.exists())
    c2 = server.app.test_client()
    check("รหัสเก่าใช้ไม่ได้", login(c2, OLD_PW).status_code != 200)
    check("รหัสใหม่ใช้ได้", login(c2, NEW_PW).status_code == 200)
    check("จด audit superadmin_reset", bool(db.get_conn().execute("SELECT 1 FROM audit_log WHERE action='superadmin_reset'").fetchone()))


def test_expired_and_invalid():
    print("ไฟล์หมดอายุ/เสีย")
    c = server.app.test_client()
    write_reset("ABCDEFGHJKLM", expires_in=-5)
    check("หมดอายุ → state ไม่โชว์ และไฟล์ถูกลบ",
          c.get("/api/auth/state").get_json()["superadmin_reset"] is False and not RESET.exists())
    RESET.write_text("{broken", encoding="utf-8")
    check("ไฟล์เสีย → 404 และถูกลบ",
          c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "x"}).status_code == 404 and not RESET.exists())
    write_reset("ABCDEFGHJKLM")
    r = c.post("/api/auth/superadmin-reset", json={"username": "nobody", "code": "ABCDEFGHJKLM", "password": NEW_PW, "password2": NEW_PW})
    check("ชื่อที่กรอกไม่ใช่ Super Admin ในเครื่อง → 400", r.status_code == 400)
    r = c.post("/api/auth/superadmin-reset", json={"code": "ABCDEFGHJKLM", "password": NEW_PW, "password2": NEW_PW})
    check("ไม่กรอกชื่อบัญชี → 400", r.status_code == 400)
    RESET.unlink(missing_ok=True)


def test_hub():
    print("เชื่อมศูนย์กลางอยู่")
    real_on, real_cfg, real_sync, real_bind = server._hub_on, server._hub_cfg, server.hub.sync_members, server._admin_bind
    server._hub_on = lambda: True
    server._hub_cfg = lambda: ("https://hub.example", "tok", True, 5)
    calls = []
    try:
        c = server.app.test_client()
        write_reset("ABCDEFGHJKLM")
        check("state บอกว่าต้องใช้รหัสผู้ดูแล", c.get("/api/auth/state").get_json()["superadmin_reset_hub"] is True)
        r = c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "ABCDEFGHJKLM", "password": "hubpass1", "password2": "hubpass1"})
        check("ไม่กรอกรหัสผู้ดูแล → 400 need_admin_token", r.status_code == 400 and r.get_json().get("need_admin_token"))
        server.hub.sync_members = lambda *a, **k: {"ok": True, "admin": False, "admin_ready": True}
        r = c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "ABCDEFGHJKLM", "password": "hubpass1",
                                                         "password2": "hubpass1", "admin_token": "bad"})
        check("รหัสผู้ดูแลผิด → 401 · รหัสผ่านไม่เปลี่ยน", r.status_code == 401
              and login(server.app.test_client(), NEW_PW).status_code == 200)
        db.reset_auth_fails("sareset")
        server.hub.sync_members = lambda *a, **k: {"ok": True, "admin": True}
        server._admin_bind = lambda user, token, pw, reason="": calls.append((user["username"], token, reason)) or {"ok": True}
        r = c.post("/api/auth/superadmin-reset", json={"username": "Superadmin", "code": "ABCDEFGHJKLM", "password": "hubpass1",
                                                         "password2": "hubpass1", "admin_token": "good"})
        check("รหัสผู้ดูแลถูก → สำเร็จ และผูกสิทธิ์ผู้ดูแลด้วยรหัสใหม่", r.status_code == 200
              and calls == [("Superadmin", "good", "sa_reset")], (r.status_code, calls))
        u = db.get_conn().execute("SELECT sync_signed, sync_dirty FROM users WHERE username='Superadmin'").fetchone()
        check("การแก้ลงนามได้ (ส่งขึ้นศูนย์กลางแบบเซ็น)", u["sync_signed"] == 1 and u["sync_dirty"] == 1, tuple(u))
        check("รหัสใหม่ใช้ได้", login(server.app.test_client(), "hubpass1").status_code == 200)
    finally:
        server._hub_on, server._hub_cfg, server.hub.sync_members, server._admin_bind = real_on, real_cfg, real_sync, real_bind
        RESET.unlink(missing_ok=True)


def test_static():
    print("หน้าจอ / ตัวติดตั้ง / แพ็กเกจ")
    html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
    check("หน้าเข้าสู่ระบบมีกล่องกู้ Superadmin + ช่องรหัสผู้ดูแล",
          all(k in html for k in ('id="authSaResetBox"', 'id="saUser"', 'id="saCode"', 'id="saToken"', "/api/auth/superadmin-reset",
                                  "showSaReset(true)")))
    check("สไตล์ซ่อนกล่องอื่นอยู่นอกบล็อกธีม (apply.py ทับบล็อกธีมใหม่ได้ไม่หาย)",
          ".login-card.sa-reset" in html and html.index(".login-card.sa-reset") < html.index("ธีม Liquid Glass (สไตล์ iOS 26)"))
    ps = (ROOT / "tools" / "installer" / "Install.ps1").read_text(encoding="utf-8-sig")
    check("Install.ps1 มีโหมด -ResetSuperadmin ที่ต้องผ่านรหัสเริ่มติดตั้ง และห้ามใช้กับ -Silent",
          "[switch]$ResetSuperadmin" in ps and "superadmin_reset.json" in ps and "-Silent ไม่ได้" in ps
          and ps.index("Test-GatePassword $Password") < ps.index("$ResetSuperadmin) {"))
    check("ตรวจโหมดกู้ (Silent/ยังไม่เคยติดตั้ง) ก่อนปิดโปรแกรมและคัดลอกไฟล์",
          ps.index("$ResetSuperadmin -and $Silent") < ps.index("Get-CimInstance Win32_Process")
          and ps.index("$ResetSuperadmin -and -not (Test-Path") < ps.index("Get-CimInstance Win32_Process"))
    check("ไฟล์กู้ไม่ผูกชื่อบัญชีจากชุดติดตั้ง (ผู้กู้เลือกบัญชีเอง)", "username = [string]$Meta.seed_username" not in ps)
    bat = (ROOT / "tools" / "installer" / "กู้รหัส Superadmin.bat").read_text(encoding="utf-8")
    check("กู้รหัส Superadmin.bat เรียก Install.ps1 -ResetSuperadmin", 'Install.ps1" -ResetSuperadmin' in bat)
    rel = (ROOT / "tools" / "release.py").read_text(encoding="utf-8")
    check("release.py ห้ามไฟล์ superadmin_reset.json ในแพ็กเกจ", '"superadmin_reset.json"' in rel)


def main():
    test_standalone()
    test_expired_and_invalid()
    test_hub()
    test_static()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    RESET.unlink(missing_ok=True)
    shutil.rmtree(TEST_DATA, ignore_errors=True)
raise SystemExit(code)
