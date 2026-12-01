#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""srt_to_story.py — 字幕驱动入口（主 SKILL 工作流 + handdrawn 引擎的桥）。

把 SRT 字幕转成：
  1) story.json 骨架：每幕一条 scene，narration=该幕字幕文本，带语义排序提示
     （narrativeRole/sequence 供上层填 elements 时参考），轨 A/B 通用。
  2) timeline.json：字级时间线（按字幕起止 + 字数均分估算），让元素 cue 卡点可用。
     有配音时会被 tts.py/align.py 的精确时间线覆盖。

用法：
  python srt_to_story.py 字幕.srt 输出目录 [--size 1080x1920] [--target-sec 30]
  python srt_to_story.py 字幕.srt 输出目录 --text 讲稿.md   # 讲稿优先作 narration
"""
from __future__ import annotations

import argparse
import json
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_SCRIPT_DIR, "reveal"))
import parse_srt as ps  # noqa: E402


def build_timeline(scenes, theme_fps=24):
    """按每幕字幕文本与时长，均分估算字级时间线（无配音时的兜底卡点）。"""
    tl_scenes = []
    for i, sc in enumerate(scenes):
        text = sc.get("text", "")
        dur = sc.get("sceneDurationMs", 0) / 1000.0
        # 中文按字切，英文按词切；标点不单独占时间
        if not text or dur <= 0:
            tl_scenes.append({"id": "s%02d" % (i + 1), "duration": round(dur, 3), "words": []})
            continue
        import re
        units = [c for c in re.findall(r"[\u4e00-\u9fff]|[A-Za-z]+|\d+", text)]
        n = max(1, len(units))
        step = dur / n
        words = [{"w": u, "start": round(k * step, 4), "end": round((k + 1) * step, 4)}
                 for k, u in enumerate(units)]
        tl_scenes.append({"id": "s%02d" % (i + 1), "duration": round(dur, 3), "words": words})
    return {"source": "estimate", "fps": theme_fps, "scenes": tl_scenes}


def build_story(scenes, size, theme, track, text_override=None):
    story_scenes = []
    for i, sc in enumerate(scenes):
        narration = sc.get("text", "")
        if text_override:
            narration = text_override[i] if i < len(text_override) else narration
        story_scenes.append({
            "title": "第%d幕" % (i + 1),
            "narration": narration,
            "subtitleRange": sc.get("cueRange"),
            "startMs": sc.get("startMs"),
            "endMs": sc.get("endMs"),
            "sceneDurationMs": sc.get("sceneDurationMs"),
            # 语义排序提示：上层据此安排 elements 的 sequence / narrativeRole
            "storyBasis": narration,
            "narrativeGuide": "场景铺垫 → 关键人物/物体 → 动作冲突或变化 → 反应/结果",
            "elements": [],
        })
    return {
        "size": list(size), "fps": 24, "theme": theme,
        "background_style": "soft",
        "track": track,
        "watermark": "姜哥爱胡说",
        "source": "srt",
        "scenes": story_scenes,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="SRT → story.json + timeline.json（字幕驱动桥）")
    ap.add_argument("srt", help="输入 SRT 字幕")
    ap.add_argument("outdir", help="输出目录")
    ap.add_argument("--size", default="1080x1920", help="画幅，如 1080x1920 或 1920x1080")
    ap.add_argument("--theme", default="marker", help="默认主题（marker/midnight/...）")
    ap.add_argument("--track", default="vector", choices=["vector", "reveal", "both"],
                    help="轨道：vector 矢量描线 / reveal 位图揭墨 / both")
    ap.add_argument("--target-sec", type=float, default=30.0)
    ap.add_argument("--min-sec", type=float, default=25.0)
    ap.add_argument("--max-sec", type=float, default=35.0)
    ap.add_argument("--text", help="讲稿 md/txt（可选，逐幕覆盖 narration）")
    args = ap.parse_args(argv)

    raw = open(args.srt, encoding="utf-8-sig").read()
    cues = ps.parse_srt(raw)
    scenes = ps.group_scenes(cues, args.target_sec, args.min_sec, args.max_sec)
    if not scenes:
        print("[err] SRT 未解析出幕", file=sys.stderr)
        return 1

    overrides = None
    if args.text and os.path.isfile(args.text):
        t = open(args.text, encoding="utf-8-sig").read()
        overrides = [b.strip() for b in t.split("\n\n") if b.strip()]

    w, h = (int(x) for x in args.size.lower().split("x"))
    story = build_story(scenes, (w, h), args.theme, args.track, overrides)
    tl = build_timeline(scenes)

    os.makedirs(args.outdir, exist_ok=True)
    sp = os.path.join(args.outdir, "story.json")
    tp = os.path.join(args.outdir, "timeline.json")
    with open(sp, "w", encoding="utf-8") as f:
        json.dump(story, f, ensure_ascii=False, indent=2)
    with open(tp, "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)

    print(f"OK 字幕 {len(cues)} 条 → {len(scenes)} 幕")
    print(f"  story.json    {sp}")
    print(f"  timeline.json {tp}")
    print(f"  主题={args.theme}  轨道={args.track}  画幅={w}x{h}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
