#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""clean_hand.py — 重建手部素材：去残影、补皮肤、重绘完整笔身、修正笔尖锚点。

原始素材 hand_source_original.png 是从视频帧粗糙抠图得到的，存在：
  a. 半透明背景线稿残留（显示器 / WiFi 图标 / 文字碎片）
  b. 掌心一块纯色矩形补丁，带 84px 直线接缝
  c. 笔身中段被补丁擦掉，只剩鼻尖碎片和橙色笔帽
  d. 代码里的笔尖锚点落在残留图标上（该处 alpha = 0）

本脚本输出：
  assets/hand.png            重建后的手 + 笔（RGBA）
  assets/hand_pen_mask.png   笔杆蒙版（白=笔杆，供 "笔杆随线条变色" 使用）
  assets/hand.json           笔尖锚点等元数据（引擎读取）
  assets/hand_preview.png    审图用：品红底 + 线条测试图

用法：python scripts/clean_hand.py [--preview]
依赖：Pillow、numpy（仅本脚本需要 numpy，引擎运行时不需要）。
坐标全部相对原始 205×230 素材；顶部补 PAD_T 像素给圆弧指尖留空间。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SKILL_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ASSETS = os.path.join(SKILL_ROOT, "assets")
SRC = os.path.join(ASSETS, "hand_source_original.png")
PAD_T = 12
PATCH_RGB = np.array([227.0, 168.0, 130.0])

# ---- 几何参数（原始素材坐标，实测得到）----
PEN_TIP = (15.0, 56.0)      # 笔尖：拇指与食指之间的空隙
PEN_END = (131.0, 133.0)    # 笔帽末端
WEDGE = [(73, 87), (96, 87), (138, 115), (138, 124), (98, 124)]  # 被抠空的镂空楔形（向右下开口）
DOME_X0, DOME_C, DOME_R, DOME_H = 0, 32, 40, 9                   # 食指顶部圆弧
BULGE_Y0, BULGE_Y1, BULGE_H = 52, 116, 5                          # 掌缘微凸
WRIST_A, WRIST_B = (60.0, 127.0), (165.0, 224.0)                 # 前臂轴向
WRIST_FADE_START, WRIST_FADE_END = 112.0, 150.0                   # 前臂末端渐隐


def load_source():
    if not os.path.isfile(SRC):
        sys.exit("找不到原始素材：" + SRC)
    return np.asarray(Image.open(SRC).convert("RGBA")).astype(np.float64)


