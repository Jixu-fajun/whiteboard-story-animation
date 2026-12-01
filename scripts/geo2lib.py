#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地图库生成器：GeoJSON 边界数据 → whiteboard.py 可用的描线元素库（assets/maps.json）。
用法：python geo2lib.py [--out ../assets/maps.json] [--china-only|--world-only]
数据源（首次运行自动下载并缓存到 scripts/.geocache/）：
  中国+各省：阿里云 DataV.GeoAtlas（100000_full.json，34 省级行政区 + 南海诸岛）
  世界：Natural Earth 110m 国家边界（nvkelso/natural-earth-vector，含大洲属性）
"""
import json, math, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".geocache")
SOURCES = {
    "china": "https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json",
    "world": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson",
}

# 世界地图标签（经纬度 → 投影坐标）：七大洲 + 五大洋
CONTINENT_LABELS = {
    "亚洲": (85, 42), "欧洲": (22, 53), "非洲": (20, 4),
    "北美洲": (-102, 46), "南美洲": (-60, -16), "大洋洲": (134, -27), "南极洲": (0, -80),
}
OCEAN_LABELS = {
    "太平洋": (-152, -8), "太平洋·东": None,  # 占位不用
    "大西洋": (-32, 22), "印度洋": (76, -24),
    "北冰洋": (-45, 76), "南冰洋": (0, -63),
}
OCEAN_LABELS = {k: v for k, v in OCEAN_LABELS.items() if v}


def fetch(name):
    os.makedirs(CACHE, exist_ok=True)
    fp = os.path.join(CACHE, name + ".json")
    if not os.path.exists(fp):
        req = urllib.request.Request(SOURCES[name], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90) as r, open(fp, "wb") as f:
            f.write(r.read())
    with open(fp, encoding="utf-8") as f:
        return json.load(f)


def simplify(pts, tol):
    """Douglas-Peucker 抽稀（支持首尾同点的闭合环）。"""
    n = len(pts)
    if n < 3:
        return pts
    # 闭合环：去掉重复尾点，从最远处劈成两段开环分别抽稀
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6:
        pts = pts[:-1]
        n -= 1
        if n < 3:
            return pts
        m = max(range(n), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
        half1 = simplify(pts[:m + 1], tol)
        half2 = simplify(pts[m:] + [pts[0]], tol)
        return half1[:-1] + half2
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        x0, y0 = pts[a]; x1, y1 = pts[b]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy) or 1e-9
        dmax, imax = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * px - dx * py + x1 * y0 - y1 * x0) / L
            if d > dmax:
                dmax, imax = d, i
        if dmax > tol:
            keep[imax] = True
            stack += [(a, imax), (imax, b)]
    return [p for p, k in zip(pts, keep) if k]


def outer_rings(geom):
    """取要画的线：多边形取外环（闭合），线（如九段线）原样保留（不闭合）。
    返回 [(points, closed)]。"""
    t, c = geom["type"], geom["coordinates"]
    if t == "Polygon":
        return [(c[0], True)] if c else []
    if t == "MultiPolygon":
        return [(poly[0], True) for poly in c if poly]
    if t == "LineString":
        return [(c, False)]
    if t == "MultiLineString":
        return [(line, False) for line in c]
    return []


def clip_ring_at_zero(ring, positive):
    """沿本初子午线裁切闭合环，用于生成 0～360° 的太平洋中心地图。"""
    pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else list(ring)
    if len(pts) < 3:
        return []
    out = []
    prev = pts[-1]
    prev_in = prev[0] >= 0 if positive else prev[0] <= 0
    for cur in pts:
        cur_in = cur[0] >= 0 if positive else cur[0] <= 0
        if cur_in != prev_in:
            dx = cur[0] - prev[0]
            t = -prev[0] / dx if dx else 0.0
            cross = [0.0, prev[1] + (cur[1] - prev[1]) * t]
            out.append(cross)
        if cur_in:
            out.append(list(cur))
        prev, prev_in = cur, cur_in
    if len(out) < 3:
        return []
    if not positive:
        out = [[lon + 360 if lon <= 0 else lon, lat] for lon, lat in out]
    out.append(out[0])
    return out


def pacific_feature(ft):
    """把国家边界换到 0～360° 经度；跨本初子午线的国家先切开再平移。"""
    polygons = []
    for ring, closed in outer_rings(ft["geometry"]):
        if not closed:
            continue
        for positive in (True, False):
            clipped = clip_ring_at_zero(ring, positive)
            if clipped:
                polygons.append([clipped])
    return {"properties": ft.get("properties", {}),
            "geometry": {"type": "MultiPolygon", "coordinates": polygons}}


def projection_data(proj):
    return {k: getattr(proj, k) for k in ("kx", "x0", "y1", "k", "ox", "oy")}


class Projector:
    """经纬度 → 画布坐标（等距圆柱 + 纬度余弦修正，y 翻转）。"""

    def __init__(self, rings, box_w, box_h, margin=8):
        lats = [p[1] for ring in rings for p in ring]
        lat0 = math.radians(sum(lats) / len(lats)) if lats else 0.0
        self.kx = math.cos(lat0)
        pts = [(p[0] * self.kx, p[1]) for ring in rings for p in ring]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        self.x0, self.x1 = min(xs), max(xs)
        self.y0, self.y1 = min(ys), max(ys)
        k = min((box_w - 2 * margin) / max(self.x1 - self.x0, 1e-9),
                (box_h - 2 * margin) / max(self.y1 - self.y0, 1e-9))
        self.k = k
        self.ox = margin + (box_w - 2 * margin - (self.x1 - self.x0) * k) / 2
        self.oy = margin + (box_h - 2 * margin - (self.y1 - self.y0) * k) / 2

    def xy(self, lon, lat):
        x = self.ox + (lon * self.kx - self.x0) * self.k
        y = self.oy + (self.y1 - lat) * self.k
        return x, y


def ring_to_path(ring, proj, tol, min_pts=6, closed=True):
    pts = [proj.xy(lon, lat) for lon, lat in ring]
    pts = simplify(pts, tol)
    if len(pts) < min_pts:
        return None
    d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    return d + (" Z" if closed else "")


def build_map(features, box_w, box_h, width, tol_ratio=350, min_pts=6):
    """一组 feature → {"elements":[...], "size":[w,h]}，返回 (结果, Projector, 每feature笔画区间)。"""
    rings = []
    per_feat = []
    for ft in features:
        rs = outer_rings(ft["geometry"])
        per_feat.append(rs)
        rings.extend(r for r, _ in rs)
    proj = Projector(rings, box_w, box_h)
    tol = max(box_w, box_h) / tol_ratio
    elements = []
    spans = []
    for rs in per_feat:
        start = len(elements)
        got = 0
        for ring, closed in rs:
            d = ring_to_path(ring, proj, tol, min_pts, closed) or \
                ring_to_path(ring, proj, tol / 4, 3, closed)  # 细小目标（九段线、小岛）放宽精度
            if d:
                elements.append({"type": "path", "d": d, "width": width})
                got += 1
        if not got and rs:  # 小行政区：保底画出最大环（放宽精度）
            biggest, bc = max(rs, key=lambda rc: len(rc[0]))
            d = ring_to_path(biggest, proj, tol / 4, 3, bc) or \
                "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in
                                (proj.xy(lon, lat) for lon, lat in biggest[::max(1, len(biggest) // 24)])) + \
                (" Z" if bc else "")
            elements.append({"type": "path", "d": d, "width": width})
        spans.append([start, len(elements)])
    return {"elements": elements, "size": [box_w, box_h]}, proj, spans


def main():
    out = os.path.join(HERE, "..", "assets", "maps.json")
    china_only = "--china-only" in sys.argv
    world_only = "--world-only" in sys.argv
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    lib = {}
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            lib = json.load(f)

    if not world_only:
        china = fetch("china")
        feats = china["features"]
        # 全国图（含省界、九段线），900 宽
        m, proj, spans = build_map(feats, 900, 700, 4, min_pts=8)
        m["projection"] = projection_data(proj)
        SHORT = [("维吾尔自治区", ""), ("壮族自治区", ""), ("回族自治区", ""),
                 ("特别行政区", ""), ("自治区", ""), ("省", ""), ("市", "")]
        labels = []
        for ft in feats:
            p = ft["properties"]
            name = p.get("name", "")
            c = p.get("centroid") or p.get("center")
            if not name or not c:
                continue
            # 投影后太小的（京津沪港澳）不打标签，避免在东部堆成一团
            rs = outer_rings(ft["geometry"])
            if rs:
                pts2 = [proj.xy(lo, la) for ring, _ in rs for lo, la in ring]
                xs = [q[0] for q in pts2]; ys = [q[1] for q in pts2]
                if max(max(xs) - min(xs), max(ys) - min(ys)) < 50:
                    continue
            for suf, rep in SHORT:
                name = name.replace(suf, rep)
            x, y = proj.xy(c[0], c[1])
            labels.append({"type": "text", "text": name, "at": [round(x - 13 * len(name) / 2, 1), round(y - 11, 1)], "size": 22})
        m["labels"] = labels
        # 每个省级单位在 elements 里的笔画区间，标橙高亮用
        m["groups"] = {ft["properties"].get("name") or "九段线": spans[i]
                       for i, ft in enumerate(feats)}
        lib["中国地图"] = m
        # 各省单独成图，400 宽
        for ft in feats:
            name = ft["properties"].get("name", "")
            if not name:
                continue
            pm, _, _ = build_map([ft], 400, 400, 5)
            lib[f"省:{name}"] = pm
        print(f"中国地图 OK：{len(m['elements'])} 笔，{len(labels)} 个省名标签；{len(feats)} 个省级单位已单独入库")

    if not china_only:
        world = fetch("world")
        feats = world["features"]
        m, proj, spans = build_map(feats, 1100, 620, 2, tol_ratio=400, min_pts=5)
        m["projection"] = projection_data(proj)
        labels = []
        for name, (lon, lat) in {**CONTINENT_LABELS, **OCEAN_LABELS}.items():
            x, y = proj.xy(lon, lat)
            if -20 <= x <= m["size"][0] + 20 and -10 <= y <= m["size"][1] + 20:
                labels.append({"type": "text", "text": name, "at": [round(x - 12 * len(name) / 2, 1), round(y - 10, 1)], "size": 20})
        m["labels"] = labels
        # 每个国家在 elements 里的笔画区间，标橙高亮用
        m["groups"] = {(ft["properties"].get("NAME") or ft["properties"].get("SOVEREIGNT") or f"#{i}"): spans[i]
                       for i, ft in enumerate(feats)}
        lib["世界地图"] = m

        pacific_feats = [pacific_feature(ft) for ft in feats]
        pm, pproj, pspans = build_map(pacific_feats, 1100, 620, 2, tol_ratio=400, min_pts=5)
        pm["projection"] = projection_data(pproj)
        pm["longitude_range"] = [0, 360]
        pacific_labels = {"亚洲": (105, 45), "北美洲": (245, 46), "南美洲": (285, -18),
                          "大洋洲": (135, -27), "太平洋": (190, -5)}
        pm["labels"] = []
        for name, (lon, lat) in pacific_labels.items():
            x, y = pproj.xy(lon, lat)
            pm["labels"].append({"type": "text", "text": name,
                                 "at": [round(x - 12 * len(name) / 2, 1), round(y - 10, 1)], "size": 20})
        pm["groups"] = {(ft["properties"].get("NAME") or ft["properties"].get("SOVEREIGNT") or f"#{i}"): pspans[i]
                        for i, ft in enumerate(feats)}
        lib["太平洋中心世界地图"] = pm

        # 大洲单独成图
        conts = {}
        for ft in feats:
            c = ft["properties"].get("CONTINENT")
            if c:
                conts.setdefault(c, []).append(ft)
        CN = {"Asia": "亚洲", "Europe": "欧洲", "Africa": "非洲", "North America": "北美洲",
              "South America": "南美洲", "Oceania": "大洋洲", "Antarctica": "南极洲", "Seven seas (open ocean)": "大洋"}
        for c, fs in conts.items():
            cn = CN.get(c, c)
            cm, _, _ = build_map(fs, 500, 400, 3, tol_ratio=350, min_pts=5)
            lib[f"洲:{cn}"] = cm
        print(f"世界地图 OK：{len(m['elements'])} 笔，{len(labels)} 个洲/洋标签；太平洋中心图 {len(pm['elements'])} 笔；{len(conts)} 个大洲已单独入库")

    with open(out, "w", encoding="utf-8") as f:
        json.dump(lib, f, ensure_ascii=False, indent=1)
    print(f"已写入 {out}（{os.path.getsize(out) // 1024} KB，{len(lib)} 张图）")


if __name__ == "__main__":
    main()
