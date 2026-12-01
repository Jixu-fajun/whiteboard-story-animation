#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""inspect.py — 画面自检（Phase 1.4，移植自 B 的 检查.py）。

三项检查：
1. 确定性：同一 t 两次 frame_at 渲染的像素 md5 相同（B 的「截两次」）
2. 空屏检测：每帧墨迹像素占比低于阈值 → 疑似空屏
3. 卡帧检测：连续 N 帧像素完全一致 → 疑似卡帧（转场/静态 hold 除外）

产出 contact sheet（总览图）。

用法：python scripts/inspect.py story.json [--sample 12] [--out sheet.jpg]
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.engine import RenderContext  # noqa: E402
from core.timeline import Timeline  # noqa: E402


def md5(bytes_):
    import hashlib
    return hashlib.md5(bytes_).hexdigest()


def ink_ratio(img):
    """墨迹像素占比（与底色差异 > 阈值的像素数 / 总像素）。

    底色取各通道中位数而不是画面正中心像素：内容常居中，且背景带暗角，
    取中心点会把线条当成底色导致空屏永远检不出来。
    """
    import numpy as np
    arr = np.asarray(img.convert("RGB")).astype(int)
    # 采样估算，避免大图全量计算
    step = max(1, arr.shape[0] // 180, arr.shape[1] // 320)
    a = arr[::step, ::step]
    bg = np.median(a.reshape(-1, 3), axis=0)
    diff = np.abs(a - bg).sum(axis=2)
    return float((diff > 60).mean())


def inspect(ctx, sample=12, out_sheet=None, verbose=True):
    issues = []
    fps = ctx.fps
    nframes = int(ctx.total * fps)
    # 1. 确定性（抽 5 个时刻）
    for t in [0.3, nframes * 0.2 / fps, nframes * 0.4 / fps, nframes * 0.6 / fps, nframes * 0.8 / fps]:
        a = md5(ctx.frame_at(t).tobytes())
        b = md5(ctx.frame_at(t).tobytes())
        if a != b:
            issues.append({"type": "nondeterministic", "t": round(t, 2),
                           "msg": f"t={t:.2f}s 两次渲染像素不一致"})
    # 2&3. 采样空屏 / 卡帧 + 收集 contact sheet 帧
    step = max(1, nframes // sample)
    prev_hash = None; frozen = 0; frames = []
    for k in range(0, nframes, step):
        t = k / fps
        img = ctx.frame_at(t)
        h = md5(img.tobytes())
        idx, sc, lt = ctx.locate(t)
        # 场景开头标题期（lt<0.5s）尚未开始描线，属正常，不算空屏
        if lt >= 0.5:
            ratio = ink_ratio(img)
            if ratio < 0.005:
                issues.append({"type": "blank", "t": round(t, 2),
                               "msg": f"t={t:.2f}s 疑似空屏（墨迹占比 {ratio:.4f}）"})
        if h == prev_hash:
            frozen += 1
            if frozen >= 3:
                issues.append({"type": "frozen", "t": round(t, 2),
                               "msg": f"t={t:.2f}s 连续 {frozen+1} 帧完全相同"})
        else:
            frozen = 0
        prev_hash = h
        frames.append((t, img.copy()))
    # contact sheet
    if out_sheet and frames:
        from PIL import Image, ImageDraw
        cols = min(4, len(frames)); rows = math.ceil(len(frames) / cols)
        tw, th = 240, 135
        sheet = Image.new("RGB", (cols * tw, rows * (th + 20)), (245, 245, 245))
        dr = ImageDraw.Draw(sheet)
        for i, (t, img) in enumerate(frames):
            x = (i % cols) * tw; y = (i // cols) * (th + 20)
            sheet.paste(img.resize((tw, th)), (x, y))
            dr.text((x + 4, y + th + 3), f"t={t:.1f}s", fill=(30, 30, 30))
        os.makedirs(os.path.dirname(os.path.abspath(out_sheet)), exist_ok=True)
        sheet.save(out_sheet, quality=88)
    if verbose:
        if not issues:
            print(f"画面自检通过：采样 {len(frames)} 帧，无空屏/卡帧，确定性 OK")
        else:
            print(f"画面自检：{len(issues)} 项问题")
            for it in issues:
                print("  -", it["msg"])
        if out_sheet:
            print("总览图：", out_sheet)
    return issues


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as f:
        cfg = json.load(f)
    sample = 12
    out = None
    if "--sample" in sys.argv:
        sample = int(sys.argv[sys.argv.index("--sample") + 1])
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    W, H = map(int, cfg.get("size", [1080, 1920]))
    ctx = RenderContext(cfg, W, H, ss=2, timeline=Timeline(), fps=int(cfg.get("fps", 24)))
    issues = inspect(ctx, sample=sample, out_sheet=out)
    if issues:
        sys.exit(1)


if __name__ == "__main__":
    main()
