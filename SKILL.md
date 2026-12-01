---
name: whiteboard-story-animation
description: 叙事白板动画——把 SRT 字幕/讲稿做成手绘白板讲解视频。默认橙色马克笔手绘风（锁定素材 drawing-hand.png，笔杆印"姜哥爱胡说"），支持深色科普风与 7 套主题换肤。双引擎：轨 B 矢量 path 逐笔描线（frame_at(t) 确定性、字级卡点、可 seek），轨 A 位图分区揭墨（主 SKILL 的 mask 编排 + stream 笔迹）。当用户提供 SRT/讲稿并要求"字幕做成白板手绘/手绘讲解视频/按字幕分镜画白板动画/边画边讲"时触发。
agent_created: true
---

# 叙事白板动画（双轨引擎）

把 SRT 字幕或讲稿转成手绘白板动画。**默认画风 = 橙色马克笔手绘**：低眩光纸白底 `#EEF1EE` + 橙色主强调 `#E8722A` + 锁定手部素材 `assets/drawing-hand.png`（笔杆印"姜哥爱胡说"）。

## 核心纪律（不可破）

1. **图画跟台词走**——口播说到什么，画面就画什么。字幕事件顺序决定元素出场顺序，不是画面坐标。
2. **手部素材锁定**——必须用 `assets/drawing-hand.png`，笔杆"姜哥爱胡说"是用户个人标识，保留不清除（属"绘制手部例外"，非场景文字禁令）。`pen_follows_ink` 默认关闭以免覆盖标识。
3. **确定性**——轨 B 的唯一真源是 `frame_at(t)`：任意时刻画面由时间纯函数算出，可 seek、可复现、可局部重渲。
4. **每一步stop等确认**——默认工作流每步完成后停止，等用户明确确认才进行下一步。

## 双轨选择

| 轨道 | 画法 | 适合 | 入口 | 依赖 |
|---|---|---|---|---|
| **轨 B（vector，默认）** | SVG path 逐笔描线，`frame_at(t)` | 简笔符号、流程框、地图、数据图、卡点金句、时间线 | `scripts/render.py story.json` | Pillow + FFmpeg（内置 MiSans） |
| **轨 A（reveal）** | 分区 mask 编排 + stream 连续笔迹（骨架/网格→添彩） | 主 SKILL 式叙事场景、有完整线稿插画的人物/动物 | `scripts/reveal/render_stream_whiteboard.py` | 独立 `.venv`（cv2/numpy/av，见下） |

具象人物/动物/器物用 `render_art.py` 出完整线稿后走轨 A；简笔符号/流程/地图走轨 B。风格详见 `references/style-presets.md`。

## 主题换肤（多风格可切换）

```bash
python scripts/render.py story.json -o out.mp4 --theme marker      # 默认：橙色马克笔手绘
python scripts/render.py story.json -o out.mp4 --theme midnight    # 深色科普风
python scripts/render.py story.json -o out.mp4 --theme warm        # 暖米书摘
```

| 主题 | 底色 | 强调 | 适合 |
|---|---|---|---|
| **marker** | #EEF1EE 纸白 | #E8722A 橙 | **默认**，橙色马克笔手绘 |
| midnight | #1B2430 深蓝 | #FF8A4C 橙 | 深色科普、夜间观看 |
| paper | #EEF1EE | #E8622C | 原 v2 默认，兼容旧片 |
| classic | #F4F0E4 奶白 | #E8722A | 暖米旧纸，主 SKILL 观感 |
| warm / cool / mint / sakura | 暖米/冷蓝/薄荷/樱粉 | 各主题色 | 书摘/技术/生活/人文 |

自定义：`--theme '{"paper":"#F0EADC","ink":"#2B2B2B","accent":"#C0392B"}'`。背景样式 `--background-style soft|plain|dots|grid`。9 色协调调色板：`blue teal green amber red purple pink brown slate`，任意两色同屏不打架。

## 标准工作流（轨 B，7 步）

