#!/usr/bin/env python3
"""ใส่ธีม Liquid Glass ลงหน้าจอโปรแกรม CRIMES AUTO ใน build/ (ทำซ้ำได้ ไม่ใส่ซ้ำ)

    python tools/release.py extract
    python liquid-glass/crimes-theme/apply.py
    python tests/run_all.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HTML = ROOT / "build" / "CRIMES_AUTO_update" / "app" / "frontend" / "index.html"
CSS = Path(__file__).with_name("liquid-glass-theme.css").read_text(encoding="utf-8")
MARK = "ธีม Liquid Glass (สไตล์ iOS 26)"

s = HTML.read_text(encoding="utf-8")
if s.count("</style>") != 1:
    raise SystemExit("ไม่พบ </style> เพียงจุดเดียวใน index.html — หยุดเพื่อความปลอดภัย")
end = s.index("</style>")
if MARK in s:   # ธีมเป็นบล็อกสุดท้ายก่อน </style> เสมอ → ถอดของเดิมออกแล้วใส่ฉบับล่าสุด
    start = s.rindex("\n/*", 0, s.index(MARK))
    s = s[:start] + s[end:]
    end = s.index("</style>")
s = s[:end] + CSS + s[end:]
JS = Path(__file__).with_name("liquid-glass-react.js").read_text(encoding="utf-8")
JS_TAG = '<script id="lg-react">'
if JS_TAG in s:   # ถอดสคริปต์ฉบับเดิมออกก่อน
    a = s.index(JS_TAG); b = s.index("</script>", a) + len("</script>\n")
    s = s[:a] + s[b:]
if s.count("</body>") != 1:
    raise SystemExit("ไม่พบ </body> เพียงจุดเดียวใน index.html — หยุดเพื่อความปลอดภัย")
s = s.replace("</body>", JS_TAG + "\n" + JS + "</script>\n</body>", 1)
HTML.write_text(s, encoding="utf-8")
print("ใส่ธีมฉบับล่าสุดแล้ว:", HTML)
