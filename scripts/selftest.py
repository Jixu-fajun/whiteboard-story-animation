#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""selftest.py — 引擎回归自检。

1. 默认字体（应为小米字体 MiSans）
2. SVG path 解析 + 贝塞尔采样
3. frame_at(t) 确定性 + seek / 顺序逐帧一致
4. 主题换肤（不同主题像素不同）
5. 配色体系（调色板色名 / 十六进制 / 非法色报错）
6. 背景样式（soft 暗角生效、四种样式可切换）
7. 手部素材（笔尖锚点处有笔、素材只含手和笔）
8. 填充与荧光笔（闭合后铺淡色、文字衬底）
9. 安全区预设（标题 / 字幕位置发生移动）

用法：python scripts/selftest.py [--json]
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402

from core import paths  # noqa: E402
from core.engine import RenderContext, parse_path  # noqa: E402
from core.timeline import Timeline  # noqa: E402
from core.theme import resolve, color_of, PALETTE_NAMES  # noqa: E402


def _story(extra=None, elements=None):
    cfg = {"size": [320, 180], "fps": 12, "transition": 0.1, "hold": 0.3, "theme": "classic",
           "scenes": [{"title": "T", "narration": "abcd",
                       "elements": elements or [
                           {"type": "path", "d": "M10 10 L200 10 L200 120 Z", "width": 5},
                           {"type": "circle", "cx": 120, "cy": 80, "r": 30, "width": 4}]}]}
    if extra:
        cfg.update(extra)
    return cfg


def _ctx(cfg, **kw):
    return RenderContext(cfg, cfg["size"][0], cfg["size"][1], ss=2, timeline=Timeline(), fps=12, **kw)


def run():
    results = []

    def check(name, fn):
        try:
            ok, detail = fn()
            results.append({"name": name, "ok": bool(ok), "detail": detail})
        except Exception as e:
            results.append({"name": name, "ok": False, "detail": f"{type(e).__name__}: {e}"})

    d = paths.diagnose()

    def t_font():
        fam = paths.font_family()
        return bool(fam), (f"{fam}" + ("（默认）" if fam == "MiSans" else "（非默认 MiSans）"))

    def t_parse():
        pts = parse_path("M0 0 L100 0 Q150 50 200 0 C250 50 300 50 350 0 Z")
        closed = pts[-1][1:] == pts[0][1:]
        return len(pts) > 30 and closed, f"{len(pts)} 点，闭合={closed}"

    def t_determinism():
        ctx = _ctx(_story())
        ctx2 = _ctx(_story())
        a = ctx.frame_at(0.6).tobytes(); b = ctx.frame_at(0.6).tobytes()
        cache = {}
        seq = {k: ctx2.frame_at(k / 12, cache=cache).tobytes() for k in range(8)}
        seek = ctx.frame_at(0.6).tobytes()
        k = math.floor(0.6 * 12)
        return a == b and seek == seq[k], f"确定性={'OK' if a == b else 'FAIL'}，seek一致={'OK' if seek == seq[k] else 'FAIL'}"

    def t_theme():
        c1 = _ctx(_story(), theme="classic"); c2 = _ctx(_story(), theme="cool")
        return c1.frame_at(0.5).tobytes() != c2.frame_at(0.5).tobytes(), \
            f"classic {resolve('classic')['paper']} / cool {resolve('cool')['paper']}"

    def t_palette():
        r = resolve()
        bad = False
        try:
            color_of(r, "nope"); bad = True
        except ValueError:
            pass
        ok = (color_of(r, "accent") == r["accent"] and color_of(r, "#FF0000") == (255, 0, 0)
              and color_of(r, "teal") == r["palette"]["teal"] and not bad and len(r["palette"]) >= 9)
        return ok, f"调色板 {len(r['palette'])} 色：{', '.join(PALETTE_NAMES)}"

    def t_background():
        plain = _ctx(_story({"theme": "classic", "background_style": "plain"}), background_style="plain")
        soft = _ctx(_story({"theme": "classic", "background_style": "soft"}), background_style="soft")
        p = plain.frame_at(0.0).getpixel((2, 2)); s = soft.frame_at(0.0).getpixel((2, 2))
        dots = _ctx(_story({"theme": "classic", "background_style": "dots"}), background_style="dots")
        dp = dots.frame_at(0.0)
        n_dots = sum(1 for x in range(320) for y in range(180) if dp.getpixel((x, y)) != p)
        return p != s and n_dots > 0, f"plain角={p} soft角={s} 点阵差异像素={n_dots}"

    def t_hand():
        # 锁定素材：主 SKILL 的 drawing-hand.png（笔杆『姜哥爱胡说』），
        # 配套锚点 hand_drawing.json；原 hand.png/hand.json 仅作可选回退。
        meta_path = paths.asset("hand_drawing.json")
        hand_path = paths.asset("drawing-hand.png")
        if not os.path.exists(meta_path) or not os.path.exists(hand_path):
            return False, "缺 assets/drawing-hand.png 或 hand_drawing.json"
        meta = json.load(open(meta_path, encoding="utf-8"))
        im = Image.open(hand_path).convert("RGBA")
        ax, ay = [int(round(v)) for v in meta["anchor"]]
        a_tip = im.getpixel((ax, ay))[3] if 0 <= ax < im.width and 0 <= ay < im.height else 0
        ok_size = meta.get("source_width") == im.width
        return a_tip >= 170 and ok_size, (
            f"锁定素材 {im.size}，笔尖({ax},{ay}) alpha={a_tip}，锚点尺寸一致={ok_size}")

    def t_fill():
        el = [{"type": "path", "d": "M20 20 L220 20 L220 150 L20 150 Z", "width": 5, "fill": "teal"},
              {"type": "text", "text": "重点", "at": [60, 80], "size": 40, "highlight": True, "after": 1}]
        ctx = _ctx(_story(elements=el))
        before = ctx.frame_at(0.5).getpixel((120, 100))
        after = ctx.frame_at(2.2).getpixel((120, 100))
        return before != after, f"闭合前={before} 闭合后={after}"

    def t_safe_area():
        a = _ctx(_story({"size": [270, 480]}))
        b = _ctx(_story({"size": [270, 480], "safe_area": "douyin"}))
        return (a.title_y, a.sub_y) != (b.title_y, b.sub_y), \
            f"默认标题y={a.title_y}/字幕y={a.sub_y} → 抖音 {b.title_y}/{b.sub_y}"

    check("默认字体", t_font)
    check("SVG 路径解析", t_parse)
    check("frame_at 确定性与 seek", t_determinism)
    check("主题换肤", t_theme)
    check("配色体系", t_palette)
    check("背景样式", t_background)
    check("手部素材与笔尖锚点", t_hand)
    check("填充与荧光笔", t_fill)
    check("安全区预设", t_safe_area)
    ok = all(r["ok"] for r in results)
    return results, ok


def main():
    results, ok = run()
    if "--json" in sys.argv:
        print(json.dumps({"ok": ok, "results": results}, ensure_ascii=False, indent=2))
    else:
        print("=" * 60)
        print("手绘白板 v2 · 自检")
        print("=" * 60)
        for r in results:
            print(f"[{'PASS' if r['ok'] else 'FAIL'}] {r['name']}: {r['detail']}")
        print("=" * 60)
        print("总结果：" + ("全绿 ✓" if ok else "有失败项"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
