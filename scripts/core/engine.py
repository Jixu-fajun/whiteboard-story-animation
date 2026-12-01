#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""engine.py — 手绘白板 v2 渲染引擎（单一真源）。

架构：
    frame_at(t)  = 任意时刻 t 的确定性帧 —— 唯一画面真源
    render()     = 顺序调用 frame_at(t) 并喂给 ffmpeg；增量画布仅作性能缓存

关键不变量：
- 手抖 seed 由顶点坐标推导（确定性），故任意 t 重放得到的像素与顺序渲染完全一致
- 所有颜色由 core.theme 解析后注入；线条支持调色板色名 / 十六进制，闭合路径支持填充
- 字体默认小米字体 MiSans（core.paths 跨平台探测，SKILL 内置）
- 背景由 RenderContext._make_background 一次性生成（纸面色 + 暗角 / 点阵 / 方格）
- 手部素材 assets/hand.png 笔尖锚点读自 assets/hand.json

seek 路径按整帧步长从幕首重放，与顺序渲染的 draw_delta 分段点完全一致。
"""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import paths
from .theme import resolve as resolve_theme, color_of, mix, tint

# ---------------- SVG 路径解析（沿用 A） ----------------
_TOKEN = re.compile(r"([MmLlHhVvCcQqZz])|(-?\d+(?:\.\d+)?)")


def parse_path(d):
    toks = [(m.group(1), m.group(2)) for m in _TOKEN.finditer(d)]
    i = 0; cmd = None; x = y = 0.0; x0 = y0 = 0.0
    pts = []

    def num():
        nonlocal i
        v = float(toks[i][1] if toks[i][1] is not None else toks[i][0]); i += 1
        return v

    def peek_is_num():
        return i < len(toks) and toks[i][1] is not None

    while i < len(toks):
        if toks[i][0] is not None:
            cmd = toks[i][0]; i += 1
        rel = cmd.islower(); c = cmd.upper()
        if c == "M":
            nx, ny = num(), num()
            if rel: nx += x; ny += y
            x, y = nx, ny; x0, y0 = x, y
            pts.append((True, x, y))
            cmd = "l" if rel else "L"
        elif c == "L":
            nx, ny = num(), num()
            if rel: nx += x; ny += y
            x, y = nx, ny
            pts.append((False, x, y))
        elif c == "H":
            nx = num()
            if rel: nx += x
            x = nx
            pts.append((False, x, y))
        elif c == "V":
            ny = num()
            if rel: ny += y
            y = ny
            pts.append((False, x, y))
        elif c == "C":
            x1, y1, x2, y2, x3, y3 = num(), num(), num(), num(), num(), num()
            if rel:
                x1 += x; y1 += y; x2 += x; y2 += y; x3 += x; y3 += y
            sx, sy = x, y
            for k in range(1, 25):
                t = k / 24.0; mt = 1 - t
                bx = mt**3*sx + 3*mt*mt*t*x1 + 3*mt*t*t*x2 + t**3*x3
                by = mt**3*sy + 3*mt*mt*t*y1 + 3*mt*t*t*y2 + t**3*y3
                pts.append((False, bx, by))
            x, y = x3, y3
        elif c == "Q":
            x1, y1, x2, y2 = num(), num(), num(), num()
            if rel:
                x1 += x; y1 += y; x2 += x; y2 += y
            sx, sy = x, y
            for k in range(1, 17):
                t = k / 16.0; mt = 1 - t
                bx = mt*mt*sx + 2*mt*t*x1 + t*t*x2
                by = mt*mt*sy + 2*mt*t*y1 + t*t*y2
                pts.append((False, bx, by))
            x, y = x2, y2
        elif c == "Z":
            pts.append((False, x0, y0))
            x, y = x0, y0
        else:
            raise ValueError("不支持的命令: " + cmd)
        if not peek_is_num() and i < len(toks) and toks[i][0] is None:
            raise ValueError("解析失败 at %d" % i)
    return pts


def circle_d(cx, cy, r, ry=None):
    ry = r if ry is None else ry
    kx, ky = 0.5523 * r, 0.5523 * ry
    return ("M%g %g C%g %g %g %g %g %g C%g %g %g %g %g %g "
            "C%g %g %g %g %g %g C%g %g %g %g %g %g Z" % (
        cx+r, cy, cx+r, cy+ky, cx+kx, cy+ry, cx, cy+ry,
        cx-kx, cy+ry, cx-r, cy+ky, cx-r, cy,
        cx-r, cy-ky, cx-kx, cy-ry, cx, cy-ry,
        cx+kx, cy-ry, cx+r, cy-ky, cx+r, cy))


def poly_lengths(pts):
    lens = [0.0]; total = 0.0
    for k in range(1, len(pts)):
        if pts[k][0]:
            lens.append(0.0)
        else:
            dx = pts[k][1]-pts[k-1][1]; dy = pts[k][2]-pts[k-1][2]
            l = math.hypot(dx, dy); lens.append(l); total += l
    return lens, total


def element_bbox(e):
    if e.get("type") == "path":
        pts = parse_path(e["d"])
        at = e.get("at", [0, 0]); sc = e.get("scale", 1.0)
        xs = [x * sc + at[0] for _, x, _ in pts]
        ys = [y * sc + at[1] for _, _, y in pts]
        return min(xs), min(ys), max(xs), max(ys)
    at = e.get("at", [0, 0])
    if e.get("type") == "text":
        size = e.get("size", 54)
        return at[0], at[1], at[0] + len(e.get("text", "")) * size * 0.65, at[1] + size
    if e.get("type") == "tag":
        return at[0], at[1], at[0] + len(e.get("text", "")) * 24 + 30, at[1] + 46
    return at[0], at[1], at[0], at[1]


def apply_grid_layout(sc, W, H):
    layout = sc.get("layout")
    if not layout:
        return
    groups = {}
    for e in sc.get("elements", []):
        groups.setdefault(e.get("group", "default"), []).append(e)
    count = len(groups)
    if not count:
        return
    gap = layout.get("gap", 40)
    margin = layout.get("margin", 50)
    top = layout.get("top", 170)
    bottom = layout.get("bottom", 430)
    auto_tags = layout.get("auto_tags", False)
    cell_w = (W - 2 * margin - gap * (count - 1)) / count
    available_h = bottom - top - (55 if auto_tags else 0)
    for i, (_, elements) in enumerate(groups.items()):
        positioned = [e for e in elements if not (auto_tags and e.get("type") == "tag")]
        boxes = [element_bbox(e) for e in positioned]
        if not boxes:
            continue
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        bw, bh = x1 - x0, y1 - y0
        scale = layout.get("scale", 1.0)
        if bw > 0:
            scale = min(scale, cell_w / bw)
        if bh > 0:
            scale = min(scale, available_h / bh)
        cell_x = margin + i * (cell_w + gap)
        dx = cell_x + (cell_w - bw * scale) / 2 - x0 * scale
        dy = top + (available_h - bh * scale) / 2 - y0 * scale
        for e in elements:
            if auto_tags and e.get("type") == "tag":
                tag_w = len(e.get("text", "")) * 24 + 30
                e["at"] = [cell_x + (cell_w - tag_w) / 2, bottom - 46]
                continue
            at = e.get("at", [0, 0])
            e["at"] = [at[0] * scale + dx, at[1] * scale + dy]
            if e.get("type") == "path" and scale != 1:
                e["scale"] = e.get("scale", 1.0) * scale
            if e.get("type") == "text" and scale != 1:
                e["size"] = round(e.get("size", 54) * scale)


# ---------------- 字体 ----------------
_FONT_CACHE = {}
_STYLE_FALLBACK = {"regular": ("regular",), "medium": ("medium", "regular"),
                   "bold": ("bold", "medium", "regular")}


def font(size, style="regular"):
    f = None
    for st in _STYLE_FALLBACK.get(style, ("regular",)):
        f = paths.find_font(st)
        if f:
            break
    if not f:
        return ImageFont.load_default()
    key = (f, size)
    if key not in _FONT_CACHE:
        try:
            _FONT_CACHE[key] = ImageFont.truetype(f, size, index=0)
        except Exception:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


# ---------------- 绘制元素 ----------------
class Stroke:
    def __init__(self, el, ss=1, colors=None):
        colors = colors or {}
        self.ss = ss
        self.color = color_of(colors, el.get("color"), colors.get("ink", (43, 43, 43)))
        self.width = el.get("width", 6)
        self.fill = None
        self.fill_alpha = 1.0
        if el.get("fill") is not None:
            self.fill = color_of(colors, el["fill"], self.color)
            self.fill_alpha = max(0.0, min(1.0, float(el.get("fill_alpha", 1.0))))
        raw = parse_path(el["d"])
        at = el.get("at", [0, 0]); sc = el.get("scale", 1.0)
        pts = [(u, x*sc + at[0], y*sc + at[1]) for u, x, y in raw]
        sub = pts[:1]
        for p in pts[1:]:
            if not p[0]:
                x0, y0 = sub[-1][1], sub[-1][2]
                n = int(math.hypot(p[1]-x0, p[2]-y0) // 22)
                for k in range(1, n+1):
                    sub.append((False, x0+(p[1]-x0)*k/(n+1), y0+(p[2]-y0)*k/(n+1)))
            sub.append(p)
        self.pts = sub
        self.lens, self.total = poly_lengths(self.pts)
        if not el.get("smooth") and self.total >= 30:
            wob = min(0.35, 0.12 + self.total * 0.00015)
            seed = self.pts[0][1] * 0.7 + self.pts[0][2] * 1.3
            self.pts = [(u, x + wob * math.sin(i * 1.7 + seed),
                         y + wob * math.cos(i * 2.3 + seed))
                        for i, (u, x, y) in enumerate(self.pts)]
        self.render_pts = [(u, x * self.ss, y * self.ss) for u, x, y in self.pts]
        self.render_lens, self.render_total = poly_lengths(self.render_pts)
        # 子路径 → 多边形（供填充）
        self.polys = []
        cur = []
        for u, x, y in self.render_pts:
            if u and cur:
                self.polys.append(cur); cur = []
            cur.append((x, y))
        if cur:
            self.polys.append(cur)

    def point_at(self, target):
        pts = self.render_pts
        pen = (pts[0][1], pts[0][2])
        if target <= 0:
            return pen
        acc = 0.0
        for k, p in enumerate(pts):
            if p[0]:
                pen = (p[1], p[2]); continue
            seg = self.render_lens[k]
            if acc + seg >= target and seg > 0:
                r = (target - acc) / seg
                return (pts[k-1][1] + (p[1]-pts[k-1][1]) * r,
                        pts[k-1][2] + (p[2]-pts[k-1][2]) * r)
            pen = (p[1], p[2]); acc += seg
        return pen

    def draw_delta(self, dr, start, end):
        """只补画 start～end 之间的新增线段。圆头：每段末端补一个圆片作圆角接头。"""
        if end <= start:
            return self.point_at(end)
        pts = self.render_pts
        width = max(1, round(self.width * self.ss))
        r = width / 2.0
        acc = 0.0
        tip = None
        if start <= 0.0:
            tip = pts[0]
            dr.ellipse([tip[1]-r, tip[2]-r, tip[1]+r, tip[2]+r], fill=self.color)
        for k, p in enumerate(pts):
            if p[0]:
                continue
            seg = self.render_lens[k]
            if seg > 0:
                a = max(start, acc); b = min(end, acc + seg)
                if b > a:
                    ra = (a - acc) / seg; rb = (b - acc) / seg
                    pa = (pts[k-1][1] + (p[1]-pts[k-1][1]) * ra,
                          pts[k-1][2] + (p[2]-pts[k-1][2]) * ra)
                    pb = (pts[k-1][1] + (p[1]-pts[k-1][1]) * rb,
                          pts[k-1][2] + (p[2]-pts[k-1][2]) * rb)
                    dr.line([pa, pb], fill=self.color, width=width)
                    dr.ellipse([pb[0]-r, pb[1]-r, pb[0]+r, pb[1]+r], fill=self.color)
                    tip = (False, pb[0], pb[1])
            acc += seg
        return self.point_at(end)

    def draw(self, dr, frac):
        if frac <= 0:
            pts = self.render_pts
            return pts[0][1], pts[0][2]
        return self.draw_delta(dr, 0.0, self.render_total * frac)

    def draw_fill(self, dr, colors):
        """闭合子路径填充为淡色；随后调用方需重描轮廓。"""
        if not self.fill:
            return
        a = int(255 * self.fill_alpha)
        fill = tint(colors, self.fill, colors["fill_mix"])
        for poly in self.polys:
            if len(poly) >= 3:
                dr.polygon(poly, fill=fill + (a,))


class TextEl:
    def __init__(self, el, ss=1, colors=None):
        colors = colors or {}
        self.theme = colors
        self.text = el["text"]
        sc = el.get("scale")
        if sc:
            pl = el.get("place", [0, 0]); a = el.get("at", [60, 300])
            self.at = [a[0]*sc + pl[0], a[1]*sc + pl[1]]
            self.size = int(el.get("size", 54) * sc)
        else:
            self.at = el.get("at", [60, 300])
            self.size = el.get("size", 54)
        self.at = [self.at[0] * ss, self.at[1] * ss]
        self.size = max(1, round(self.size * ss))
        self.color = color_of(colors, el.get("color"), colors.get("ink", (43, 43, 43)))
        self.bold = el.get("bold", False)
        self.highlight = None
        if el.get("highlight"):
            spec = el["highlight"]
            self.highlight = color_of(colors, spec if isinstance(spec, str) else None, self.color)

    def draw(self, dr, frac):
        """左→右擦除式书写。带 highlight 时先铺一条荧光笔衬底。返回 (RGBA 覆盖层, 粘贴位置)。"""
        if frac <= 0:
            return None
        f = font(self.size, "bold" if self.bold else "regular")
        bbox = dr.textbbox((0, 0), self.text, font=f)
        w = bbox[2]-bbox[0]
        pad = int(self.size * 0.26) if self.highlight else 0
        ov_w = w + 20 + pad * 2
        ov_h = int(self.size * 1.42) + 30
        overlay = Image.new("RGBA", (ov_w, ov_h), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        if self.highlight:
            band = tint(self.theme, self.highlight, self.theme["highlight_mix"])
            by0 = 10 + int(self.size * 0.06)
            by1 = 10 + int(self.size * 0.98)
            od.rounded_rectangle([pad * 0.35, by0, ov_w - pad * 0.35, by1],
                                 radius=int(self.size * 0.16), fill=band + (238,))
        od.text((pad + 10-bbox[0], 10-bbox[1]), self.text, font=f, fill=self.color)
        mask = Image.new("L", overlay.size, 0)
        md = ImageDraw.Draw(mask)
        md.rectangle([0, 0, pad + 10 + w*frac + (int(self.size*0.12) if self.highlight else 0), ov_h], fill=255)
        overlay.putalpha(ImageChops.multiply(overlay.getchannel("A"), mask))
        return overlay, (self.at[0] - pad, self.at[1])


    def text_w(self, dr):
        f = font(self.size, "bold" if self.bold else "regular")
        return dr.textlength(self.text, font=f)


class Tag:
    def __init__(self, el, reference_style=False, ss=1, colors=None):
        colors = colors or {}
        self.theme = colors
        self.text = el["text"]; self.at = el.get("at", [60, 500])
        self.reference_style = reference_style; self.ss = ss
        self.ink = colors.get("ink", (43, 43, 43))
        self.tone = color_of(colors, el.get("tone"), colors.get("accent", (232, 114, 42)))

    def draw(self, dr, frac):
        """圆角药丸标签：淡色底 + 左侧色条 + 深色文字，随进度淡入上浮。"""
        if frac <= 0:
            return
        ss = self.ss
        a = int(255 * min(1, frac))
        rise = int(14 * (1 - min(1, frac))) * ss
        x, y = self.at[0] * ss, self.at[1] * ss + rise
        size = (22 if self.reference_style else 38) * ss
        f = font(round(size), "medium")
        tw = dr.textlength(self.text, font=f)
        h = size * 1.28
        bar = max(2.0, size * 0.13)
        pad = size * 0.5
        w = tw + bar + pad * 1.5
        pill = tint(self.theme, self.tone, self.theme["tag_mix"])
        txt = mix(self.tone, self.ink, 0.38)
        dr.rounded_rectangle([x, y, x + w, y + h], radius=int(h / 2), fill=pill + (a,))
        dr.rounded_rectangle([x, y, x + bar, y + h], radius=int(bar * 0.5), fill=self.tone + (a,))
        dr.text((x + bar + pad * 0.75, y + (h - size) / 2 - size * 0.04), self.text,
                font=f, fill=txt + (a,))


def _vcenter(strokes, texts, tags, W, H, top=280, bottom=None):
    """9:16 竖屏：把绘图区整体垂直居中到标题与字幕之间，只移 y、不动 x。

    注意：实际绘制用的是 render_pts（超采样坐标），必须与 pts 同步平移。
    只改 pts 会让线条不动、文字和标签动，二者错位。
    仅对竖屏（H > W）生效；横屏/方形沿用原始坐标，避免把图形推出画面。
    """
    if H <= W:
        return
    bottom = H - 340 if bottom is None else bottom
    ys = []
    for s in strokes:
        for _, x, y in s.pts:
            ys.append(y)
    for te, _ in texts:
        ys.append(te.at[1]); ys.append(te.at[1] + te.size)
    for tg, _ in tags:
        ys.append(tg.at[1]); ys.append(tg.at[1] + 46)
    if not ys:
        return
    lo, hi = min(ys), max(ys)
    dy = (top + bottom) / 2 - (lo + hi) / 2
    dy = min(dy, bottom - hi)
    dy = max(dy, top - lo)
    if abs(dy) < 1:
        return
    for s in strokes:
        s.pts = [(u, x, y + dy) for u, x, y in s.pts]
        ss = s.ss
        s.render_pts = [(u, x * ss, y * ss) for u, x, y in s.pts]
        s.polys = [[(px, py + dy * ss) for px, py in poly] for poly in s.polys]
    for te, _ in texts:
        te.at = [te.at[0], te.at[1] + dy]
    for tg, _ in tags:
        tg.at = [tg.at[0], tg.at[1] + dy]


def text_w(dr, s, f):
    b = dr.textbbox((0, 0), s, font=f)
    return b[2] - b[0]


def wrap(dr, s, f, maxw):
    lines, cur = [], ""
    for ch in s:
        if ch == "\n" or text_w(dr, cur + ch, f) > maxw:
            lines.append(cur); cur = "" if ch == "\n" else ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    # 避免标点孤行：行首的中英文标点回移到上一行末尾
    leading_punc = set("。，、；：！？）】》」』,.!?;:)]}")
    i = len(lines) - 1
    while i > 0:
        while lines[i] and lines[i][0] in leading_punc:
            lines[i - 1] += lines[i][0]
            lines[i] = lines[i][1:]
        if not lines[i]:
            lines.pop(i)
        i -= 1
    return lines


# 安全区预设：竖屏发布到短视频平台时，标题 / 内容 / 字幕避开平台 UI
SAFE_AREAS = {
    # 抖音：顶部栏约占 8%，右侧按钮列 50%~85%，底部文案区约 78% 以下
    "douyin": {"title_y": 0.105, "top": 0.175, "bottom": 0.705, "sub_y": 0.765},
    "shipinhao": {"title_y": 0.10, "top": 0.165, "bottom": 0.715, "sub_y": 0.775},
    "xiaohongshu": {"title_y": 0.10, "top": 0.165, "bottom": 0.735, "sub_y": 0.79},
}


class RenderContext:
    """渲染上下文：构建一次，供任意 t 的 frame_at(t) 使用。

    attributes:
        scenes   — 排好时间线的场景列表
        starts   — 各场景全局起始秒
        total    — 全片时长
        colors   — 解析后的主题（RGB 元组 + 调色板 + 派生比例）
        bg       — 背景层（纸面色 + 暗角/点阵/方格），超采样分辨率
    """

    def __init__(self, cfg, W, H, ss=3, theme=None, background=None, timeline=None, fps=None,
                 background_style=None):
        self.cfg = cfg
        self.W, self.H, self.ss = W, H, ss
        self.fps = fps or int(cfg.get("fps", 24))
        self.colors = resolve_theme(theme, background or cfg.get("background"),
                                    background_style or cfg.get("background_style"))
        self.reference_style = bool(cfg.get("reference_style", False))
        self.timeline = timeline
        self._resolve_layout()
        self.bg = self._make_background()
        self._load_hand()
        self.scenes = self._build_scenes()
        self.starts = []
        acc = 0.0
        for sc in self.scenes:
            self.starts.append(acc)
            acc += sc["dur"] + self.trans
        self.total = acc
        self.title_font = font((32 if self.reference_style else 64) * ss, "bold")
        self.sub_font = font((28 if self.reference_style else 46) * ss, "regular")
        self.wm_font = font(30 * ss, "regular")

    @property
    def trans(self):
        return self.cfg.get("transition", 0.4)

    # ---- 版式 ----
    def _resolve_layout(self):
        W, H = self.W, self.H
        self.title_y, self.content_top, self.content_bottom, self.sub_y = 96, 280, H - 340, H - 120
        area = self.cfg.get("safe_area")
        if not area or self.reference_style or W >= H:
            return
        spec = SAFE_AREAS.get(area, area if isinstance(area, dict) else None)
        if not isinstance(spec, dict):
            return
        g = lambda k, d: int(round(H * spec[k])) if k in spec else d
        self.title_y = g("title_y", self.title_y)
        self.content_top = g("top", self.content_top)
        self.content_bottom = g("bottom", self.content_bottom)
        self.sub_y = g("sub_y", self.sub_y)

    # ---- 背景 ----
    def _make_background(self):
        W, H, ss = self.W, self.H, self.ss
        paper = self.colors["paper"]
        style = self.colors["background_style"]
        img = Image.new("RGB", (W * ss, H * ss), paper)
        ink = self.colors["ink"]
        if style == "soft":
            # 极轻暗角：小图算径向衰减再放大，中心到边缘约 -3.5%
            sw = 48
            sh = max(32, int(round(48 * H / W)))
            small = Image.new("L", (sw, sh))
            px = small.load()
            cx, cy = (sw - 1) / 2, (sh - 1) / 2
            rmax = math.hypot(cx, cy)
            for yy in range(sh):
                for xx in range(sw):
                    rr = math.hypot(xx - cx, yy - cy) / rmax
                    px[xx, yy] = int(255 * 0.35 * rr * rr)
            mask = small.resize(img.size, Image.BICUBIC)
            darker = Image.new("RGB", img.size, tuple(int(c * 0.90) for c in paper))
            img = Image.composite(darker, img, mask)
        elif style == "dots":
            dr = ImageDraw.Draw(img)
            step = 36 * ss
            rad = 1.1 * ss
            col = mix(paper, ink, 0.11)
            yy = step / 2
            while yy < H * ss:
                xx = step / 2
                while xx < W * ss:
                    dr.ellipse([xx - rad, yy - rad, xx + rad, yy + rad], fill=col)
                    xx += step
                yy += step
        elif style == "grid":
            dr = ImageDraw.Draw(img)
            step = 60 * ss
            col = mix(paper, ink, 0.075)
            xx = step
            while xx < W * ss:
                dr.line([(xx, 0), (xx, H * ss)], fill=col, width=max(1, ss))
                xx += step
            yy = step
            while yy < H * ss:
                dr.line([(0, yy), (W * ss, yy)], fill=col, width=max(1, ss))
                yy += step
        return img

    # ---- 手 ----
    def _load_hand(self):
        self.hand = None
        self.hand_w = 0
        self.hand_anchor = (0, 0)
        self.pen_mask = None
        self._hand_variants = {}
        self.pen_follows_ink = bool(self.cfg.get("pen_follows_ink"))
        # 手部素材锁定为主 SKILL 的 drawing-hand.png（笔杆印『姜哥爱胡说』）
        # 可通过 hand_asset 覆盖；配套锚点文件自动推断：
        #   drawing-hand.png -> hand_drawing.json；hand.png -> hand.json
        hand_asset = self.cfg.get("hand_asset") or "drawing-hand.png"
        hand_path = paths.asset(hand_asset)
        if not os.path.exists(hand_path):
            hand_asset = "hand.png"
            hand_path = paths.asset(hand_asset)
        stem = os.path.splitext(hand_asset)[0]
        meta_name = "hand_drawing.json" if hand_asset == "drawing-hand.png" else "hand.json"
        if not os.path.exists(paths.asset(meta_name)):
            meta_name = "hand.json"
        hand = Image.open(hand_path).convert("RGBA")
        src_w = hand.width
        meta = {}
        meta_path = paths.asset(meta_name)
        if os.path.exists(meta_path):
            try:
                with open(meta_path, encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}
        src_w = float(meta.get("source_width") or src_w)
        default_w = 300 if self.reference_style else 360
        try:
            target_w = int(float(self.cfg.get("hand_width", default_w)))
        except (TypeError, ValueError):
            target_w = default_w
        hw = target_w * self.ss
        k = hw / src_w
        hh = max(1, int(round(hand.height * k)))
        hand = hand.resize((hw, hh), Image.LANCZOS)
        # 大尺寸源图无需锐化；小图（旧 hand.png 205px）保留锐化
        if src_w < 300:
            rgb = hand.convert("RGB").filter(ImageFilter.UnsharpMask(radius=2.0, percent=55, threshold=3))
            hand = Image.merge("RGBA", (*rgb.split(), hand.getchannel("A")))
        anchor = meta.get("anchor") or [17, 20]
        self.hand = hand
        self.hand_w = hw
        self.hand_anchor = (float(anchor[0]) * k, float(anchor[1]) * k)
        if self.pen_follows_ink:
            pm_path = paths.asset("hand_pen_mask.png")
            if os.path.exists(pm_path):
                pm = Image.open(pm_path).convert("L").resize((hw, hh), Image.BILINEAR)
                self.pen_mask = pm

    def _hand_for(self, color):
        """pen_follows_ink 开启时，按当前线条颜色给笔杆着色（白笔杆 × 颜色，保留明暗）。"""
        if not (self.pen_follows_ink and self.pen_mask is not None and color is not None):
            return self.hand
        key = tuple(int(round(c)) for c in color)
        if key not in self._hand_variants:
            base = self.hand
            body = ImageChops.multiply(base.convert("RGB"),
                                       Image.new("RGB", base.size, tuple(min(255, int(c * 1.04)) for c in key)))
            rgb = Image.composite(body, base.convert("RGB"), self.pen_mask)
            self._hand_variants[key] = Image.merge("RGBA", (*rgb.split(), base.getchannel("A")))
        return self._hand_variants[key]

    # ---- 场景 ----
    def _build_scenes(self):
        W, H, ss = self.W, self.H, self.ss
        scenes = []
        for si, sc in enumerate(self.cfg["scenes"]):
            sc = dict(sc)
            els = []
            for e in sc.get("elements", []):
                if e.get("type") == "circle":
                    e = dict(e)
                    e["d"] = circle_d(e["cx"], e["cy"], e["r"], e.get("ry"))
                    e["type"] = "path"; e["smooth"] = True
                elif e.get("type") == "rect":
                    e = dict(e)
                    x, y, w, h = e["x"], e["y"], e["w"], e["h"]
                    e["d"] = f"M{x} {y} L{x+w} {y} L{x+w} {y+h} L{x} {y+h} Z"
                    e["type"] = "path"; e["smooth"] = True
                els.append(e)
            sc["elements"] = els
            apply_grid_layout(sc, W, H)
            strokes = [Stroke(e, ss, self.colors) for e in els if e.get("type") == "path"]
            static = [bool(e.get("static")) for e in els if e.get("type") == "path"]
            texts = [(TextEl(e, ss, self.colors), e.get("after", 0)) for e in els if e.get("type") == "text"]
            tags = [(Tag(e, self.reference_style, ss, self.colors), e.get("after", 0)) for e in els if e.get("type") == "tag"]
            if not self.reference_style:
                _vcenter(strokes, texts, tags, W, H, self.content_top, self.content_bottom)
            audio = sc.get("audio")
            dur = paths.probe_duration(audio) if audio else 0.0
            if dur <= 0:
                dur = max(2.5, len(sc.get("narration", "")) / 4.8 + 0.8)
            if self.timeline:
                tdur = self.timeline.scene_duration(si)
                if tdur and tdur > 0:
                    dur = tdur
            total_len = sum(s.total for s, fixed in zip(strokes, static) if not fixed) or 1.0
            t_title = 0.45
            draw_time = max(dur - t_title - 0.2, 0.8) * 0.92
            sds = [0.0 if fixed else max(0.15, draw_time * s.total / total_len)
                   for s, fixed in zip(strokes, static)]
            ssum = sum(sds)
            if ssum > draw_time:
                kk = draw_time / ssum
                sds = [x * kk for x in sds]
            timeline = []; t = t_title
            for sd in sds:
                timeline.append((t, t + sd)); t += sd
            draw_end = t

            def trig(after, timeline=timeline, t_title=t_title):
                if after <= 0 or not timeline:
                    return t_title
                idx = min(after - 1, len(timeline) - 1)
                return timeline[idx][1]

            scenes.append({
                "cfg": sc, "strokes": strokes, "static": static,
                "texts": texts, "tags": tags, "timeline": timeline,
                "dur": dur + sc.get("hold", 0.4), "audio_dur": dur,
                "trig": trig, "draw_end": draw_end, "index": si,
            })
        return scenes

    def locate(self, t):
        """返回 (idx, scene, lt)。"""
        idx = 0
        for k, st in enumerate(self.starts):
            if t >= st:
                idx = k
        return idx, self.scenes[idx], t - self.starts[idx]

    def frame_at(self, t, cache=None):
        """★ 唯一画面真源：给定全局时间 t，返回该帧的 PIL Image（RGB, W×H）。

        无 cache 时（seek）按整帧步长从幕首重放，与顺序渲染的 draw_delta 分段点一致。
        cache: {scene_index: (canvas, progress[], filled[])}，由 render() 顺序维护。
        """
        if cache is None:
            return self._frame_at_replay(t)
        return self._frame_at_cached(t, cache)

    def _new_canvas(self):
        return (self.bg.copy(), None, [])

    def _frame_at_replay(self, t):
        """seek 路径：找到当前幕，按整帧步长（k/fps）从幕首增量重放到 t。"""
        idx, sc, lt = self.locate(t)
        canvas, progress, filled = self._new_canvas()
        progress = [0.0] * len(sc["strokes"])
        local_cache = {idx: (canvas, progress, filled)}
        nsteps = int(math.floor(lt * self.fps))
        img = None
        for k in range(nsteps + 1):
            step_t = self.starts[idx] + k / self.fps
            img = self._frame_at_cached(step_t, local_cache)
        return img

    def _frame_at_cached(self, t, cache):
        """内部帧合成：从 cache 取画布增量绘制，再叠加标题/字幕/手等。"""
        idx, sc, lt = self.locate(t)
        ss, W, H = self.ss, self.W, self.H
        paper = self.colors["paper"]
        S = lambda v: int(round(v * ss))

        # --- 画布：顺序渲染走缓存增量，seek 走完整重放 ---
        if cache is not None and idx in cache:
            canvas, progress, filled = cache[idx]
        else:
            canvas, progress, filled = self._new_canvas()
            progress = [0.0] * len(sc["strokes"])
            if cache is not None:
                cache[idx] = (canvas, progress, filled)
        dr = ImageDraw.Draw(canvas, "RGBA")
        start = sc["timeline"][0][0] if sc["timeline"] else 0.45
        if lt >= start:
            for k, stroke in enumerate(sc["strokes"]):
                if sc["static"][k] and progress[k] < 1.0:
                    if stroke.fill:
                        stroke.draw_fill(dr, self.colors)
                    stroke.draw(dr, 1.0)
                    progress[k] = 1.0
                    if stroke.fill:
                        filled.append(k)
        pen = None
        pen_color = None
        for k, stroke in enumerate(sc["strokes"]):
            if sc["static"][k]:
                continue
            t0, t1 = sc["timeline"][k]
            frac = 0.0 if lt < t0 else (1.0 if lt >= t1 else (lt - t0) / (t1 - t0))
            if frac <= 0:
                continue
            desired = stroke.render_total * frac
            previous = progress[k]
            if desired > previous + 1e-6:
                pen = stroke.draw_delta(dr, previous, desired)
                progress[k] = desired
            else:
                pen = stroke.point_at(desired)
            pen_color = stroke.color
            # 轮廓闭合的瞬间铺淡色填充，并重描自己的轮廓保持清晰
            if stroke.fill and frac >= 1.0 and k not in filled:
                stroke.draw_fill(dr, self.colors)
                stroke.draw(dr, 1.0)
                filled.append(k)

        img = canvas.copy()
        dr = ImageDraw.Draw(img, "RGBA")
        c = sc["cfg"]
        ink = self.colors["ink"]
        accent = self.colors["accent"]

        # 标题
        tp = min(1.0, lt / 0.4)
        if c.get("title"):
            txt = c["title"]
            full_w = text_w(dr, txt, self.title_font)
            show = txt[: max(1, int(len(txt) * tp))]
            if self.reference_style:
                dr.text((S(50), S(28)), show, font=self.title_font, fill=ink)
                uw = (full_w + S(6)) * min(1.0, max(0.0, (lt - 0.28) / 0.2))
                if uw > 1:
                    dr.rectangle([S(50), S(70), S(50) + uw, S(74)], fill=accent)
                    dr.ellipse([S(39), S(69), S(43), S(73)], fill=accent)
            else:
                ty = S(self.title_y)
                dr.text((S(70), ty), show, font=self.title_font, fill=ink)
                uw = min(full_w, S(300)) * min(1.0, max(0.0, (lt - 0.28) / 0.2))
                if uw > 1:
                    dr.rounded_rectangle([S(70), ty + S(94), S(70) + uw, ty + S(102)],
                                         radius=S(4), fill=accent)

        # 文字元素
        for te, after in sc["texts"]:
            tt = sc["trig"](after)
            frac = 0.0 if lt < tt else min(1.0, (lt - tt) / 0.6)
            r = te.draw(dr, frac)
            if r:
                ov, at = r
                img.paste(ov, (int(at[0]), int(at[1])), ov)
        dr = ImageDraw.Draw(img, "RGBA")

        # 标签
        for tg, after in sc["tags"]:
            tt = sc["trig"](after)
            frac = 0.0 if lt < tt else min(1.0, (lt - tt) / 0.4)
            tg.draw(dr, frac)

        # 字幕（竖屏带半透明圆角底板，与画面内容分离）
        if c.get("narration"):
            lines = wrap(dr, c["narration"], self.sub_font, S(W - 160))
            if self.reference_style:
                yy = S(H - 74) - (len(lines) - 1) * S(36); step = S(36)
                for ln in lines:
                    w = text_w(dr, ln, self.sub_font)
                    dr.text(((W * ss - w) / 2, yy), ln, font=self.sub_font, fill=self.colors["sub"])
                    yy += step
            else:
                step = S(62)
                yy = S(self.sub_y) - (len(lines) - 1) * step
                boxes = [dr.textbbox((x, yy), ln, font=self.sub_font)
                         for ln in lines for x in [0.0]]
                tops = [b[1] for b in boxes]; bots = [b[3] for b in boxes]
                ws = [b[2] - b[0] for b in boxes]
                pad_x, pad_y = S(34), S(14)
                bw = max(ws) if ws else 0
                x0 = (W * ss - bw) / 2 - pad_x
                x1 = (W * ss + bw) / 2 + pad_x
                y0 = yy + min(tops) - pad_y
                y1 = yy + (len(lines) - 1) * step + max(bots) + pad_y
                panel = self.colors["panel"]
                dr.rounded_rectangle([x0, y0, x1, y1], radius=int((y1 - y0) / 2),
                                     fill=panel + (self.colors["panel_alpha"],))
                for ln in lines:
                    w = text_w(dr, ln, self.sub_font)
                    dr.text(((W * ss - w) / 2, yy), ln, font=self.sub_font, fill=self.colors["sub"])
                    yy += step

        # 水印
        if self.cfg.get("watermark"):
            w = text_w(dr, self.cfg["watermark"], self.wm_font)
            dr.text((W * ss - w - S(36), S(40)), self.cfg["watermark"],
                    font=self.wm_font, fill=self.colors["muted"] + (170,))

        # 手（描线期间出现）——素材只含手和笔，锚点即笔尖
        if self.hand and pen is not None and lt < sc["draw_end"] + 0.25:
            fade_in = min(1.0, max(0.0, (lt - sc["timeline"][0][0]) / 0.25)) if sc["timeline"] else 1.0
            fade_out = min(1.0, max(0.0, (sc["draw_end"] + 0.25 - lt) / 0.25))
            alpha = int(255 * min(fade_in, fade_out))
            hx = int(pen[0] - self.hand_anchor[0]); hy = int(pen[1] - self.hand_anchor[1])
            h2 = self._hand_for(pen_color).copy()
            if alpha < 255:
                a = h2.getchannel("A").point(lambda v: v * alpha // 255)
                h2.putalpha(a)
            img.paste(h2, (hx, hy), h2)

        # 场景间淡入
        if lt < self.trans and idx > 0:
            a = int(255 * (1 - lt / self.trans))
            dr.rectangle([0, 0, W * ss, H * ss], fill=paper + (a,))

        return img.resize((W, H), Image.LANCZOS)

    def iter_frames(self, fps):
        n_frames = int(self.total * fps) + 2
        cache = {}
        for fi in range(n_frames):
            yield fi, fi / fps, self.frame_at(fi / fps, cache=cache)

    # ---- 渲染到文件 ----
    def render(self, out, fps, incremental=True):
        ffmpeg = paths.find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("未找到带 libx264 的 ffmpeg")
        W, H = self.W, self.H
        cmd = [ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-crf", "20", "-movflags", "+faststart", out + ".silent.mp4"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        n_frames = int(self.total * fps) + 2
        try:
            for fi, t, img in self.iter_frames(fps):
                proc.stdin.write(img.tobytes())
                if fi % max(1, int(fps * 2)) == 0 or fi == n_frames - 1:
                    print(f"渲染进度 {fi+1}/{n_frames} 帧（{(fi+1)/n_frames:.0%}）", flush=True)
        finally:
            try:
                proc.stdin.close()
            except Exception:
                pass
        if proc.wait() != 0:
            raise RuntimeError("FFmpeg 视频编码失败")

        self._mux_audio(out, fps)
        print("OK", out, "时长 %.1fs" % self.total, "帧 %d" % n_frames)

    def _mux_audio(self, out, fps):
        ffmpeg = paths.find_ffmpeg()
        tmp = tempfile.mkdtemp(prefix="wb_audio_")
        parts = []
        try:
            for k, sc in enumerate(self.scenes):
                gap = os.path.join(tmp, "gap%d.wav" % k)
                audio_path = sc["cfg"].get("audio")
                dur_arg = str(sc["dur"] + self.trans if not audio_path else sc["audio_dur"])
                subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i",
                                "anullsrc=r=44100:cl=mono", "-t", dur_arg, gap], check=True)
                if audio_path:
                    wav = os.path.join(tmp, "seg%d.wav" % k)
                    subprocess.run([ffmpeg, "-y", "-v", "error", "-i", audio_path,
                                    "-ar", "44100", "-ac", "1", wav], check=True)
                    parts.append(wav)
                    silence = os.path.join(tmp, "sil%d.wav" % k)
                    pad = sc["dur"] - sc["audio_dur"] + self.trans
                    subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i",
                                    "anullsrc=r=44100:cl=mono", "-t", str(max(0.1, pad)), silence],
                                   check=True)
                    parts.append(silence)
                else:
                    parts.append(gap)
            lst = os.path.join(tmp, "list.txt")
            with open(lst, "w", encoding="utf-8") as f:
                for p in parts:
                    f.write("file '%s'\n" % p.replace("\\", "/"))
            audio_out = os.path.join(tmp, "audio.wav")
            subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0",
                            "-i", lst, "-c", "copy", audio_out], check=True)
            subprocess.run([ffmpeg, "-y", "-v", "error", "-i", out + ".silent.mp4", "-i", audio_out,
                            "-c:v", "copy", "-c:a", "aac", "-shortest", out], check=True)
        finally:
            if os.path.exists(out + ".silent.mp4"):
                os.remove(out + ".silent.mp4")
            shutil.rmtree(tmp, ignore_errors=True)