| 步 | 做什么 | 命令/文件 |
|---|---|---|
| 1 | 字幕转 story 骨架 + 字级 timeline | `python scripts/srt_to_story.py 字幕.srt 项目目录 [--theme marker] [--track vector]` |
| 2 | 写讲稿（文章/教程类必做） | `references/teaching-script.md` → 每幕 narration 逐拍表 |
| 3 | 填 elements（按字幕语义排序） | 复制 `assets/通用分镜模板.json`，按"场景铺垫→主体→动作→结果"安排，具象主体用 `render_art.py` |
| 4 | 配音（可选但推荐） | `python scripts/tts.py story.json` → 生成 timeline.json + 带 audio 的 story；或 `align.py` 原声直用 |
| 5 | 检查 | `python scripts/render.py story.json --check` + `python scripts/audit.py story.json --strict` |
| 6 | 出样片 → 出片 | `python scripts/render.py story.json --frame-at 1.5 -o sample.png` 看画风 → `python scripts/render.py story.json --timeline timeline.json -o out.mp4` |
| 7 | 质检 | `python scripts/check_frames.py story.json --sample 5 --out sheet.jpg` + `python scripts/verify.py --file out.mp4` |

> `--sample 5` 而非默认 12：seek 需从幕首重放，长片 12 帧采样在部分环境会超时。

## 字级卡点

元素写 `"cue":{"word":"碳中和"}` 即按旁白该词出现时刻触发（需 timeline.json，由 srt_to_story.py / tts.py / align.py 生成）。优先级 `cue > at_sec > after`；无 timeline 时降级到 `after`，行为兼容 v1。

## 环境自检

```bash
cd scripts
python doctor.py            # 字体/ffmpeg/锁定手部素材/资源
python selftest.py          # 9 项回归：字体/SVG/确定性seek/主题/9色板/背景/锁定手图锚点/填充高亮/安全区
python render.py story.json --check
```

轨 A 首次使用需建独立环境（不污染主环境）：
```bash
cd scripts/reveal
python prepare_env.py --check     # 末行 ENV_PY=<路径>
python prepare_env.py             # 缺则建 .venv 装 opencv-python/numpy/av/Pillow
<ENV_PY> render_stream_whiteboard.py 图片.png 标注.json 输出.mp4 assets/drawing-hand.png
```

## 轨 A 标注格式（annotation.json）

图片与标注同名：`foo.png` ↔ `foo.annotation.json`。每个元素含 `sequence`/`narrativeRole`/`subtitle`/`region`（原图整数像素）/`reveal`（`startMs`/`durationMs`/`protectedRegions`）。允许掩码 = region 扣除后续区域与保护区，未开始区域完全隐藏。示例见 `tests/sample-reveal.annotation.json`。可视化编辑用 `assets/preview.html`（Chrome/Edge 打开 → "打开文件夹"载入目录 → 拖拽编辑 → 保存写回）。

## 多幕合并

```bash
python scripts/reveal/merge_scenes.py --inputs 幕1.mp4 幕2.mp4 --output final.mp4
```

## 资源

- `assets/图库.md` — 30+ 种现成简笔画笔画
- `assets/maps.json` — 45 张真实地图（中国含省界/九段线，世界 177 国）
- `scripts/map_layers.py` — 地图上加文字/椭圆/波浪/箭头
- `scripts/render_art.py` / `vectorize.py` — 完整线稿路线（复杂主体）
- `references/` — story-format / teaching-script / concept-short-video / deep-fact-series / book-chapter-video / style-presets / troubleshooting

## 依赖

| 依赖 | 必须？ | 说明 |
|---|---|---|
| Python 3.10+ / Pillow / FFmpeg(libx264) | 轨 B 必须 | `doctor.py` 自检 |
| 中文字体 | 必须 | 内置 MiSans Regular/Medium/Bold，无需系统安装 |
| 锁定手部素材 | 必须 | `assets/drawing-hand.png` + `hand_drawing.json`（锚点 [110,66]） |
| cv2 / numpy / av | 轨 A 必须 | `scripts/reveal/prepare_env.py` 建独立 .venv |
| edge-tts / apiz | 可选 | 配音；403 自动切 apiz |
| faster-whisper | 可选 | `align.py` 原声对齐 |

## 已验证（2026-11-30）

doctor 全绿 / selftest 9/9 / 轨 B 完整成片 verify PASS（18.6s 音视频齐全）/ 轨 A 揭墨成片 PASS / cue 字级卡点生效 / 确定性 seek 一致 / marker 与 midnight 双主题样帧目视通过 / 多幕合并 PASS。质量评分复测见工作区《白板动画SKILL融合改造升级计划书.md》。
