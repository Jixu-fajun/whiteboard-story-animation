# 风格预设（来自 B 的 16 种代码视频风格，适配双轨引擎）

**本 SKILL 默认主题 = `marker`（橙色马克笔手绘）**：低眩光纸白底 `#EEF1EE` + 橙色主强调 `#E8722A`，配锁定素材 `drawing-hand.png`（笔杆印「姜哥爱胡说」）。深色科普风用 `--theme midnight`。

## 双轨与风格的关系

| 轨道 | 画法 | 适合风格 | 入口 |
|---|---|---|---|
| **轨 B（vector）** | SVG path 逐笔描线，`frame_at(t)` 确定性 | 04 白板手绘 / 02 等距流程 / 09 数学可视化 / 10 地图动画 / 11 数据信息图 / 13 卡点金句 / 15 时间线 | `render.py story.json` |
| **轨 A（reveal）** | 位图分区揭墨（骨架/网格→添彩），保留主 SKILL 编排 | 01 皮影戏 / 08 绘本科普 / 有完整线稿插画的故事场景 | `scripts/reveal/render_stream_whiteboard.py 图片 标注.json 输出.mp4` |

具象人物/动物/器物用 `render_art.py` 出完整线稿后走轨 A；简笔符号/流程/地图走轨 B。

以下 16 种是 B 的现成风格，按题材挑 1-2 种用于**开头对比样片**或**不配音的 10 秒短片**。

## 用法

1. 从下表选风格，读「画面写法」。
2. 在分镜 JSON 里用 `theme` + `elements`（path/circle/rect/text/tag）实现——A 的图库 `assets/图库.md` 和地图 `assets/maps.json` 可直接复用。
3. 先出 3 秒样片给用户挑：`python scripts/render.py story.json --frame-at 1.5 --png sample.png` 或 `--seek 0 --frames 12`。
4. 定了再出全片。

## 16 种风格 × A 的实现要点

| # | 风格 | 题材 | A 里的实现要点 |
|---|---|---|---|
| 01 | 皮影戏 | 历史典故 | 用深色剪影 path + 暖米主题 warm，关节用 circle 连接 |
| 02 | 等距流程 | 流程环节 | 用 `layout.columns` + 菱形箭头 path，orange 强调当前环节 |
| 03 | 比例尺对比 | 大小数量 | 用 circle 半径按真实比例，逐帧放大 scale |
| 04 | 白板手绘 | 通用 | A 默认风格，直接用 |
| 05 | 汉字演变 | 年代演变 | 用 text 元素逐笔写出（TextEl 的擦除动画），配 sakura 主题 |
| 06 | 3D 拆解 | 构造原理 | A 是 2D，用多个 path 错层摆放 + 橙色引线标注近似 |
| 07 | 像素典故 | 故事 | 用 rect 元素拼像素块，硬切换场景 |
| 08 | 绘本科普 | 讲小孩 | 手抖线条 + mint 主题 + 圆润 path |
| 09 | 数学可视化 | 公式推导 | 单画布生长（growth）+ circle/path 精确几何 |
| 10 | 地图动画 | 路线 | 直接加载 `assets/maps.json` + `scripts/map_layers.py` 加路线 |
| 11 | 数据信息图 | 数据 | 用 rect 画柱状图，text 显示数字，circle 做比例 |
| 12 | 扁平 MG | 循环过程 | 无描边 path（width 小）+ 纯色填充 + cool 主题 |
| 13 | 卡点金句 | 方法步骤 | text 元素大字 + `after` 卡点，每个词一个 tag |
| 14 | 漫画分格 | 讲道理 | `layout.columns` 分格 + 橙色重点 |
| 15 | 时间线 | 年代演变 | 横向 path 时间轴 + tag 节点逐年点亮 |
| 16 | 小黑手绘 |  Narrative | A 无此角色素材，跳过或用图库简笔人物替代 |

## 铁律

- 风格只是「开头对比」的手段，**A 的默认橙色手绘才是主体**，不要为风格牺牲「图画跟台词走」的核心纪律。
- 具象人物/物件优先用完整线稿（`render_art.py`），别用几何拼凑——这是 A v1.13 的硬规则。
- 所有风格都必须过 `--check` + `audit.py` + `check_frames.py` 三关。
