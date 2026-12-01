#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""align.py — 原声直用：转写 + 文稿对齐 → timeline.json（Phase 3，移植自 C）。

场景：已有 mp3 原声 + 文字脚本，不想重新配音。用 faster-whisper 分块转写，
把脚本句子按字数比例估时后吸附到转写分段起点，产出 timeline.json。

用法：python scripts/align.py 原声.mp3 脚本.md 项目目录 [--model small]
依赖：pip install faster-whisper（首跑自动下模型，国内设 HF_ENDPOINT=hf-mirror.com）
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import paths  # noqa: E402
from core.timeline import Timeline  # noqa: E402

CHUNK = 300.0
OVERLAP = 3.0
SNAP = 8.0
MIN_GAP = 5.0


def transcribe(mp3, model_size="small"):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise RuntimeError("faster-whisper 未安装：pip install faster-whisper")
    dur = paths.probe_duration(mp3)
    ffmpeg = paths.find_ffmpeg()
    model = WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=2)
    segments, t, i = [], 0.0, 0
    while t < dur - 0.5:
        end = min(t + CHUNK + OVERLAP, dur)
        tmp = os.path.join(os.path.dirname(os.path.abspath(mp3)), f"_al_chunk_{i}.mp3")
        subprocess.run([ffmpeg, "-y", "-v", "error", "-ss", f"{t:.2f}", "-to", f"{end:.2f}",
                        "-i", mp3, tmp], check=True)
        segs, _ = model.transcribe(tmp, language="zh", vad_filter=True,
                                   vad_parameters={"min_silence_duration_ms": 300})
        for s in segs:
            st, en = s.start + t, s.end + t
            if segments and st < segments[-1]["end"] - 0.5:
                continue
            segments.append({"start": round(st, 2), "end": round(en, 2), "text": s.text.strip()})
        if os.path.exists(tmp):
            os.remove(tmp)
        print(f"转写块 {i}: {t:.0f}-{end:.0f}s（累计 {len(segments)} 段）", flush=True)
        t += CHUNK; i += 1
    return segments, dur


def split_sentences(text):
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    paras = [l.strip() for l in text.splitlines()
             if l.strip() and not l.strip().startswith(("#", ">", "（", "("))]
    sents, buf = [], ""
    for p in paras:
        for part in re.split(r"(?<=[。？！?!])", p):
            if not part:
                continue
            buf += part
            if len(buf) >= 18:
                sents.append(buf.strip()); buf = ""
        if buf.strip():
            sents.append(buf.strip()); buf = ""
    return [s for s in sents if s]


def align(sents, segments, dur):
    total = sum(len(s) for s in sents) or 1
    seg_times = sorted({round(x["start"], 2) for x in segments if x["start"] > 2.0})
    times, est = [], 0.0
    for s in sents:
        est += len(s) / total * dur
        cand = [t for t in seg_times if abs(t - est) <= SNAP]
        t = min(cand, key=lambda x: abs(x - est)) if cand else est
        if times and t - times[-1] < MIN_GAP:
            t = times[-1] + MIN_GAP
        times.append(round(t, 2))
    return times


def main():
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(1)
    mp3, script, project = sys.argv[1:4]
    model = "small"
    if "--model" in sys.argv:
        model = sys.argv[sys.argv.index("--model") + 1]
    with open(script, encoding="utf-8") as f:
        sents = split_sentences(f.read())
    print(f"脚本切句：{len(sents)} 句")
    segments, dur = transcribe(mp3, model)
    times = align(sents, segments, dur)
    os.makedirs(project, exist_ok=True)
    scenes = []
    for i, (sent, t) in enumerate(zip(sents, times)):
        end = times[i + 1] if i + 1 < len(times) else dur
        scenes.append({"id": f"s{i+1:02d}", "duration": round(end - t, 3),
                       "audio": os.path.relpath(mp3, project).replace("\\", "/"),
                       "audio_start": t, "audio_end": end,
                       "words": [{"w": sent, "start": 0.0, "end": round(end - t, 3)}]})
    tl = Timeline({"source": "asr", "fps": 24, "scenes": scenes})
    tl.to_file(os.path.join(project, "timeline.json"))
    with open(os.path.join(project, "sentences.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(f"{i+1:02d} [{t:.2f}s] {s}" for i, (t, s) in enumerate(zip(times, sents))))
    print("OK timeline.json / sentences.txt →", project)


if __name__ == "__main__":
    main()
