# whiteboard-story-animation

> 把 SRT 字幕或讲稿，变成一支"边讲边画"的手绘白板动画视频。

一个双引擎的白板动画生成工具：默认输出**橙色马克笔手绘风**的 9:16 竖屏短视频，支持字级卡点、确定性逐帧渲染、主题换肤、语音合成与自动质检。适合科普讲解、教学短视频、知识卡片等场景。

[English README](README.en.md) · [许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)

---

## ✨ 特性

- **双轨渲染引擎**
  - **轨 B（vector，默认）**：SVG path 逐笔描线，`frame_at(t)` 时间纯函数，任意时刻可精确复现、可 seek、可局部重渲。适合简笔符号、流程框、地图、数据图、金句卡点。
  - **轨 A（reveal）**：分区 mask 编排 + 连续笔迹的"揭墨"动画，适合完整线稿插画的人物/动物叙事场景。
- **图画跟台词走**：元素按旁白语义顺序出场，支持 `"cue": {"word": "关键词"}` 字级卡点（基于字级时间线）。
- **多主题换肤**：`marker`（默认）/ `midnight` / `paper` / `classic` / `warm` / `cool` / `mint` / `sakura`，另可传自定义 JSON。
- **配套工具链**：字幕转 story、TTS 配音（edge-tts，403 自动回退 apiz）、原声对齐、严格布局审计、抽帧质检、成片校验。
- **开箱即用**：内置 MiSans 中文字体（含商用授权）与 30+ 种简笔画笔画库、45 张真实地图。

---

## 📦 安装

```bash
# 轨 B（默认）所需
pip install -r requirements.txt        # Pillow
# 另需 FFmpeg（含 libx264），并确保 ffmpeg / ffprobe 在 PATH 中
```

**可选依赖**

```bash
pip install edge-tts                   # 配音（默认音色 zh-CN-XiaoxiaoNeural）
pip install faster-whisper             # 原声对齐（align.py）
pip install -r requirements-art.txt    # 轨 A 线稿生成（render_art.py）
```

轨 A 首次使用需创建独立虚拟环境（不污染主环境）：

```bash
cd scripts/reveal
python prepare_env.py --check           # 末行输出 ENV_PY=<路径>
python prepare_env.py                   # 缺则创建 .venv 并安装 opencv-python/numpy/av/Pillow
```

运行自检：

```bash
cd scripts
python doctor.py                        # 字体 / FFmpeg / 手部素材 / 资源自检
python selftest.py                      # 9 项回归测试
```

---

## 🚀 快速开始（轨 B，约 5 分钟出片）

以一段字幕生成短视频为例：

```bash
# 1. 字幕 → story.json + timeline.json
python scripts/srt_to_story.py 字幕.srt ./myvideo --theme marker --track vector

# 2. 编辑 ./myvideo/story.json，为每一幕填 elements（画面元素）
#    可从 assets/通用分镜模板.json 复制，笔画参考 assets/图库.md

# 3.（可选）配音：由 narration 生成音频并回写时间线
python scripts/tts.py ./myvideo/story.json

# 4. 检查：结构 + 严格布局审计
python scripts/render.py ./myvideo/story.with_audio.json --check
python scripts/audit.py ./myvideo/story.with_audio.json --strict

# 5. 出样帧看画风 → 出片
python scripts/render.py ./myvideo/story.with_audio.json --frame-at 1.5 -o ./myvideo/sample.png
python scripts/render.py ./myvideo/story.with_audio.json --timeline ./myvideo/timeline.json -o ./myvideo/out.mp4

# 6. 质检：抽帧 + 成片校验
python scripts/check_frames.py ./myvideo/story.with_audio.json --sample 5 --out ./myvideo/sheet.jpg
python scripts/verify.py --file ./myvideo/out.mp4
```

> 提示：抽帧看画风时请取**幕末**时间点（如幕长 8 秒就取 6~7 秒），幕首线条还没画完。`--sample 5` 而非默认 12，因为 seek 需从幕首重放，长片采样过多可能超时。

---

## 🧩 story.json 格式速览

