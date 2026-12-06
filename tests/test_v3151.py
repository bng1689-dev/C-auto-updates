#!/usr/bin/env python3
"""v3.15.1 — เปลี่ยน HUB_TOKEN

  • config.json ที่ยังเก็บรหัสเดิม (เทียบ sha256 ใน config.OLD_HUB_TOKEN_SHA256) ได้รหัสใหม่ที่ฝังมาเองตอนเปิดโปรแกรม
  • รหัสที่ผู้ดูแลตั้งเองเป็นค่าอื่นไม่ถูกแตะ
  • ในโปรแกรมไม่มีรหัสเดิมเป็นข้อความ (มีแค่ sha256)
  • สคริปต์ศูนย์กลาง: รับลายเซ็นจาก HUB_TOKEN หรือ HUB_TOKEN_PREV (ช่วงเปลี่ยนรหัส) · PREV ว่าง = รหัสเดิมใช้ไม่ได้
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TEST_DATA = Path(tempfile.mkdtemp(prefix="crimes_test_v3151_"))
os.environ["CRIMES_DATA_DIR"] = str(TEST_DATA / "data")
os.environ["CRIMES_UPLOAD_DIR"] = str(TEST_DATA / "up")
from _app import APP  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def migration():
    print("\n── ย้ายรหัสเดิมใน config.json ──")
    env = dict(os.environ, CRIMES_DATA_DIR=str(TEST_DATA / "tok"), CRIMES_UPLOAD_DIR=str(TEST_DATA / "tok_up"))
    env.pop("CRIMES_NO_DEFAULT_HUB", None)
    code = ("import sys, hashlib;"
            f"sys.path.insert(0, {json.dumps(str(APP))}); sys.path.insert(0, {json.dumps(str(APP / 'backend'))});"
            "import config, db, auth; db.init_db();"
            "print(int(len(config.OLD_HUB_TOKEN_SHA256) >= 1 and config.DEFAULT_HUB_TOKEN != ''"
            " and hashlib.sha256(config.DEFAULT_HUB_TOKEN.encode()).hexdigest() not in config.OLD_HUB_TOKEN_SHA256));"
            "old = 'old-token-for-test-0123456789';"
            "auth.OLD_HUB_TOKEN_SHA256 = (hashlib.sha256(old.encode()).hexdigest(),);"
            "auth.load_config(); auth.update_config(hub_url=config.DEFAULT_HUB_URL, hub_token=old);"
            "c = auth.load_config(); print(int(c['hub_token'] == config.DEFAULT_HUB_TOKEN));"
            "auth.update_config(hub_token='custom-admin-token-abcdef123456');"
            "c = auth.load_config(); print(int(c['hub_token'] == 'custom-admin-token-abcdef123456'))")
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    out = r.stdout.split()
    check("รหัสใหม่ฝังอยู่ และไม่ใช่รหัสเดิม", out[:1] == ["1"], (r.stdout + r.stderr)[-300:])
    check("config ที่เก็บรหัสเดิม → ได้รหัสใหม่", out[1:2] == ["1"], (r.stdout + r.stderr)[-300:])
    check("รหัสที่ตั้งเองเป็นค่าอื่น → ไม่ถูกแตะ", out[2:3] == ["1"], (r.stdout + r.stderr)[-300:])
    src = (APP / "backend" / "config.py").read_text(encoding="utf-8")
    prev_release()
    check("config.py เก็บรหัสเดิมเป็น sha256 เท่านั้น", "OLD_HUB_TOKEN_SHA256" in src and "OLD_HUB_TOKEN =" not in src)


def prev_release():
    """sha256 ที่ฝังต้องตรงกับรหัสฝังของรุ่น 3.15.0 จริง (อ่านจาก zip ในรีโป ไม่ใส่รหัสเดิมลงแพ็กเกจ)"""
    import re
    import zipfile
    z = ROOT / "CRIMES_AUTO_update_v3.15.0.zip"
    if not z.exists():
        check("มี zip รุ่น 3.15.0 ในรีโปสำหรับตรวจรหัสเดิม", False, str(z))
        return
    with zipfile.ZipFile(z) as zf:
        src = zf.read("CRIMES_AUTO_update/app/backend/config.py").decode("utf-8")
    m = re.search(r'DEFAULT_HUB_TOKEN = "" if os.environ.get\("CRIMES_NO_DEFAULT_HUB"\) else "([^"]*)"', src)
    check("อ่านรหัสฝังของรุ่น 3.15.0 ได้", bool(m))
    if not m:
        return
    old = m.group(1)
    env = dict(os.environ, CRIMES_DATA_DIR=str(TEST_DATA / "prev"), CRIMES_UPLOAD_DIR=str(TEST_DATA / "prev_up"),
               OLD_TOK=old)
    env.pop("CRIMES_NO_DEFAULT_HUB", None)
    code = ("import sys, os, hashlib;"
            f"sys.path.insert(0, {json.dumps(str(APP))}); sys.path.insert(0, {json.dumps(str(APP / 'backend'))});"
            "import config, db, auth; db.init_db(); old = os.environ['OLD_TOK'];"
            "print(int(hashlib.sha256(old.encode()).hexdigest() in config.OLD_HUB_TOKEN_SHA256));"
            "auth.load_config(); auth.update_config(hub_url=config.DEFAULT_HUB_URL, hub_token=old);"
            "print(int(auth.load_config()['hub_token'] == config.DEFAULT_HUB_TOKEN != old))")
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    out = r.stdout.split()
    check("sha256 ที่ฝังตรงกับรหัสฝังของรุ่น 3.15.0", out[:1] == ["1"], r.stderr[-300:])
    check("config ที่เก็บรหัสของรุ่น 3.15.0 จริง → ได้รหัสใหม่", out[1:2] == ["1"], r.stderr[-300:])
    pkg = (APP / "backend" / "config.py").read_text(encoding="utf-8") + (APP / "backend" / "auth.py").read_text(encoding="utf-8")
    check("แพ็กเกจใหม่ไม่มีรหัสเดิมเป็นข้อความ", old not in pkg)


GAS_RUNNER = r"""
const fs = require('fs'), vm = require('vm'), crypto = require('crypto');
const src = fs.readFileSync(process.argv[2], 'utf8')
  .replace(/var HUB_TOKEN = '[^']*';/, "var HUB_TOKEN = 'NEW-token-aaaaaaaaaaaaaaaaaaaaaaa';")
  .replace(/var HUB_TOKEN_PREV = '[^']*';/, "var HUB_TOKEN_PREV = " + JSON.stringify(process.argv[3]) + ";");
