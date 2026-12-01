#!/usr/bin/env python3
"""用完整线稿插画渲染手绘视频，不调用生图或配音 API。"""
import argparse
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ENGINE_SRC = SKILL_DIR / "vendor" / "whiteboard-video-engine" / "src"
sys.path.insert(0, str(ENGINE_SRC))

from whiteboard_skill.whiteboard import render_image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="白底完整线稿 PNG/JPG")
    parser.add_argument("-o", "--output", required=True, type=Path, help="输出 MP4")
    parser.add_argument("--source-image", type=Path, help="可选：同尺寸彩色原图，用于末尾上色")
    parser.add_argument("--source-fit", choices=["exact", "contain", "cover", "blur-fill"], default="exact")
    parser.add_argument("--duration", type=float, default=8.0, help="总秒数，默认 8")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--tail-color", type=float, default=2.0, help="末尾上色秒数")
    parser.add_argument("--hand", choices=["asian", "black", "children", "white", "procedural", "none"], default="asian")
    parser.add_argument("--stroke-detail", choices=["balanced", "rich", "max"], default="rich")
    parser.add_argument("--line-thickness", type=int, default=0, help="0 为自动线宽")
    parser.add_argument("--animation-preset", choices=["classic", "block-speedpaint"], default="classic")
    parser.add_argument("--color-fill", choices=["contour-wipe", "brush-scan", "top-down-blocks", "fade", "left-to-right-gradient"], default="contour-wipe")
    args = parser.parse_args()

    try:
        render_image(
            args.image,
            args.output,
            duration=args.duration,
            fps=args.fps,
            resolution=(args.width, args.height),
            tail_color_sec=args.tail_color,
            source_image_path=args.source_image,
            source_fit=args.source_fit,
            color_fill_mode=args.color_fill,
            hand_style=args.hand,
            line_thickness=args.line_thickness,
            stroke_detail=args.stroke_detail,
            animation_preset=args.animation_preset,
        )
    except Exception as exc:
        parser.exit(1, f"渲染失败：{exc}\n")
    print(args.output)


if __name__ == "__main__":
    main()