```json
{
  "size": [1080, 1920],
  "fps": 24,
  "theme": "marker",
  "background_style": "soft",
  "safe_area": "douyin",
  "voice": "zh-CN-XiaoxiaoNeural",
  "scenes": [
    {
      "title": "这一幕的标题",
      "narration": "这一幕的口播，同时作为底部字幕",
      "elements": [
        {"type": "path", "d": "M0 0 L100 100", "width": 6, "color": "accent"},
        {"type": "circle", "cx": 300, "cy": 400, "r": 50},
        {"type": "text", "text": "关键词", "at": [200, 300], "size": 56, "cue": {"word": "关键词"}},
        {"type": "tag", "text": "小标签", "after": 3}
      ]
    }
  ]
}
```

元素类型：`path` / `circle` / `rect` / `text` / `tag`。触发优先级 `cue > at_sec > after`；无 timeline 时 `cue` 自动降级为 `after`。完整字段见 [`references/story-format.md`](references/story-format.md)。

主题色板：`blue teal green amber red purple pink brown slate`，任意两色同屏不打架。自定义主题示例：

```bash
--theme '{"paper":"#F0EADC","ink":"#2B2B2B","accent":"#C0392B"}'
```

---

## 🎨 主题与资源

| 主题 | 底色 | 强调色 | 适合 |
|---|---|---|---|
| `marker`（默认）| `#EEF1EE` 纸白 | `#E8722A` 橙 | 橙色马克笔手绘 |
| `midnight` | `#1B2430` 深蓝 | `#FF8A4C` 橙 | 深色科普、夜间观看 |
| `paper` / `classic` | 纸白 / 奶白 | 橙 | 兼容旧片 |
| `warm` / `cool` / `mint` / `sakura` | 暖米 / 冷蓝 / 薄荷 / 樱粉 | 各主题色 | 书摘 / 技术 / 生活 / 人文 |

- `assets/图库.md` — 30+ 种现成简笔画笔画（直接抄 `d` 用）
- `assets/maps.json` — 45 张真实地图（中国含省界/九段线，世界 177 国）
- `assets/preview.html` — 轨 A 标注可视化编辑器（浏览器打开 → 载入文件夹 → 拖拽编辑 → 保存写回）
- `references/` — 讲稿写法、分镜规范、概念短片、深度科普、风格预设、排障手册

---

## 🔧 项目结构

```
whiteboard-story-animation/
├── SKILL.md                    # Agent 技能说明（workbuddy / claude skill 入口）
├── README.md / README.en.md    # 本文档
├── LICENSE / THIRD_PARTY_NOTICES.md
├── requirements*.txt
├── assets/                     # drawing-hand.png（锁定）+ 锚点 + MiSans 字体 + 图库/地图/主题/预览台
├── scripts/
│   ├── core/                   # 双轨共用：engine.py(frame_at) / theme.py / timeline.py / schema.py / paths.py
│   ├── render.py / srt_to_story.py / tts.py / align.py
│   ├── audit.py / check_frames.py / verify.py / selftest.py / doctor.py
│   └── reveal/                 # 轨 A：揭墨渲染 / SRT 解析 / 多幕合并 / 环境准备
├── references/                 # 讲稿 / 分镜 / 风格 / 排障文档
├── tests/                      # 示例 story / SRT / 标注 / 样图
└── vendor/                     # whiteboard-video-engine（render_art 依赖）
```

---

## ⚖️ 许可与署名

- 本项目代码：**MIT License**，见 [`LICENSE`](LICENSE)。
- **MiSans 字体**：由小米拥有商标权，免费向全社会开放使用（含商用），不得修改字体本身。详见 [`assets/fonts/LICENSE-MiSans.txt`](assets/fonts/LICENSE-MiSans.txt)。
- **手部素材**：`assets/drawing-hand.png` 笔杆上的 **"姜哥爱胡说"** 是作者个人标识，随项目保留。使用该素材即表示保留此标识；如需自有品牌，请自行替换该图片。
- 部分视觉风格提示词改写自 MIT 许可的 `hand-drawn-styles` / `story-to-handdrawn-video`，详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) 与 [`vendor/whiteboard-video-engine/THIRD_PARTY_NOTICES.md`](vendor/whiteboard-video-engine/THIRD_PARTY_NOTICES.md)。
- 本项目由 `srt-whiteboard-animation` 与 `handdrawn-explainer-v2` 融合改造而来。

---

## 🙌 贡献

欢迎 Issue 与 PR。提交前请跑 `python scripts/doctor.py` 与 `python scripts/selftest.py`，并确保 `audit.py --strict` 通过。详见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。
