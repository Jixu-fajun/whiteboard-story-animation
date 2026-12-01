#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tts.py — 配音生成 + 时间线回写（Phase 2，移植自 C 的 gen_tts + apiz 兜底）。

读分镜 JSON 每幕的 narration → 逐幕 edge-tts 生成音频 → 用分片真实时长写
timeline.json → 回写分镜的 audio 字段（相对路径）。

edge-tts 常被微软 403 封锁（按 IP/地区），检测到 403 时：
- 自动尝试 apiz CLI（需已安装并登录：apiz auth login --api-key sk-...）
- 都失败则报错退出，提示用户看 references/troubleshooting.md

用法：
  python scripts/tts.py story.json --out-dir audio --voice zh-CN-XiaoxiaoNeural
  python scripts/tts.py story.json --out-dir audio --backend apiz
  python scripts/tts.py story.json --dry-run
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import paths  # noqa: E402
from core.timeline import Timeline  # noqa: E402

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"


def edge_tts(text, out_path, voice, speed=1.0):
    try:
        import edge_tts as et
    except ImportError:
        raise RuntimeError("edge-tts 未安装：pip install edge-tts")
    import asyncio
    rate_pct = int((speed - 1.0) * 100)
    rate = f"{'+' if rate_pct >= 0 else ''}{rate_pct}%"

    async def run():
        comm = et.Communicate(text, voice, rate=rate)
        await comm.save(out_path)

    try:
        asyncio.run(run())
    except Exception as e:
        msg = str(e)
        if "403" in msg or "Handshake" in msg:
            raise RuntimeError("EDGE_403")
        raise
    if not os.path.isfile(out_path) or os.path.getsize(out_path) < 1024:
        raise RuntimeError("edge-tts 生成的文件为空或过小")
    return out_path


def apiz_tts(text, out_path, voice):
    import shutil
    if not shutil.which("apiz"):
        raise RuntimeError("apiz CLI 未安装：curl -fsSL https://apiz.ai/cli | sh，然后 apiz auth login")
    r = subprocess.run(["apiz", "speak", "--text", text, "--voice", voice,
                        "--output-file", out_path], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("apiz 失败：" + r.stderr.strip()[:300])
    if not os.path.isfile(out_path) or os.path.getsize(out_path) < 1024:
        raise RuntimeError("apiz 生成的文件为空")
    return out_path


def generate_audio(text, out_path, voice, backend="auto", speed=1.0):
    """返回 (实际后端, 错误列表)。"""
    errors = []
    if backend in ("auto", "edge"):
        try:
            return "edge", edge_tts(text, out_path, voice, speed), errors
        except RuntimeError as e:
            if str(e) == "EDGE_403":
                errors.append("edge-tts 403（被封锁）")
                if backend == "edge":
                    raise RuntimeError("edge-tts 403：改用 --backend apiz 或看 references/troubleshooting.md")
            else:
                raise
    try:
        return "apiz", apiz_tts(text, out_path, voice), errors
    except RuntimeError as e:
        errors.append(str(e))
        raise RuntimeError("配音失败：" + "；".join(errors))


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    story = sys.argv[1]
    with open(story, encoding="utf-8") as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(story))
    out_dir = os.path.join(base, "audio")
    voice = cfg.get("voice", DEFAULT_VOICE)
    speed = float(cfg.get("speed", 1.0))
    backend = "auto"
    dry = False
    i = 2
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--out-dir":
            p = sys.argv[i + 1]; out_dir = p if os.path.isabs(p) else os.path.join(base, p); i += 2
        elif a == "--voice":
            voice = sys.argv[i + 1]; i += 2
        elif a == "--speed":
            speed = float(sys.argv[i + 1]); i += 2
        elif a == "--backend":
            backend = sys.argv[i + 1]; i += 2
        elif a == "--dry-run":
            dry = True; i += 1
        else:
            print("不识别的参数：" + a); sys.exit(2)

    scenes = cfg.get("scenes", [])
    if dry:
        for si, sc in enumerate(scenes, 1):
            print(f"[{si}] {sc.get('narration','')[:40]}")
        print("（dry-run，未生成音频）")
        return

    os.makedirs(out_dir, exist_ok=True)
    tl_scenes = []
    used_backend = None
    for si, sc in enumerate(scenes, 1):
        text = sc.get("narration", "").strip()
        if not text:
            print(f"[{si}] 无 narration，跳过")
            tl_scenes.append({"id": f"s{si:02d}", "duration": 0.0, "words": []})
            continue
        out_path = os.path.join(out_dir, f"s{si:02d}.mp3")
        b, _, warns = generate_audio(text, out_path, voice, backend, speed)
        used_backend = used_backend or b
        for w in warns:
            print("提示：" + w)
        dur = paths.probe_duration(out_path)
        print(f"[{si}] {b} → {os.path.basename(out_path)} ({dur:.2f}s)")
        # 按标点/字拆词，给字级卡点用（粗粒度，子句级保底）
        words = []
        import re
        segs = re.findall(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+|[，。！？、；：]", text)
        if dur and segs:
            per = dur / len(segs)
            t = 0.0
            for s in segs:
                words.append({"w": s, "start": round(t, 4), "end": round(t + per, 4)})
                t += per
        tl_scenes.append({"id": f"s{si:02d}", "duration": round(dur, 4),
                          "audio": os.path.relpath(out_path, base).replace("\\", "/"),
                          "words": words})
        # 回写分镜 audio
        sc["audio"] = os.path.relpath(out_path, base).replace("\\", "/")

    tl = Timeline({"source": used_backend or "tts", "fps": int(cfg.get("fps", 24)),
                   "voice": voice, "scenes": tl_scenes})
    tl_path = os.path.join(base, "timeline.json")
    tl.to_file(tl_path)
    story_out = os.path.join(base, os.path.basename(story).replace(".json", ".with_audio.json"))
    with open(story_out, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print("OK 时间线：", tl_path)
    print("OK 带配音分镜：", story_out)
    print("下一步：python scripts/render.py " + os.path.basename(story_out) +
          " -o out.mp4 --timeline timeline.json")


if __name__ == "__main__":
    main()
