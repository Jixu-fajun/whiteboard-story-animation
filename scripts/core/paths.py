#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""paths.py — 跨平台资源探测：字体 / ffmpeg / ffprobe / SKILL 根目录。

设计目标（Phase 0.1 / 0.2 / 0.3）：
- 消除 A 里写死的 macOS 字体路径；Windows / macOS / Linux 自动探测
- 支持环境变量 WHITEBOARD_FONT / WHITEBOARD_FONT_BOLD 覆盖
- ffmpeg 多候选路径 + libx264 校验；ffprobe 缺失时返回 None，由调用方降级
- 所有资源按 SKILL 根目录解析，允许整包复制到含中文的路径
"""
import os
import shutil
import subprocess
import sys

SKILL_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# ---------------- 字体 ----------------
# 默认字体统一为小米字体 MiSans。查找顺序：
#   1) 环境变量 WHITEBOARD_FONT_* 覆盖
#   2) SKILL 内置 assets/fonts/MiSans-*.otf（换机零依赖）
#   3) 系统已安装的 MiSans（Windows 用户字体目录 / macOS / Linux）
#   4) 回退：微软雅黑 / PingFang / Noto CJK / 文泉驿
FONT_DIR = os.path.join(SKILL_ROOT, "assets", "fonts")
_USER_FONTS = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                           "Microsoft", "Windows", "Fonts")
FONT_FAMILY = "MiSans"
_MISANS_FILES = {
    "regular": ["MiSans-Regular.otf", "MiSans-Normal.otf", "MiSans-Light.otf", "MiSans VF.ttf"],
    "medium": ["MiSans-Medium.otf", "MiSans-Demibold.otf", "MiSans VF.ttf"],
    "bold": ["MiSans-Bold.otf", "MiSans-Demibold.otf", "MiSans-Heavy.otf", "MiSans-Semibold.otf",
             "MiSans VF.ttf"],
}
_FALLBACKS = {
    "regular": ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc",
                "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
                "/System/Library/Fonts/Hiragino Sans GB.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"],
    "medium": ["C:/Windows/Fonts/msyh.ttc", "/System/Library/Fonts/PingFang.ttc",
               "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
               "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"],
    "bold": ["C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simsunb.ttf",
             "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
             "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"],
}
_FONT_DIRS = [FONT_DIR, _USER_FONTS,
              "/Library/Fonts", os.path.expanduser("~/Library/Fonts"),
              "/usr/share/fonts/truetype/misans", "/usr/share/fonts/misans",
              "C:/Windows/Fonts"]


def _font_candidates(style):
    style = style if style in _MISANS_FILES else "regular"
    out = [os.environ.get("WHITEBOARD_FONT_" + style.upper(), "")]
    out.append(os.environ.get("WHITEBOARD_FONT", "") if style == "regular" else "")
    out.append(os.environ.get("WHITEBOARD_FONT_BOLD", "") if style == "bold" else "")
    for d in _FONT_DIRS:
        for name in _MISANS_FILES[style]:
            out.append(os.path.join(d, name))
    out.extend(_FALLBACKS.get(style, _FALLBACKS["regular"]))
    return out


def find_font(style="regular"):
    """返回第一个存在的字体路径，找不到返回 None。"""
    for p in _font_candidates(style):
        if p and os.path.isfile(p):
            return p
    return None


def font_family():
    """当前默认字体家族名（用于 doctor 展示与自检）。"""
    p = find_font("regular")
    if not p:
        return None
    name = os.path.basename(p)
    return FONT_FAMILY if name.lower().startswith("misans") else os.path.splitext(name)[0]


def find_ffmpeg():
    """返回 ffmpeg 可执行路径（含 libx264 校验），找不到返回 None。"""
    candidates = [os.environ.get("WHITEBOARD_FFMPEG", ""), "ffmpeg"]
    for p in candidates:
        if not p:
            continue
        found = shutil.which(p) if os.path.basename(p) == p else (p if os.path.isfile(p) else None)
        if not found:
            continue
        try:
            r = subprocess.run([found, "-hide_banner", "-encoders"],
                               capture_output=True, text=True, timeout=15)
            if "libx264" in r.stdout:
                return found
        except Exception:
            continue
    return None


def find_ffprobe():
    """返回 ffprobe 路径，找不到返回 None（调用方需降级到 ffmpeg 解析时长）。"""
    return shutil.which("ffprobe")


def asset(name):
    """SKILL 根目录下的资源绝对路径。"""
    return os.path.join(SKILL_ROOT, "assets", name)


def probe_duration(path, ffprobe=None, ffmpeg=None):
    """探测媒体时长：优先 ffprobe，缺失时用 ffmpeg -i 输出解析。失败返回 0.0。"""
    ffprobe = ffprobe or find_ffprobe()
    if ffprobe:
        r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", path], capture_output=True, text=True)
        try:
            return float(r.stdout.strip())
        except ValueError:
            pass
    # 降级：ffmpeg -i 输出里找 Duration: HH:MM:SS.xx
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return 0.0
    try:
        r = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True, timeout=30)
        import re
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
        if m:
            h, mi, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return h * 3600 + mi * 60 + s
    except Exception:
        pass
    return 0.0


def diagnose():
    """返回环境诊断字典，供 doctor.py 与 selftest 使用。"""
    return {
        "python": sys.version.split()[0],
        "skill_root": SKILL_ROOT,
        "font_regular": find_font("regular"),
        "font_medium": find_font("medium"),
        "font_bold": find_font("bold"),
        "font_family": font_family(),
        "font_is_default": font_family() == FONT_FAMILY,
        "ffmpeg": find_ffmpeg(),
        "ffprobe": find_ffprobe(),
        "assets": {
            "drawing-hand.png": os.path.isfile(asset("drawing-hand.png")),
            "hand_drawing.json": os.path.isfile(asset("hand_drawing.json")),
            "hand.png": os.path.isfile(asset("hand.png")),
            "hand.json": os.path.isfile(asset("hand.json")),
            "hand_pen_mask.png": os.path.isfile(asset("hand_pen_mask.png")),
            "maps.json": os.path.isfile(asset("maps.json")),
            "图库.md": os.path.isfile(asset("图库.md")),
            "themes.json": os.path.isfile(asset("themes.json")),
        },
    }
