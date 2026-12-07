#!/usr/bin/env python3
"""v3.17.1 — กู้รหัส Superadmin บนเครื่องที่เชื่อมศูนย์กลาง (ศูนย์กลางตัวจริง tools/hub_gas.js บน Node)

  เครื่อง A = โปรเซสนี้ · เครื่อง B = โปรเซสแยก (_hub_machine.py)
  • A กู้รหัสด้วยรหัสกู้ + รหัสผู้ดูแลศูนย์กลาง (ผูกสิทธิ์ผู้ดูแลจริง ไม่จำลอง) → รหัสใหม่ขึ้นกลางแบบลงนาม
  • ซิงก์ซ้ำแล้วรหัสใหม่ยังอยู่ (ศูนย์กลางไม่ทับคืน) · B ซิงก์แล้วเข้าด้วยรหัสใหม่ได้ รหัสเก่าไม่ได้
  • รหัสผู้ดูแลผิด → ศูนย์กลางไม่รับ รหัสผ่านไม่เปลี่ยนทั้งในเครื่องและที่กลาง
"""
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3171h_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "A")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "A_up")
from _app import APP  # noqa: E402,F401

from backend import server  # noqa: E402
import auth  # noqa: E402
import config  # noqa: E402
import hub  # noqa: E402

HERE = Path(__file__).resolve().parent
STATE = TEST_DATA / "hub_sheet.json"
TOKEN = "hub-token-v3171-Kp2#wQ"
ADMIN = "admin-token-v3171-Rt7#zM"
URL = "https://script.google.com/macros/s/TEST3171/exec"
OLD, NEW = "oldpass71", "newpass71"
PASS = FAIL = 0
RESET = config.BASE_DIR / server.SA_RESET_FILE_NAME


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def fake_post(url, payload, tok, admin_token=None, timeout=None):
    body = hub.encode_payload(payload).decode("ascii")
    param = {"sign": hub.sign(body.encode("utf-8"), tok)}
    if admin_token:
        param["asign"] = hub.sign(body.encode("utf-8"), admin_token)
    r = subprocess.run(["node", str(HERE / "gas_harness.js"), str(STATE), TOKEN, ADMIN],
                       input=json.dumps({"method": "POST", "body": body, "parameter": param}),
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError("harness: " + r.stderr[-300:])
    return json.loads(r.stdout)


def machine_b(cmds):
    env = dict(os.environ, CRIMES_DATA_DIR=str(TEST_DATA / "B"), CRIMES_UPLOAD_DIR=str(TEST_DATA / "B_up"),
               PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(HERE / "_hub_machine.py"), str(TEST_DATA / "B"), str(STATE), TOKEN, ADMIN],
                       input=json.dumps(cmds), env=env, capture_output=True, text=True, timeout=240)
    if r.returncode:
        raise RuntimeError("machine B: " + r.stderr[-800:])
    return json.loads([ln for ln in r.stdout.splitlines() if ln.startswith("{")][-1])


def write_reset(code):
    salt = secrets.token_bytes(16)
    RESET.write_text(json.dumps({"v": 2, "iterations": 120000, "salt": salt.hex(), "expires": time.time() + 600,
                                 "code_hash": hashlib.pbkdf2_hmac("sha256", code.encode(), salt, 120000, 32).hex()}),
                     encoding="utf-8")


def login(pw):
    return server.app.test_client().post("/api/login", json={"username": "admin1", "password": pw}).status_code


def main():
    check("มี Node สำหรับรันสคริปต์ศูนย์กลางตัวจริง", shutil.which("node") is not None)
    server.hub._post = fake_post
    server._hub_kick = lambda *a, **k: None
    server.app.config["TESTING"] = True
    c = server.app.test_client()
    code = hub.make_connect_code(URL, TOKEN)
    r = c.post("/api/setup", json={"username": "admin1", "password": OLD, "password2": OLD, "display_name": "แอดมิน",
                                   "hub_code": code, "hub_admin_token": ADMIN})
    c.post("/api/logout")
    res = server._members_sync_now("test")
    check("(เตรียม) เครื่อง A ตั้ง Superadmin พร้อมรหัสผู้ดูแล → ขึ้นกลาง", r.status_code == 200 and res.get("ok"),
          str(r.get_json()))
    out = machine_b([{"op": "join", "code": code}, {"op": "login", "u": "admin1", "p": OLD, "as": "old"}])
    check("(เตรียม) เครื่อง B เข้าร่วมและเข้าด้วยรหัสเดิมได้", out["join"][0] == 200 and out["old"][0] == 200, str(out))

    print("รหัสผู้ดูแลผิด")
    write_reset("ABCDEFGHJKLM")
    r = c.post("/api/auth/superadmin-reset", json={"username": "admin1", "code": "ABCDEFGHJKLM", "password": NEW,
                                                     "password2": NEW, "admin_token": "wrong-admin-token"})
    check("ศูนย์กลางไม่รับรหัสผู้ดูแล → 401 · รหัสเดิมยังใช้ได้", r.status_code == 401 and login(OLD) == 200, r.status_code)
    server.db.reset_auth_fails("sareset")

    print("รหัสผู้ดูแลถูก (ผูกสิทธิ์จริง)")
    r = c.post("/api/auth/superadmin-reset", json={"username": "admin1", "code": "ABCDEFGHJKLM", "password": NEW,
                                                     "password2": NEW, "admin_token": ADMIN})
    check("กู้สำเร็จ · ไฟล์กู้ถูกลบ", r.status_code == 200 and not RESET.exists(), r.get_data(as_text=True)[:300])
    res = server._members_sync_now("refresh")
    check("ซิงก์ซ้ำ: ไม่มีการปัดตก · รหัสใหม่ยังใช้ได้ รหัสเก่าใช้ไม่ได้ (ศูนย์กลางไม่ทับคืน)",
          res.get("ok") and not res.get("rejected") and login(NEW) == 200 and login(OLD) != 200, str(res)[:300])
    env = json.loads(json.dumps(server.db.get_admin_envelope(server.db.get_user_by_username("admin1")["id"])))
    check("ซองรหัสผู้ดูแลเปิดด้วยรหัสใหม่ได้", auth.open_admin_key(env, NEW) == ADMIN)
    out = machine_b([{"op": "sync", "as": "s"}, {"op": "login", "u": "admin1", "p": NEW, "as": "new"},
                     {"op": "login", "u": "admin1", "p": OLD, "as": "old"}])
    check("เครื่อง B ซิงก์แล้วเข้าด้วยรหัสใหม่ได้ · รหัสเก่าไม่ได้",
          out["new"][0] == 200 and out["old"][0] != 200, f"{out.get('new')} {out.get('old')}")
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    RESET.unlink(missing_ok=True)
    shutil.rmtree(TEST_DATA, ignore_errors=True)
sys.exit(code)
