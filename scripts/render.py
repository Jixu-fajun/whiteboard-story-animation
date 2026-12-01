#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render.py — 手绘白板 v2 主渲染入口。

用法：
  python scripts/render.py story.json --check
  python scripts/render.py story.json -o out.mp4
  python scripts/render.py story.json -o out.mp4 --theme cool
  python scripts/render.py story.json --seek 2.5 --frames 12 --dump-dir frames/
  python scripts/render.py story.json --frame-at 1.6 -o frame.png      # 单帧 seek（确定性校验用）

参数：
  -o/--output FILE    输出 mp4（或 --frame-at 时的 png）
  --check             只做分镜结构检查
  --theme NAME        主题名（paper/classic/warm/cool/mint/sakura/midnight）或 {"paper":...} JSON
  --background-style  soft/plain/dots/grid，覆盖主题的背景样式
  --no-vignette       等价于 --background-style plain
  --safe-area NAME    douyin/shipinhao/xiaohongshu，竖屏标题/内容/字幕避开平台 UI
  --timeline FILE     字级时间线 JSON
  --frame-at T        只渲染时刻 T 的一帧
  --seek T --frames N 从 T 起渲染 N 帧 PNG 序列到 --dump-dir
  --hand-width N      手的显示宽度像素（竖屏默认 270，reference_style 默认 220）
  --pen-follows-ink   笔杆颜色随当前线条颜色变化
  --fps N / --size WxH  覆盖分镜的帧率与画幅
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import paths  # noqa: E402
from core.engine import RenderContext  # noqa: E402
from core.schema import validate_config  # noqa: E402
from core.timeline import Timeline  # noqa: E402
from core.theme import list_themes, DEFAULT_THEME  # noqa: E402


def resolve_output(cfg, base, out_arg):
    out = out_arg or cfg.get("output", "out.mp4")
    if not os.path.isabs(out):
        out = os.path.join(base, out)
    return out


def main(argv=None):
    args = list(argv if argv is not None else sys.argv[1:])
    if not args:
        print(__doc__); sys.exit(1)
    story_path = args[0]
    with open(story_path, encoding="utf-8") as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(story_path))

    errors, warnings = validate_config(cfg, base)
    for m in warnings:
        print("警告：" + m)
    if errors:
        for m in errors:
            print("错误：" + m)
        sys.exit(1)

    # 解析参数
    opts = {"fps": int(cfg.get("fps", 24)), "theme": cfg.get("theme"),
            "timeline": None, "out": None, "frame_at": None,
            "seek": None, "frames": None, "dump_dir": None, "size": None}
    i = 1
    while i < len(args):
        a = args[i]
        if a == "--check":
            count = sum(len(s.get("elements", [])) for s in cfg["scenes"])
            print(f"分镜检查通过：{len(cfg['scenes'])} 幕，{count} 个元素，{len(warnings)} 条警告")
            print(f"可用主题：{', '.join(list_themes())}")
            print(f"当前字体：{paths.font_family() or '未找到'}　当前默认主题：{DEFAULT_THEME}")
            return
        elif a in ("-o", "--output"):
            opts["out"] = args[i + 1]; i += 2
        elif a == "--fps":
            opts["fps"] = int(args[i + 1]); i += 2
        elif a == "--size":
            opts["size"] = tuple(map(int, args[i + 1].lower().split("x"))); i += 2
        elif a == "--theme":
            val = args[i + 1]
            try:
                opts["theme"] = json.loads(val) if val.startswith("{") else val
            except json.JSONDecodeError:
                opts["theme"] = val
            i += 2
        elif a == "--timeline":
            p = args[i + 1]
            opts["timeline"] = p if os.path.isabs(p) else os.path.join(base, p)
            i += 2
        elif a == "--frame-at":
            opts["frame_at"] = float(args[i + 1]); i += 2
        elif a == "--seek":
            opts["seek"] = float(args[i + 1]); i += 2
        elif a == "--frames":
            opts["frames"] = int(args[i + 1]); i += 2
        elif a == "--dump-dir":
            opts["dump_dir"] = args[i + 1]; i += 2
        elif a == "--background-style":
            cfg["background_style"] = args[i + 1]; i += 2
        elif a == "--safe-area":
            cfg["safe_area"] = args[i + 1]; i += 2
        elif a == "--hand-width":
            cfg["hand_width"] = int(args[i + 1]); i += 2
        elif a == "--pen-follows-ink":
            cfg["pen_follows_ink"] = True; i += 1
        elif a == "--no-vignette":
            cfg["background_style"] = "plain"; i += 1
        else:
            print("不识别的参数：" + a); sys.exit(2)

    W, H = opts["size"] or tuple(map(int, cfg.get("size", [1080, 1920])))
    # 相对音频路径必须在 RenderContext 构建前解析（否则 _mux_audio 拿到相对路径）
    for sc in cfg.get("scenes", []):
        a = sc.get("audio")
        if a and not os.path.isabs(a):
            sc["audio"] = os.path.join(base, a)
    tl = Timeline(path=opts["timeline"])
    ctx = RenderContext(cfg, W, H, ss=3, theme=opts["theme"], timeline=tl, fps=opts["fps"])

    # 单帧 seek（确定性验证 / golden 比对）
    if opts["frame_at"] is not None:
        png = opts["out"] or os.path.join(base, "frame.png")
        if not png.lower().endswith(".png"):
            png += ".png"
        os.makedirs(os.path.dirname(os.path.abspath(png)), exist_ok=True)
        ctx.frame_at(opts["frame_at"]).save(png)
        print("OK", png, "@ t=%.2fs" % opts["frame_at"])
        return

    # 帧序列 seek（局部重渲 / contact sheet）
    if opts["seek"] is not None:
        n = opts["frames"] or 12
        d = opts["dump_dir"] or os.path.join(base, "frames")
        os.makedirs(d, exist_ok=True)
        for k in range(n):
            t = opts["seek"] + k / opts["fps"]
            png = os.path.join(d, "f%04d.png" % k)
            ctx.frame_at(t).save(png)
        print("OK", n, "帧 →", d)
        return

    out = resolve_output(cfg, base, opts["out"])
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    ctx.render(out, opts["fps"])


if __name__ == "__main__":
    main()
