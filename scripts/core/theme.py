#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""theme.py — 主题与配色体系。

一个主题 = 纸面 5 个角色色 + 9 色协调调色板 + 背景样式：

  paper   纸面底色
  ink     主线条 / 标题
  accent  强调色（下划线、默认强调元素、标签）
  sub     字幕
  muted   次要文字（水印）
  palette 协调调色板：blue teal green amber red purple pink brown slate
          九色统一明度与饱和度，任意两色同屏不打架

派生色（运行时按比例与纸面混合，自动适配深浅主题）：
  填充 fill       = mix(色, paper, fill_mix)
  荧光笔 highlight= mix(色, paper, highlight_mix)
  标签底 tag      = mix(色, paper, tag_mix)
  字幕底板 panel  = mix(paper, 白)

背景样式 background_style：
  soft   纸面色 + 极轻暗角（默认，有层次不刺眼）
  plain  纯平铺
  dots   点阵（白板 / 笔记本）
  grid   方格

A 原引擎把颜色写死成模块常量；v2 全部由这里解析后注入引擎。
classic 主题保留 A 的原始配色，供旧片回退。
"""
import json
import os

from .paths import SKILL_ROOT

THEMES_FILE = os.path.join(SKILL_ROOT, "assets", "themes.json")
DEFAULT_THEME = "marker"
PALETTE_NAMES = ["blue", "teal", "green", "amber", "red", "purple", "pink", "brown", "slate"]

_PALETTE_LIGHT = {
    "blue": "#2F6DB5", "teal": "#1F9E8A", "green": "#4E9F3D", "amber": "#D99A00",
    "red": "#D64550", "purple": "#7B5EA7", "pink": "#D9679A", "brown": "#8C6239",
    "slate": "#64748B",
}
_PALETTE_DARK = {
    "blue": "#6FA8E6", "teal": "#4FC2AE", "green": "#86C96F", "amber": "#F2C14E",
    "red": "#F07178", "purple": "#B79CE8", "pink": "#F08CB5", "brown": "#C99A6B",
    "slate": "#A3B1C2",
}

BUILTIN = {
    # 新默认：橙色马克笔手绘（用户 2026-11-30 锁定）
    # 低眩光纸白底 + 橙色主强调 + 深灰墨线，配 drawing-hand.png 棕色马克笔
    "marker": {
        "paper": "#EEF1EE", "ink": "#2B2B2B", "accent": "#E8722A", "sub": "#3B4756",
        "muted": "#7B8794", "background_style": "soft",
    },
    # 冷调纸白，低眩光，有层次（原默认，保留兼容）
    "paper": {
        "paper": "#EEF1EE", "ink": "#1F2A37", "accent": "#E8622C", "sub": "#3B4756",
        "muted": "#7B8794", "background_style": "soft",
    },
    # A 的原始配色，零改动保留
    "classic": {
        "paper": "#F4F0E4", "ink": "#2B2B2B", "accent": "#E8722A", "sub": "#333333",
        "muted": "#7A7468", "background_style": "plain",
    },
    "warm": {
        "paper": "#FBEDE3", "ink": "#33261F", "accent": "#D9572B", "sub": "#4A3A32",
        "muted": "#8C776B", "background_style": "soft",
    },
    "cool": {
        "paper": "#E9F0F8", "ink": "#16202B", "accent": "#1F6FB2", "sub": "#2B3745",
        "muted": "#6B7A8C", "background_style": "soft",
    },
    "mint": {
        "paper": "#E6F3F0", "ink": "#17302C", "accent": "#0E8C74", "sub": "#27423D",
        "muted": "#6E8C86", "background_style": "soft",
    },
    "sakura": {
        "paper": "#FBEBEE", "ink": "#3A2430", "accent": "#C94F7C", "sub": "#4C3540",
        "muted": "#94757F", "background_style": "soft",
    },
    # 深色：夜间观看不刺眼
    "midnight": {
        "paper": "#1B2430", "ink": "#F1F4F8", "accent": "#FF8A4C", "sub": "#C9D2DE",
        "muted": "#8795A6", "background_style": "soft", "dark": True,
    },
}

BACKGROUND_STYLES = ("soft", "plain", "dots", "grid")


def hex2rgb(value):
    v = (value or "").lstrip("#")
    if len(v) != 6:
        raise ValueError("颜色必须是 #RRGGBB：" + str(value))
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c)


def mix(a, b, k):
    """a 向 b 混合，k=0 得 a，k=1 得 b。返回整数 RGB（Pillow 填充色要求整数）。"""
    return tuple(int(round(a[i] * (1 - k) + b[i] * k)) for i in range(3))


def luminance(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def load_themes():
    themes = {k: dict(v) for k, v in BUILTIN.items()}
    if os.path.isfile(THEMES_FILE):
        try:
            with open(THEMES_FILE, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if isinstance(v, dict):
                        themes[k] = {**themes.get(k, {}), **v}
        except Exception:
            pass
    return themes


def list_themes():
    return ["marker", "paper", "classic"] + sorted(t for t in load_themes() if t not in ("marker", "paper", "classic"))


def resolve(theme=None, background=None, background_style=None):
    """解析主题。theme 可为主题名或 {paper/ink/accent/...} 自定义对象。"""
    themes = load_themes()
    if isinstance(theme, dict):
        name = "custom"
        base = themes.get(theme.get("name") or DEFAULT_THEME, themes[DEFAULT_THEME])
        t = {**base, **theme}
    else:
        name = theme or DEFAULT_THEME
        t = dict(themes.get(name, themes[DEFAULT_THEME]))
    if background:
        t["paper"] = background
    if background_style:
        t["background_style"] = background_style
    style = t.get("background_style", "soft")
    if style not in BACKGROUND_STYLES:
        style = "soft"
    dark = bool(t.get("dark")) or luminance(hex2rgb(t["paper"])) < 90
    paper = hex2rgb(t["paper"])
    white = (255, 255, 255)
    res = {
        "name": name,
        "paper": paper,
        "ink": hex2rgb(t["ink"]),
        "accent": hex2rgb(t["accent"]),
        "sub": hex2rgb(t.get("sub") or t["ink"]),
        "muted": hex2rgb(t.get("muted") or mix(hex2rgb(t["ink"]), paper, 0.5)),
        "background_style": style,
        "dark": dark,
        "palette": {k: hex2rgb(v) for k, v in (_PALETTE_DARK if dark else _PALETTE_LIGHT).items()},
    }
    for k in PALETTE_NAMES:
        if k in t:
            res["palette"][k] = hex2rgb(t[k])
    # 派生比例：深色主题混合后仍需可见
    res["fill_mix"] = float(t.get("fill_mix", 0.62 if dark else 0.80))
    res["highlight_mix"] = float(t.get("highlight_mix", 0.52 if dark else 0.62))
    res["tag_mix"] = float(t.get("tag_mix", 0.70 if dark else 0.84))
    res["panel"] = mix(paper, white, 0.10 if dark else 0.55)
    res["panel_alpha"] = int(t.get("panel_alpha", 225))
    return res


def color_of(resolved, spec, default=None):
    """把元素上的颜色 spec 解析成 RGB。

    spec 可以是：None（用 default）/ "ink" / "accent" / 调色板色名 / "#RRGGBB" / (r,g,b)。
    """
    if spec is None:
        return default if default is not None else resolved["ink"]
    if isinstance(spec, (list, tuple)) and len(spec) == 3:
        return tuple(spec)
    if isinstance(spec, str):
        s = spec.strip()
        if s.startswith("#"):
            return hex2rgb(s)
        for role in ("ink", "accent", "sub", "muted", "paper"):
            if s == role:
                return resolved[role]
        if s in resolved["palette"]:
            return resolved["palette"][s]
        raise ValueError("未知颜色 %r，可用：%s 或 #RRGGBB" % (s, ", ".join(["ink", "accent"] + PALETTE_NAMES)))
    raise ValueError("颜色格式无效：%r" % (spec,))


def tint(resolved, rgb, k):
    return mix(rgb, resolved["paper"], k)
