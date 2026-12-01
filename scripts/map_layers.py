#!/usr/bin/env python3
"""给 maps.json 地图添加经纬度标注、高亮、波浪和箭头。"""
import copy
import math


def place_map(m, at, scale, labels=False, static=False):
    elements = copy.deepcopy(m["elements"])
    for e in elements:
        e.update({"at": list(at), "scale": scale, "smooth": True})
        if static:
            e["static"] = True
    if labels:
        for label in copy.deepcopy(m.get("labels", [])):
            label.update({"place": list(at), "scale": scale})
            elements.append(label)
    return elements


def highlight_group(m, name, at, scale, width=5, static=False):
    start, end = m["groups"][name]
    elements = copy.deepcopy(m["elements"][start:end])
    for e in elements:
        e.update({"at": list(at), "scale": scale, "width": width,
                  "color": "accent", "smooth": True})
        if static:
            e["static"] = True
    return elements


def local_xy(m, lon, lat):
    if m.get("longitude_range") == [0, 360]:
        lon %= 360
    p = m["projection"]
    x = p["ox"] + (lon * p["kx"] - p["x0"]) * p["k"]
    y = p["oy"] + (p["y1"] - lat) * p["k"]
    return x, y


def geo_path(m, points, at, scale, color="accent", width=5, arrow=False, static=False):
    pts = [local_xy(m, lon, lat) for lon, lat in points]
    d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    if arrow and len(pts) >= 2:
        x0, y0 = pts[-2]
        x1, y1 = pts[-1]
        length = math.hypot(x1 - x0, y1 - y0) or 1.0
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        px, py = -uy, ux
        size = 18.0
        left = (x1 - size * ux + size * 0.55 * px, y1 - size * uy + size * 0.55 * py)
        right = (x1 - size * ux - size * 0.55 * px, y1 - size * uy - size * 0.55 * py)
        d += (f" M{x1:.1f} {y1:.1f} L{left[0]:.1f} {left[1]:.1f}"
              f" M{x1:.1f} {y1:.1f} L{right[0]:.1f} {right[1]:.1f}")
    element = {"type": "path", "d": d, "at": list(at), "scale": scale,
               "color": color, "width": width, "smooth": True}
    if static:
        element["static"] = True
    return element


def geo_text(m, lon, lat, text, at, scale, size=24, color="accent", center=True, after=0):
    x, y = local_xy(m, lon, lat)
    if center:
        x -= len(text) * size / 2
    return {"type": "text", "text": text, "at": [round(x, 1), round(y - size, 1)],
            "place": list(at), "scale": scale, "size": size, "color": color, "after": after}


def geo_ellipse(m, lon, lat, rx, ry, at, scale, color="accent", width=5, static=False):
    x, y = local_xy(m, lon, lat)
    element = {"type": "circle", "cx": round(x, 1), "cy": round(y, 1),
               "r": rx, "ry": ry, "at": list(at), "scale": scale,
               "color": color, "width": width}
    if static:
        element["static"] = True
    return element


def geo_waves(m, lon1, lon2, lat, at, scale, waves=3, gap=5, amp=1.5,
              color="accent", width=5, static=False):
    elements = []
    for j in range(waves):
        points = []
        for i in range(49):
            t = i / 48
            points.append((lon1 + (lon2 - lon1) * t,
                           lat + (j - (waves - 1) / 2) * gap + amp * math.sin(t * math.pi * 8)))
        elements.append(geo_path(m, points, at, scale, color, width, static=static))
    return elements


def geo_dashed_latitude(m, lon1, lon2, lat, at, scale, dash=2.0, gap=1.5,
                        color="accent", width=4):
    parts = []
    lon = lon1
    while lon < lon2:
        end = min(lon + dash, lon2)
        a = local_xy(m, lon, lat)
        b = local_xy(m, end, lat)
        parts.append(f"M{a[0]:.1f} {a[1]:.1f} L{b[0]:.1f} {b[1]:.1f}")
        lon += dash + gap
    return {"type": "path", "d": " ".join(parts), "at": list(at), "scale": scale,
            "color": color, "width": width, "smooth": True}
