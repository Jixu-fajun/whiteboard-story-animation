# 故障自检清单

## 环境类

| 症状 | 原因 | 处置 |
|---|---|---|
| 中文标题/字幕变方块 | 字体探测失败 | `python scripts/doctor.py` 看字体路径；设 `WHITEBOARD_FONT=C:/Windows/Fonts/msyh.ttc` |
| ffmpeg 找不到 | PATH 未配 | 设 `WHITEBOARD_FFMPEG=<ffmpeg.exe 绝对路径>`；须含 libx264 |
| 找不到 ffprobe | 未装 | 可忽略，引擎自动用 ffmpeg -i 解析时长 |
| 资源文件缺失 | 整包复制漏了 assets | 确认 assets/ 下 hand.png / maps.json / 图库.md / themes.json 齐全 |
| 整包复制到中文路径出错 | 旧版写死路径 | v2 已解耦；若仍出错检查 `SKILL_ROOT` 解析 |

## 渲染类

| 症状 | 原因 | 处置 |
|---|---|---|
| SVG path 解析失败 "list index out of range" | 用了不支持的命令（如 T/S/A） | 只用 M/L/H/V/C/Q/Z；贝塞尔用 C/Q 显式写 |
| 元素超出画布警告 | 坐标或 scale 过大 | 调 `layout` 的 top/bottom/scale，或加 `allow_overflow:true` |
| 文字重叠警告 | 两文字 bbox 相交 | 调位置/字号，或加 `allow_overlap:true`（故意重叠时） |
| 描线没画完 | 笔画太多，时长不够 | 减元素数量，或加长 narration/audio 时长 |
| 圆/矩形画成一条线 | 把 `width` 当尺寸用了 | 圆用 cx/cy/r，矩形用 x/y/w/h；`width` 只表示线宽 |
| 画面卡顿/一帧闪 | 场景切换时间太短 | 调 `transition`，用 `check_frames.py --out sheet.jpg` 看总览图定位 |
| seek 帧与顺序渲染不一致 | 非法的跳跃式 cache 调用 | 只用 `--frame-at`/`--seek`（内部走 replay），不要手动传 cache 跳跃调用 |
| 手图遮住字幕 | 笔尖落到下半区时手跟随，这是 A 原引擎的既有行为 | 调整 `layout.top/bottom` 把绘图区上移；或用 `reference_style:true` 用横屏小字幕布局 |

## 配音类

| 症状 | 原因 | 处置 |
|---|---|---|
| `WSServerHandshakeError 403` | edge-tts 被微软按 IP 封锁 | 重试无用；用 `--backend apiz`，先看 `apiz auth login --api-key sk-...` |
| apiz 429 余额不足 | 余额 < 10 元 | `apiz account balance` 充值 |
| 配音生成 0 字节文件 | edge-tts NoAudioReceived | 删掉 0 字节 mp3 重跑（`<2k` 的文件） |
| TTS 把 `claw_core` 读成"下划线 core" | edge-tts 把 `_` 读出来 | TTS 前把文本里的 `_` 替换成空格 |
| 描线与口播对不上 | 改了文案没重跑对时 | 重跑 `tts.py`（会重写 timeline.json），画面代码不用改 |
| 渲染末尾报 audio/xxx.wav 不存在 | 旧版 render.py 音频路径解析在 ctx 构建之后（已修 v2） | 确认用最新版 render.py；相对 audio 路径按 story.json 所在目录解析 |

## 主题类

| 症状 | 原因 | 处置 |
|---|---|---|
| 换主题后底色没变 | 分镜顶层写了 `background` 覆盖 theme | 移除 `background` 字段，或改它的值 |
| 主题色太浅看不清 | ink/sub 与 paper 对比不足 | 自定义 theme 时 ink 灰度 ≤ 60，sub ≤ 80 |
| 手图与主题撞色 | hand.png 是固定橙色手 | 用 `--pen-follows-ink` 让笔杆随线条变色；手本身不自动着色 |
| 手周围出现矩形色块 / 残影 | 旧 hand.png 是粗糙抠图，掌心有纯色补丁 | 运行 `python scripts/clean_hand.py --preview` 重建（已内置）。**不要**恢复用 `ImageDraw.floodfill` 找内孔——Pillow 13 下会灌入 0 像素，把整张画布非实心区填成皮肤，重现矩形色块 |
| 深色主题下线条/填充看不见 | 调色板没自动提亮 | theme 加 `"dark":true`；自定义主题 `fill_mix` 降到 0.55 左右 |
| 竖屏绘图压住标题 / 偏上 | `_vcenter` 只改 pts 没同步 render_pts（v1 隐藏 bug） | v3 已修：render_pts 与 polys 同步平移，且仅 `H > W` 竖屏生效。横屏不居中属正常 |
| 手放置位置偏 | 笔尖锚点不对 | 锚点在 `assets/hand.json` 的 `anchor`，改后无需动引擎代码 |

## 原声对齐类

| 症状 | 原因 | 处置 |
|---|---|---|
| faster-whisper 模型下载超时 | hf.co 被墙 | 设 `HF_ENDPOINT=https://hf-mirror.com` 和 `HF_HUB_DISABLE_XET=1` |
| 长音频转写 OOM | 整段推理内存峰值 | align.py 已内置 300s 分块 |
| 对齐句子时间错乱 | 脚本与原声不是同一版 | 核对 sentences.txt 与原声内容 |

## 验收定义

发布前必须全绿：
1. `python scripts/doctor.py` 退出码 0
2. `python scripts/selftest.py` 九项 PASS
3. `python scripts/render.py story.json --check` 无错误
4. `python scripts/audit.py story.json --strict` 无问题
5. `python scripts/check_frames.py story.json --out sheet.jpg` 无空屏/卡帧
6. `python scripts/verify.py --file out.mp4` PASS
7. 抽帧目检：开场标题动画中、描线中途（手在画）、场景完成、转场
8. 完整播放：描线节奏跟口播对、字幕换场准、手没盖住关键内容