def drop_small_components(solid, min_size=300):
    h, w = solid.shape
    seen = np.zeros_like(solid, bool)
    keep = np.zeros_like(solid, bool)
    ys, xs = np.where(solid)
    for y0, x0 in zip(ys, xs):
        if seen[y0, x0]:
            continue
        stack = [(x0, y0)]
        seen[y0, x0] = True
        comp = []
        while stack:
            x, y = stack.pop()
            comp.append((x, y))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and solid[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((nx, ny))
        if len(comp) >= min_size:
            for x, y in comp:
                keep[y, x] = True
    return keep


def dilate(mask, r=1):
    out = mask.copy()
    for _ in range(r):
        m = out.copy()
        m[1:] |= out[:-1]; m[:-1] |= out[1:]
        m[:, 1:] |= out[:, :-1]; m[:, :-1] |= out[:, 1:]
        out = m
    return out


def harmonic_fill(img, fixed, unknown, iters=2500):
    """拉普拉斯调和插值：unknown 区域由 fixed 区域的边界值平滑求解。"""
    h, w = fixed.shape
    known = fixed | unknown
    work = img.copy()
    work[unknown] = work[fixed & ~unknown].mean(axis=0) if (fixed & ~unknown).any() else PATCH_RGB
    for _ in range(iters):
        acc = np.zeros_like(work)
        cnt = np.zeros((h, w, 1))
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            src = np.roll(work, (dy, dx), axis=(0, 1))
            m = np.roll(known, (dy, dx), axis=(0, 1))
            if dy == 1:
                m[0] = False
            elif dy == -1:
                m[-1] = False
            if dx == 1:
                m[:, 0] = False
            elif dx == -1:
                m[:, -1] = False
            acc += src * m[..., None]
            cnt += m[..., None]
        avg = acc / np.maximum(cnt, 1)
        upd = unknown & (cnt[..., 0] > 0)
        work[upd] = avg[upd]
    return work


def extend_edges(img, opaque, iters=300):
    """把不透明区域的颜色向外延伸，消除边缘的底色污染（去污）。"""
    h, w = opaque.shape
    known = opaque.copy()
    work = img.copy()
    for _ in range(iters):
        acc = np.zeros_like(work)
        cnt = np.zeros((h, w, 1))
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            src = np.roll(work, (dy, dx), axis=(0, 1))
            m = np.roll(known, (dy, dx), axis=(0, 1))
            if dy == 1:
                m[0] = False
            elif dy == -1:
                m[-1] = False
            if dx == 1:
                m[:, 0] = False
            elif dx == -1:
                m[:, -1] = False
            acc += src * m[..., None]
            cnt += m[..., None]
        upd = (~known) & (cnt[..., 0] > 0)
        work[upd] = (acc / np.maximum(cnt, 1))[upd]
        known |= upd
        if known.all():
            break
    return work


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def build_pen(shape, offset_y):
    """程序化重绘一根完整的细马克笔。返回 (RGB, alpha 0~1, 笔杆蒙版)。"""
    h, w = shape
    T = np.array([PEN_TIP[0], PEN_TIP[1] + offset_y])
    E = np.array([PEN_END[0], PEN_END[1] + offset_y])
    L = float(np.linalg.norm(E - T))
    d = (E - T) / L
    n = np.array([-d[1], d[0]])            # 指向左下的一侧（背光侧）
    yy, xx = np.mgrid[0:h, 0:w]
    px = xx - T[0]
    py = yy - T[1]
    s = px * d[0] + py * d[1]
    u = px * n[0] + py * n[1]

    # 半宽剖面：笔尖 → 锥形鼻 → 笔杆 → 笔帽
    hw = np.full(s.shape, 4.6)
    hw = np.where(s < 5.0, 1.5, hw)
    nose = (s >= 5.0) & (s < 26.0)
    hw = np.where(nose, 2.2 + (4.6 - 2.2) * (s - 5.0) / 21.0, hw)
    hw = np.where(s >= L - 17.0, 5.2, hw)
    # 圆头笔帽末端
    cap_center = L - 5.2
    round_end = s > cap_center
    hw = np.where(round_end, np.sqrt(np.maximum(5.2 ** 2 - (s - cap_center) ** 2, 0)), hw)
    cov = np.clip(hw - np.abs(u) + 0.5, 0, 1)
    cov = np.where((s < 0) | (s > L), 0, cov)

    t = np.abs(u) / np.maximum(hw, 1e-6)
    tl = np.clip(u / np.maximum(hw, 1e-6), 0, 1)
    shade = 1 - 0.20 * smoothstep(0.45, 1.0, t) - 0.10 * smoothstep(0.0, 1.0, tl)
    body = np.array([246.0, 244.0, 241.0])[None, None, :] * shade[..., None]
    capc = np.array([236.0, 112.0, 52.0])[None, None, :] * (1 - 0.30 * smoothstep(0.35, 1.0, t)
                                                              - 0.12 * smoothstep(0.0, 1.0, tl))[..., None]
    col = body.copy()
    col = np.where((s >= L - 18.5)[..., None] & (s < L - 16.0)[..., None],
                   np.array([172.0, 168.0, 166.0])[None, None, :], col)
    col = np.where((s >= L - 16.0)[..., None], capc, col)
    col = np.where((s < 5.0)[..., None], np.array([58.0, 54.0, 56.0])[None, None, :], col)
    # 轮廓线
    edge = (np.abs(u) > hw - 0.9) & (cov > 0)
    outline = np.where((s >= L - 16.0)[..., None],
                       np.array([150.0, 66.0, 34.0])[None, None, :],
                       np.array([118.0, 110.0, 106.0])[None, None, :])
    col = np.where(edge[..., None], col * 0.3 + outline * 0.7, col)
    body_mask = (cov > 0.5) & (s >= 5.0) & (s < L - 17.0)
    return col, cov, body_mask


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()

    src = load_source()
    h, w = src.shape[:2]
    A = src[..., 3]
    R, G, B = src[..., 0], src[..., 1], src[..., 2]
    solid = A >= 240
    solid = drop_small_components(solid)

    # 分类：补丁 / 笔的碎片 / 空洞
    #   皮肤 G-B 约 30~40；旧笔碎片偏灰偏粉 G-B < 22 —— 用 G-B 比 R-G 可靠
    patch = solid & (np.abs(src[..., :3] - PATCH_RGB).max(axis=2) <= 3)
    frag = solid & ((G - B) < 22)
    frag |= solid & (R - G > 100)
    frag = dilate(frag, 3) & (solid | patch)
    # 不要"填洞"：原始 solid 里指缝、笔杆遮挡处的空白本就应该透明。
    # 曾经用 ImageDraw.floodfill 从四边泛洪找内孔，但 Pillow 13 下 thresh=0
    # 灌入 0 像素，导致整张画布非实心区全被判成内孔并填成皮肤，出现全宽矩形色块。
    # 只处理三类需要修复的区域：色块补丁、笔的碎片、抠图边缘的底色污染。
    inner = ~dilate(~solid, 1)
    boundary = solid & ~inner
    unknown = patch | frag | boundary
    # 食指顶部圆弧
    top = np.full(w, -1)
    for x in range(w):
        col = np.where(solid[25:60, x])[0]
        if len(col):
            top[x] = 25 + col[0]
    for x in range(DOME_X0, DOME_C + DOME_R):
        if top[x] < 0:
            continue
        hh = DOME_H * np.sqrt(max(0.0, 1 - ((x - DOME_C) / DOME_R) ** 2))
        y0 = int(np.floor(top[x] - hh))
        unknown[max(0, y0):int(top[x]), x] = True
    # 掌缘微凸
    for y in range(BULGE_Y0, BULGE_Y1):
        xs = np.where(solid[y, 60:])[0]
        if not len(xs):
            continue
        xr = 60 + xs.max()
        b = int(round(BULGE_H * np.sin(np.pi * (y - BULGE_Y0) / (BULGE_Y1 - BULGE_Y0))))
        if xr + 1 < w:
            unknown[y, xr + 1:min(w, xr + 1 + b)] = True

    opaque = solid | unknown
    fixed = opaque & ~unknown

    # 顶部补边后求解
    H2 = h + PAD_T
    img = np.zeros((H2, w, 3))
    img[PAD_T:] = src[..., :3]
    fixed2 = np.zeros((H2, w), bool)
    fixed2[PAD_T:] = fixed
    unk2 = np.zeros((H2, w), bool)
    unk2[PAD_T:] = unknown
    img = harmonic_fill(img, fixed2, unk2)
    op2 = np.zeros((H2, w), bool)
    op2[PAD_T:] = opaque

    # 轮廓平滑 + 抗锯齿（8 位足够）
    m2 = np.asarray(Image.fromarray((op2 * 255).astype(np.uint8), "L")
                    .filter(ImageFilter.GaussianBlur(2.0))) > 127
    alpha = np.asarray(Image.fromarray((m2 * 255).astype(np.uint8), "L")
                       .filter(ImageFilter.GaussianBlur(0.8))).astype(np.float64)
    # 前臂末端渐隐
    yy, xx = np.mgrid[0:H2, 0:w]
    ax = np.array(WRIST_B) - np.array(WRIST_A)
    ax = ax / np.linalg.norm(ax)
    s_ax = (xx - WRIST_A[0]) * ax[0] + ((yy - PAD_T) - WRIST_A[1]) * ax[1]
    fade = 1 - smoothstep(WRIST_FADE_START, WRIST_FADE_END, s_ax)
    alpha = alpha * fade
    rgb = extend_edges(img, m2)

    hand = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0, 255)]).astype(np.uint8), "RGBA")

    # 程序化笔身
    pcol, pcov, body_mask = build_pen((H2, w), PAD_T)
    pen = Image.fromarray(np.dstack([np.clip(pcol, 0, 255), pcov * 255]).astype(np.uint8), "RGBA")
    pen = pen.filter(ImageFilter.GaussianBlur(0.35))
    out = Image.new("RGBA", (w, H2), (0, 0, 0, 0))
    out.alpha_composite(hand)
    out.alpha_composite(pen)
    out.save(os.path.join(ASSETS, "hand.png"))
    Image.fromarray((body_mask * 255).astype(np.uint8), "L").save(os.path.join(ASSETS, "hand_pen_mask.png"))

    meta = {
        "anchor": [PEN_TIP[0], PEN_TIP[1] + PAD_T],
        "source_width": w,
        "source_height": H2,
        "pen_tip_src": list(PEN_TIP),
        "note": "anchor 为笔尖在 hand.png 原始像素中的坐标；引擎按显示宽度等比缩放。",
    }
    with open(os.path.join(ASSETS, "hand.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("OK hand.png", out.size, "anchor", meta["anchor"])

    if args.preview:
        big = out.resize((w * 6, H2 * 6), Image.LANCZOS)
        mag = Image.new("RGBA", big.size, (255, 0, 255, 255))
        mag.alpha_composite(big)
        mag.convert("RGB").save(os.path.join(ASSETS, "hand_preview.png"))
        print("OK hand_preview.png（6 倍，品红底）")


if __name__ == "__main__":
    main()
