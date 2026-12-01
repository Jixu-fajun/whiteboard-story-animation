# 分镜 JSON v2 规范

> v2 **完全兼容 v1**：所有新字段可选，缺省行为 = A 原引擎行为。

## 顶层字段

```json
{
  "size": [1080, 1920],
  "fps": 24,
  "theme": "paper",
  "background_style": "soft",
  "safe_area": "default",
  "reference_style": false,
  "transition": 0.4,
  "voice": "zh-CN-XiaoxiaoNeural",
  "speed": 1.0,
  "watermark": "@你的账号",
  "output": "成品.mp4",
  "scenes": [ ... ]
}
```

| 字段 | 类型 | 说明 | v2 新增 |
|---|---|---|---|
| size | [w,h] | 画幅，默认 1080×1920 | |
| fps | int | 帧率，默认 24 | |
| theme | 名称或对象 | paper(默认)/classic/warm/cool/mint/sakura/midnight，或 `{"paper":"#...","ink":"#...","accent":"#...","sub":"#..."}` | ✓ |
| background | #RRGGBB | 覆盖底色，优先级高于 theme | |
| background_style | soft/plain/dots/grid | 背景纹理；默认 soft（轻暗角，护眼） | ✓ |
| safe_area | default/douyin | 标题/字幕安全区预设，短视频平台避免被 UI 遮挡 | ✓ |
| voice / speed | 字符串/浮点 | TTS 音色与语速 | ✓ |
| watermark | 字符串 | 右上角水印 | |

**默认视觉**：主题 `paper` + `soft` 背景 + MiSans 字体 + 9 色调色板。想回退 A 原版观感用 `"theme":"classic","background_style":"plain"`。

## 场景字段

```json
{
  "title": "场景标题",
  "narration": "这一幕口播，同时是底部字幕",
  "audio": "audio/s01.mp3",
  "hold": 0.4,
  "layout": {"columns": 3, "margin": 50, "gap": 40, "top": 170, "bottom": 430, "auto_tags": true},
  "elements": [ ... ]
}
```

- `audio`：相对路径按分镜文件所在目录解析。由 `tts.py` 自动生成。
- `layout`：网格布局，元素按 `group` 分组整体对齐（left/middle/right）。
- `narration`：没有 `audio` 时按字数估时并配静音。

## 元素字段

| type | 必填 | 说明 |
|---|---|---|
| path | `d` | SVG path（M/L/H/V/C/Q/Z），`width` 线宽，`color` 见下方调色板，`fill:"teal"` 闭合淡填充，`static:true` 静态底图，`smooth:true` 关手抖 |
| circle | `cx,cy,r` | 可选 `ry` 画椭圆 |
| rect | `x,y,w,h` | 注意 `w/h` 是尺寸，`width` 是线宽 |
| text | `text` | `size` 字号，`bold`，`at:[x,y]`，逐字写出动画；`highlight:"amber"` 荧光笔衬底 |
| tag | `text` | 竖条标签，画完对应元素后淡入，颜色随强调色 |

**颜色写法**：`ink` / `accent`（角色色）、`blue` `teal` `green` `amber` `red` `purple` `pink` `brown` `slate`（9 色调色板）、`#RRGGBB`（自定义）。深色主题下调色板自动提亮。

通用可选：
- `at:[x,y]` 位置（circle/rect 用 cx/cy 或 x/y）
- `scale` 缩放（只接受数值）
- `after:N` — 第 N 笔画完出现（v1 原有，兜底触发）✓兼容
- `cue:{"word":"碳中和","occ":1,"lead":0.1}` — **v2 新增**：按旁白里这个词出现时触发，需 timeline.json
- `at_sec: 12.3` — **v2 新增**：场景内绝对秒触发
- `allow_overlap:true` / `allow_overflow:true` — 豁免审计警告

## 触发优先级

`cue` > `at_sec` > `after`。没有 timeline.json 时 `cue` 自动降级到 `after`，行为与 v1 一致。

## 字级时间线（timeline.json）

由 `tts.py` 或 `align.py` 生成，格式见 `scripts/core/timeline.py` 顶部注释。手写一个的最小例子：

```json
{
  "source": "manual",
  "fps": 24,
  "scenes": [
    {"id":"s01", "duration":6.2, "words":[
      {"w":"碳","start":0.32,"end":0.51},
      {"w":"中和","start":0.51,"end":1.20}
    ]}
  ]
}
```
