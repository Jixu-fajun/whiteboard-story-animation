#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""schema.py — 分镜 JSON v2 校验（A 的 story_schema.py 扩展，向后兼容）。

新增校验：theme / timeline / 字级 cue / 布局审计钩子。
所有新字段可选，旧分镜不改一字仍通过。
"""
import copy
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from .engine import apply_grid_layout, element_bbox, parse_path, SAFE_AREAS  # noqa: E402
from .theme import load_themes, list_themes, resolve, color_of, BACKGROUND_STYLES  # noqa: E402

ELEMENT_TYPES = {"path", "circle", "rect", "text", "tag"}


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _at(v):
    return isinstance(v, list) and len(v) == 2 and all(_number(x) for x in v)


def _overlap(a, b, pad=3):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0]
                or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def validate_config(cfg, base_dir=".", strict_overlap=False):
    errors, warnings = [], []
    if not isinstance(cfg, dict):
        return ["分镜顶层必须是 JSON 对象"], warnings
    size = cfg.get("size", [1080, 1920])
    if not _at(size) or any(v <= 0 for v in size):
        errors.append('顶层 "size" 必须是两个正数，例如 [1280,720]')
        size = [1080, 1920]
    fps = cfg.get("fps", 24)
    if not _number(fps) or fps <= 0:
        errors.append('顶层 "fps" 必须是正数')
    scenes = cfg.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return errors + ['"scenes" 必须是非空数组'], warnings

    # theme / 背景样式 / 安全校验
    theme = cfg.get("theme")
    if theme is not None and not isinstance(theme, (str, dict)):
        errors.append('顶层 "theme" 必须是主题名或颜色对象')
    elif isinstance(theme, str) and theme not in load_themes():
        warnings.append(f'未知主题 "{theme}"，可用：{list_themes()}')
    try:
        resolved = resolve(theme, cfg.get("background"), cfg.get("background_style"))
    except (ValueError, TypeError, KeyError) as exc:
        errors.append(f"主题解析失败：{exc}")
        resolved = resolve()
    if cfg.get("background_style") is not None and cfg["background_style"] not in BACKGROUND_STYLES:
        errors.append(f'顶层 "background_style" 必须是 {list(BACKGROUND_STYLES)}')
    if cfg.get("safe_area") is not None:
        sa = cfg["safe_area"]
        if not (isinstance(sa, str) and sa in SAFE_AREAS) and not (
                isinstance(sa, dict) and all(_number(sa[k]) for k in ("title_y", "top", "bottom", "sub_y") if k in sa)):
            errors.append(f'顶层 "safe_area" 必须是 {sorted(SAFE_AREAS)} 之一，或 {{title_y,top,bottom,sub_y}} 比例对象')

    def _check_color(spec, where, default=None):
        if spec is None:
            return
        try:
            color_of(resolved, spec, default)
        except (ValueError, TypeError) as exc:
            errors.append(f"{where}的颜色无效：{exc}")

    for si, sc in enumerate(scenes, 1):
        prefix = f"第{si}幕"
        if not isinstance(sc, dict):
            errors.append(f"{prefix}必须是对象"); continue
        elements = sc.get("elements")
        if not isinstance(elements, list):
            errors.append(f'{prefix}的 "elements" 必须是数组'); continue
        for ei, e in enumerate(elements, 1):
            ep = f"{prefix}第{ei}个元素"
            if not isinstance(e, dict):
                errors.append(f"{ep}必须是对象"); continue
            kind = e.get("type")
            if kind not in ELEMENT_TYPES:
                errors.append(f'{ep}类型 "{kind}" 不支持，可用 {sorted(ELEMENT_TYPES)}'); continue
            _check_color(e.get("color"), ep)
            if kind in ("path", "circle", "rect"):
                _check_color(e.get("fill"), ep, default=resolved["ink"])
                if "fill_alpha" in e and not (0 <= (e["fill_alpha"] if _number(e["fill_alpha"]) else -1) <= 1):
                    errors.append(f'{ep}的 "fill_alpha" 必须在 0~1 之间')
            if kind == "tag":
                _check_color(e.get("tone"), ep)
            if kind == "text" and e.get("highlight") is not None and not isinstance(e["highlight"], bool):
                _check_color(e["highlight"], ep)
            if "at" in e and not _at(e["at"]):
                errors.append(f'{ep}的 "at" 必须是 [x,y]')
            if "scale" in e and (not _number(e["scale"]) or e["scale"] <= 0):
                errors.append(f'{ep}的 "scale" 必须大于 0')
            if "after" in e and (not isinstance(e["after"], int) or e["after"] < 0):
                errors.append(f'{ep}的 "after" 必须是非负整数')
            # v2 字级 cue（可选）
            if "cue" in e:
                cue = e["cue"]
                if not isinstance(cue, dict) or not cue.get("word"):
                    errors.append(f'{ep}的 "cue" 必须含 "word" 字段')
            try:
                if kind == "path":
                    if not isinstance(e.get("d"), str) or not e["d"].strip():
                        errors.append(f'{ep}缺少非空 "d"')
                    else:
                        parse_path(e["d"])
                    if not _number(e.get("width", 6)) or e.get("width", 6) <= 0:
                        errors.append(f'{ep}线宽 "width" 必须大于 0')
                elif kind == "circle":
                    for key in ("cx", "cy", "r"):
                        if not _number(e.get(key)):
                            errors.append(f'{ep}圆形缺少有效 "{key}"')
                elif kind == "rect":
                    for key in ("x", "y", "w", "h"):
                        if not _number(e.get(key)):
                            errors.append(f'{ep}矩形缺少有效 "{key}"')
                else:
                    if not isinstance(e.get("text"), str) or not e["text"]:
                        errors.append(f'{ep}缺少非空 "text"')
                    if not _number(e.get("size", 54)) or e.get("size", 54) <= 0:
                        errors.append(f'{ep}字号 "size" 必须大于 0')
            except (ValueError, IndexError, TypeError) as exc:
                errors.append(f"{ep}路径解析失败：{exc}")

        audio = sc.get("audio")
        if audio:
            path = audio if os.path.isabs(audio) else os.path.join(base_dir, audio)
            if not os.path.isfile(path):
                errors.append(f'{prefix}配音文件不存在：{audio}')

        try:
            laid = copy.deepcopy(sc)
            laid["elements"] = []
            for e in elements:
                ec = copy.deepcopy(e)
                if ec.get("type") == "circle":
                    from .engine import circle_d
                    ec.update({"d": circle_d(ec["cx"], ec["cy"], ec["r"], ec.get("ry")), "type": "path"})
                elif ec.get("type") == "rect":
                    ec.update({"d": f'M{ec["x"]} {ec["y"]} L{ec["x"]+ec["w"]} {ec["y"]} L{ec["x"]+ec["w"]} {ec["y"]+ec["h"]} L{ec["x"]} {ec["y"]+ec["h"]} Z', "type": "path"})
                laid["elements"].append(ec)
            apply_grid_layout(laid, size[0], size[1])
            boxes = []
            for ei, e in enumerate(laid["elements"], 1):
                box = element_bbox(e)
                if not all(math.isfinite(v) for v in box):
                    errors.append(f"{prefix}第{ei}个元素坐标无效"); continue
                if not e.get("allow_overflow") and (box[0] < -2 or box[1] < -2 or box[2] > size[0]+2 or box[3] > size[1]+2):
                    warnings.append(f"{prefix}第{ei}个元素超出画布：{tuple(round(v,1) for v in box)}")
                if e.get("type") in ("text", "tag") and not e.get("allow_overlap"):
                    boxes.append((ei, e["type"], e.get("text", ""), box))
            for i, a in enumerate(boxes):
                for b in boxes[i+1:]:
                    if _overlap(a[3], b[3]):
                        msg = f'{prefix}文字可能重叠：第{a[0]}个“{a[2]}” × 第{b[0]}个“{b[2]}”'
                        (errors if strict_overlap else warnings).append(msg)
        except (ValueError, IndexError, TypeError, KeyError) as exc:
            errors.append(f"{prefix}布局检查失败：{exc}")
    return errors, warnings
