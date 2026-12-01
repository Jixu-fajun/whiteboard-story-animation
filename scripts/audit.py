#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit.py — 布局防重叠审计（Phase 1.3，移植自 C 的 audit_boards.py）。

A 原 story_schema.py 只做「文字 × 文字」重叠警告；本模块扩展到：
- 文字/标签 × 图形（path/circle/rect）的重叠审计
- 出画布 / 越界检查
- 可配 strict 模式：重叠直接失败退出（适合量产流水线）

用法：python scripts/audit.py story.json [--strict] [--json]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import paths  # noqa: E402
from core.engine import apply_grid_layout, circle_d, element_bbox  # noqa: E402


def _overlap(a, b, pad=3):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0]
                or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def audit(cfg, strict=False):
    issues = []
    size = cfg.get("size", [1080, 1920])
    W, H = size
    for si, sc in enumerate(cfg.get("scenes", []), 1):
        laid = json.loads(json.dumps(sc))
        laid["elements"] = []
        for e in sc.get("elements", []):
            ec = dict(e)
            if ec.get("type") == "circle":
                ec.update({"d": circle_d(ec["cx"], ec["cy"], ec["r"], ec.get("ry")), "type": "path"})
            elif ec.get("type") == "rect":
                ec.update({"d": f'M{ec["x"]} {ec["y"]} L{ec["x"]+ec["w"]} {ec["y"]} L{ec["x"]+ec["w"]} {ec["y"]+ec["h"]} L{ec["x"]} {ec["y"]+ec["h"]} Z', "type": "path"})
            laid["elements"].append(ec)
        apply_grid_layout(laid, W, H)
        texts, shapes = [], []
        for ei, e in enumerate(laid["elements"], 1):
            box = element_bbox(e)
            if not e.get("allow_overflow") and (box[0] < -2 or box[1] < -2 or box[2] > W + 2 or box[3] > H + 2):
                issues.append({"scene": si, "element": ei, "type": "overflow",
                               "msg": f"第{si}幕第{ei}个元素超出画布"})
            if e.get("type") in ("text", "tag"):
                if not e.get("allow_overlap"):
                    texts.append((ei, e.get("text", ""), box))
            else:
                shapes.append((ei, e.get("type", "?"), box))
        # 文字 × 文字
        for i, a in enumerate(texts):
            for b in texts[i + 1:]:
                if _overlap(a[2], b[2]):
                    issues.append({"scene": si, "element": a[0], "type": "text_text",
                                   "msg": f'第{si}幕文字重叠：“{a[1]}” × “{b[1]}”'})
        # 文字 × 图形（C 的核心纪律）
        for t in texts:
            for s in shapes:
                if _overlap(t[2], s[2]):
                    issues.append({"scene": si, "element": t[0], "type": "text_shape",
                                   "msg": f'第{si}幕文字“{t[1]}”压在{s[1]}图形上'})
    return issues


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as f:
        cfg = json.load(f)
    strict = "--strict" in sys.argv
    issues = audit(cfg, strict)
    if "--json" in sys.argv:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        if not issues:
            print("布局审计通过：无重叠、无越界")
        else:
            print(f"布局审计：{len(issues)} 项问题")
            for it in issues:
                print("  -", it["msg"])
    if strict and issues:
        sys.exit(1)


if __name__ == "__main__":
    main()