const ctx = {
  Utilities: {
    newBlob: (s) => ({ getBytes: () => Buffer.from(String(s), 'utf8') }),
    computeHmacSha256Signature: (t, k) => Array.from(crypto.createHmac('sha256', k).update(t).digest()).map(b => b > 127 ? b - 256 : b),
    Charset: { UTF_8: 'UTF-8' },
  },
  console,
};
vm.createContext(ctx);
vm.runInContext(src, ctx);
const hex = (k, t) => crypto.createHmac('sha256', k).update(t, 'utf8').digest('hex');
const t = 'board:2026-12';
console.log([ctx._sigOk(hex('NEW-token-aaaaaaaaaaaaaaaaaaaaaaa', t), t),
             ctx._sigOk(hex('OLD-token-bbbbbbbbbbbbbbbbbbbbbbb', t), t),
             ctx._sigOk(hex('someone-else', t), t)].map(Number).join(' '));
"""


def gas():
    print("\n── สคริปต์ศูนย์กลาง: ช่วงเปลี่ยนรหัส ──")
    g = (ROOT / "tools" / "hub_gas.js").read_text(encoding="utf-8")
    check("ตรวจลายเซ็นทั้ง POST และ GET ผ่าน _sigOk", "!_sigOk(sig, body)" in g and "!_sigOk(sig, 'board:' + ym)" in g)
    check("HUB_TOKEN_PREV ในรีโปว่าง", "var HUB_TOKEN_PREV = '';" in g)
    check("ADMIN_TOKEN ต้องต่างจากทั้ง HUB_TOKEN และ HUB_TOKEN_PREV", "ADMIN_TOKEN !== HUB_TOKEN && ADMIN_TOKEN !== HUB_TOKEN_PREV" in g)
    if not shutil.which("node"):
        check("ต้องมี node เพื่อรันสคริปต์ศูนย์กลาง", False, "ไม่พบ node")
        return
    runner = TEST_DATA / "run.js"
    runner.write_text(GAS_RUNNER, encoding="utf-8")
    js = str(ROOT / "tools" / "hub_gas.js")
    r1 = subprocess.run(["node", str(runner), js, "OLD-token-bbbbbbbbbbbbbbbbbbbbbbb"], capture_output=True, text=True, timeout=60)
    check("ช่วงเปลี่ยน: รหัสใหม่ผ่าน · รหัสเดิมผ่าน · รหัสอื่นไม่ผ่าน", r1.stdout.split() == ["1", "1", "0"], (r1.stdout + r1.stderr)[-300:])
    r2 = subprocess.run(["node", str(runner), js, ""], capture_output=True, text=True, timeout=60)
    check("ล้าง PREV แล้ว: รหัสเดิมไม่ผ่าน", r2.stdout.split() == ["1", "0", "0"], (r2.stdout + r2.stderr)[-300:])


def main():
    migration()
    gas()
    print(f"\nผล: ผ่าน {PASS} · ตก {FAIL}")
    return 1 if FAIL else 0


try:
    code = main()
finally:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
sys.exit(code)
