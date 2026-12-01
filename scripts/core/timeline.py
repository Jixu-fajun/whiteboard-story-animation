#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""timeline.py — 字级卡点时间模型（Phase 1.2，来自 B 的 at(n,'词') + C 的子句 cue）。

三级优先级（高 → 低）：
1. cue  : 元素带 {"cue":{"word":"...","occ":1,"lead":0.0}}，按词出现时刻触发
2. at   : 元素带 {"at_sec":12.3}，场景内绝对秒（注意与坐标字段 "at" 区分，用 at_sec）
3. after: 元素带 {"after":N}，第 N 笔画完出现（A 原有行为，兼容兜底）

时间线 JSON 格式（scripts/tts.py 或手工生成）：
{
  "source": "tts" | "fish" | "manual" | "estimate",
  "fps": 24,
  "scenes": [
    {"id":"s01", "duration":6.2, "audio":"audio/s01.wav",
     "words":[{"w":"碳","start":0.32,"end":0.51}, ...]}
  ]
}
无时间线时全部走 after，行为与 v1 完全一致。
"""
import json
import os


class Timeline:
    def __init__(self, data=None, path=None):
        if data is None and path and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        self.data = data or {}
        self.scenes = self.data.get("scenes", [])
        self.source = self.data.get("source", "manual")

    def scene_duration(self, index):
        if index < len(self.scenes):
            return self.scenes[index].get("duration")
        return None

    def word_time(self, scene_index, word, occ=1, lead=0.0):
        """返回词出现时刻（场景内秒）；找不到返回 None。"""
        if scene_index >= len(self.scenes):
            return None
        hits = [w for w in self.scenes[scene_index].get("words", [])
                if w.get("w") == word]
        if occ <= 0 or occ > len(hits):
            # 退而求其次：子串匹配
            hits = [w for w in self.scenes[scene_index].get("words", [])
                    if word in w.get("w", "")]
        if not hits:
            return None
        w = hits[min(occ - 1, len(hits) - 1)]
        return max(0.0, float(w.get("start", 0.0)) - float(lead))

    def resolve_cue(self, scene_index, element, fallback_time):
        """解析元素的触发时刻。返回 (秒, 来源)。"""
        if "cue" in element:
            cue = element["cue"] if isinstance(element["cue"], dict) else {}
            word = cue.get("word")
            if word:
                t = self.word_time(scene_index, word,
                                   int(cue.get("occ", 1)),
                                   float(cue.get("lead", 0.0)))
                if t is not None:
                    return t, "cue"
        if "at_sec" in element and isinstance(element["at_sec"], (int, float)):
            return float(element["at_sec"]), "at_sec"
        return fallback_time, "after"

    @classmethod
    def from_tts_parts(cls, parts, source="tts", fps=24):
        """由 TTS 分片 [(word_or_text, duration), ...] 构造单幕时间线。"""
        words, t = [], 0.0
        for text, dur in parts:
            words.append({"w": text, "start": round(t, 4), "end": round(t + dur, 4)})
            t += dur
        return cls({"source": source, "fps": fps,
                    "scenes": [{"duration": round(t, 4), "words": words}]})

    def to_file(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
