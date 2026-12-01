#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify.py — 成片校验（Phase 1.5，移植自 C 的 verify_media.py）。

检查：
- 文件存在且非空
- 可解码（ffmpeg -v error -i ... -f null -）
- 时长与期望一致（±0.75s）
- 音视频流齐全

用法：python scripts/verify.py --file out.mp4 [--expect 12.3] [--json]
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import paths  # noqa: E402


def probe(path):
    ffmpeg = paths.find_ffmpeg()
    info = {"duration": None, "video": False, "audio": False}
    ffprobe = paths.find_ffprobe()
    if ffprobe:
        r = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                            "format=duration:stream=codec_type", "-of", "json", path],
                           capture_output=True, text=True)
        try:
            data = json.loads(r.stdout)
            info["duration"] = float(data.get("format", {}).get("duration", 0)) or None
            types = [s.get("codec_type") for s in data.get("streams", [])]
            info["video"] = "video" in types
            info["audio"] = "audio" in types
            return info
        except Exception:
            pass
    # 降级：ffmpeg -i 解析
    r = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True)
    import re
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    info["video"] = "Video:" in r.stderr
    info["audio"] = "Audio:" in r.stderr
    return info


def verify(path, expect=None):
    errors = []
    if not os.path.isfile(path):
        return {"ok": False, "errors": ["文件不存在：" + path]}
    if os.path.getsize(path) < 1024:
        errors.append("文件过小，可能损坏")
    info = probe(path)
    if not info["video"]:
        errors.append("无视频流")
    if not info["audio"]:
        errors.append("无音频流")
    if expect and info["duration"]:
        if abs(info["duration"] - expect) > 0.75:
            errors.append(f"时长偏差：实际 {info['duration']:.2f}s，期望 {expect:.2f}s")
    # 可解码
    ffmpeg = paths.find_ffmpeg()
    r = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "null", "-"],
                       capture_output=True, text=True)
    if r.returncode != 0 or r.stderr.strip():
        errors.append("解码失败：" + r.stderr.strip()[:200])
    return {"ok": not errors, "errors": errors, "info": info}


def main():
    if "--file" not in sys.argv:
        print(__doc__); sys.exit(1)
    path = sys.argv[sys.argv.index("--file") + 1]
    expect = None
    if "--expect" in sys.argv:
        expect = float(sys.argv[sys.argv.index("--expect") + 1])
    result = verify(path, expect)
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["ok"]:
            i = result["info"]
            print(f"成片校验 PASS：{i.get('duration')}s，视频流={'有' if i['video'] else '无'}，音频流={'有' if i['audio'] else '无'}")
        else:
            print("成片校验 FAIL")
            for e in result["errors"]:
                print("  -", e)
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
