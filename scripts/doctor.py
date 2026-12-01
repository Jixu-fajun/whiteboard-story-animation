#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doctor.py — 环境能力一次性自检（Phase 0.2 / 0.3 验收）。

用法：python scripts/doctor.py [--json]
退出码：0 全绿；1 有致命缺失；2 仅警告。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.paths import diagnose  # noqa: E402


def main():
    d = diagnose()
    fatal = []
    warn = []
    if not d["font_regular"]:
        fatal.append("未找到中文字体：SKILL 内置 assets/fonts/MiSans 应随包分发；或设置 WHITEBOARD_FONT 指向任意中文字体")
    if not d["ffmpeg"]:
        fatal.append("未找到带 libx264 的 ffmpeg：设置 WHITEBOARD_FFMPEG 或安装 ffmpeg")
    if not d["ffprobe"]:
        warn.append("未找到 ffprobe：将用 ffmpeg -i 解析时长（功能可用，精度略低）")
    if not d["font_bold"]:
        warn.append("未找到粗体字体：标题将回退到常规字体")
    if not d["font_medium"]:
        warn.append("未找到 Medium 字重：标签将回退到常规字体")
    if not d.get("font_is_default"):
        warn.append(f"当前字体不是小米字体 MiSans（实际：{d.get('font_family')}）："
                    "标题/字幕外观会与默认设计不一致")
    required = ("drawing-hand.png", "hand_drawing.json", "maps.json", "图库.md", "themes.json")
    for name, ok in d["assets"].items():
        if ok:
            continue
        if name in required:
            fatal.append("缺少资源文件：assets/" + name)
        elif name in ("hand.png", "hand.json", "hand_pen_mask.png"):
            warn.append("缺少可选资源 assets/" + name + "：锁定素材 drawing-hand.png 已内置，此项仅旧片回退用")
    if not os.path.isdir(os.path.join(d["skill_root"], "vendor", "whiteboard-video-engine")):
        warn.append("缺少 vendor/whiteboard-video-engine：render_art.py（完整插画路线）不可用")

    if "--json" in sys.argv:
        print(json.dumps({"diagnose": d, "fatal": fatal, "warning": warn},
                         ensure_ascii=False, indent=2))
    else:
        print("=" * 60)
        print("手绘白板 v2 · 环境自检")
        print("=" * 60)
        print(f"Python      : {d['python']}")
        print(f"SKILL 根目录: {d['skill_root']}")
        fam = d.get("font_family") or "✗ 缺失"
        print(f"字体家族    : {fam}{'' if d.get('font_is_default') else '（非默认 MiSans）'}")
        print(f"常规字体    : {d['font_regular'] or '✗ 缺失'}")
        print(f"中等字体    : {d.get('font_medium') or '回退常规'}")
        print(f"粗体字体    : {d['font_bold'] or '✗ 缺失（可降级）'}")
        print(f"ffmpeg      : {d['ffmpeg'] or '✗ 缺失'}")
        print(f"ffprobe     : {d['ffprobe'] or '未找到（可降级）'}")
        print("-" * 60)
        for name, ok in d["assets"].items():
            print(f"资源 {name:<16}: {'OK' if ok else '✗ 缺失'}")
        print("-" * 60)
        for m in fatal:
            print("致命：" + m)
        for m in warn:
            print("警告：" + m)
        if not fatal and not warn:
            print("结果：全绿 ✓")
        elif not fatal:
            print("结果：可用（有警告）")
        else:
            print("结果：不可用，请先修复致命项")
    if fatal:
        sys.exit(1)
    if warn:
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
