#!/usr/bin/env python3
"""把参考图里的深色线稿轮廓提取为 whiteboard.py 可用的 path 元素。"""
import argparse
import json
from pathlib import Path
import cv2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    p.add_argument('--crop', required=True, nargs=4, type=int, metavar=('X0', 'Y0', 'X1', 'Y1'))
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--width', type=int, default=2)
    p.add_argument('--threshold', type=int, default=125)
    args = p.parse_args()
    image = cv2.imread(str(args.image))
    if image is None:
        raise SystemExit('读不到参考图片：' + str(args.image))
    x0, y0, x1, y1 = args.crop
    crop = image[y0:y1, x0:x1]
    mask = ((crop[:, :, 0] < args.threshold) & (crop[:, :, 1] < args.threshold) & (crop[:, :, 2] < args.threshold)).astype('uint8') * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    elements = []
    for contour in contours:
        if cv2.arcLength(contour, True) < 5 or cv2.contourArea(contour) < 0.8:
            continue
        if len(contour) >= 5:
            points = contour.reshape(-1, 2).astype('float32')
            for _ in range(2):
                previous = list(points[-1:]) + list(points[:-1])
                following = list(points[1:]) + list(points[:1])
                points = (previous + 2 * points + following) / 4
            contour = points.reshape(-1, 1, 2).round().astype('int32')
        approx = cv2.approxPolyDP(contour, 0.65, True)
        points = approx.reshape(-1, 2)
        if len(points) < 2:
            continue
        commands = [f'M{int(points[0][0]) + x0} {int(points[0][1]) + y0}']
        commands += [f'L{int(x) + x0} {int(y) + y0}' for x, y in points[1:]]
        commands.append('Z')
        elements.append({'type': 'path', 'd': ' '.join(commands), 'width': args.width, 'smooth': True})
    args.output.write_text(json.dumps(elements, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(elements)} 个轮廓 → {args.output}')


if __name__ == '__main__':
    main()
