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
if MARK in s:
    print("มีธีมอยู่แล้ว — ไม่ต้องทำอะไร")
else:
    if s.count("</style>") != 1:
        raise SystemExit("ไม่พบ </style> เพียงจุดเดียวใน index.html — หยุดเพื่อความปลอดภัย")
    HTML.write_text(s.replace("</style>", CSS + "</style>", 1), encoding="utf-8")
    print("ใส่ธีมแล้ว:", HTML)
