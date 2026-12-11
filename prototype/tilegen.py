#!/usr/bin/env python3
"""tilegen - build a real-world 1:1 tile as glTF/GLB: terrain + OSM roads + signs.

Pure standard library (no numpy, no PIL). Data:
  - elevation: Terrarium PNG tiles (AWS/Mapzen open elevation), decoded in-process
  - roads/signs: OpenStreetMap via Overpass (ODbL 1.0, (c) OpenStreetMap contributors)

This is the reference implementation of the pipeline described in docs/03-viabilidade-mobile.md:
one function per stage (fetch -> decode -> project -> mesh -> export), so it can be ported to
Unity Jobs/Burst or to a Rust tile server without changing the data model.

Usage:
  python3 tilegen.py --lat 47.2692 --lon 11.4041 --size 2500 --out tile.glb
  python3 tilegen.py --lat -23.60 --lon -46.70 --size 3000 --z 14 --out sp.glb --svg sp.svg
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
import xml.etree.ElementTree as ET

R_EARTH = 6378137.0
DEM_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
OVERPASS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
UA = {"User-Agent": "tilegen/1.0 (real-world tile prototype; +https://github.com/DrukisMC/truckers-of-earth)"}

# highway class -> carriageway width in metres (override with the way's `width` tag)
ROAD_WIDTH = {
    "motorway": 11.0, "motorway_link": 6.0, "trunk": 10.0, "trunk_link": 6.0,
    "primary": 9.0, "primary_link": 5.5, "secondary": 8.0, "secondary_link": 5.0,
    "tertiary": 7.0, "tertiary_link": 4.5, "unclassified": 6.0, "residential": 5.5,
    "living_street": 5.0, "service": 4.0, "track": 3.0, "cycleway": 2.0, "footway": 2.0,
}
SKIP = {"pedestrian", "steps", "corridor", "platform", "construction", "proposed", "raceway"}
ROAD_CLASSES = set(ROAD_WIDTH) | SKIP
SIGN_TYPES = {"stop": (0.9, 0.9, (0.75, 0.05, 0.05)), "give_way": (0.75, 0.75, (0.9, 0.9, 0.9)),
              "traffic_signals": (0.35, 0.9, (0.1, 0.1, 0.1))}


# ---------------------------------------------------------------- HTTP / PNG

def http_get(url: str, timeout: int = 40, attempts: int = 3) -> bytes:
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # network flake: retry with backoff
            last = e
            time.sleep(0.8 * (i + 1))
    raise RuntimeError(f"GET failed: {url}: {last}")


def png_decode(data: bytes) -> tuple[int, int, bytes]:
    """Minimal PNG decoder: 8-bit RGB/RGBA, non-interlaced, all five filters."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, w, h, bitdepth, ctype = 8, bytearray(), 0, 0, 0, 0
    while pos < len(data):
        length, ctag = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctag == b"IHDR":
            w, h, bitdepth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", chunk)
            if bitdepth != 8 or ctype not in (2, 6) or inter != 0:
                raise ValueError(f"unsupported PNG: depth={bitdepth} color={ctype} interlace={inter}")
        elif ctag == b"IDAT":
            idat += chunk
        elif ctag == b"IEND":
            break
    bpp = 3 if ctype == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        elif f != 0:
            raise ValueError(f"bad PNG filter {f}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, bytes(out)


class Dem:
    """Terrarium DEM sampler. height = R*256 + G + B/256 - 32768 (metres)."""

    def __init__(self, zoom: int = 14):
        self.z = zoom
        self.n = 1 << zoom
        self.cache: dict[tuple[int, int], tuple[int, int, bytes]] = {}

    def _tile(self, tx: int, ty: int) -> tuple[int, int, bytes]:
        key = (tx, ty)
        if key not in self.cache:
            txw, tyw = tx % self.n, max(0, min(self.n - 1, ty))
            w, h, px = png_decode(http_get(DEM_URL.format(z=self.z, x=txw, y=tyw)))
            self.cache[key] = (w, h, px)
        return self.cache[key]

    def _pixel(self, gx: int, gy: int) -> float:
        tx, ty = gx // 256, gy // 256
        w, h, px = self._tile(tx, ty)
        px_x, px_y = gx % 256, gy % 256
        if px_x >= w or px_y >= h:
            return 0.0
        i = (px_y * w + px_x) * 3
        return px[i] * 256.0 + px[i + 1] + px[i + 2] / 256.0 - 32768.0

    def sample(self, lat: float, lon: float) -> float:
        lat = max(-85.0, min(85.0, lat))
        gx = ((lon + 180.0) / 360.0) * self.n * 256.0
        gy = ((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0) * self.n * 256.0
        x0, y0 = int(math.floor(gx)), int(math.floor(gy))
        fx, fy = gx - x0, gy - y0
        h00 = self._pixel(x0, y0)
        h10 = self._pixel(x0 + 1, y0)
        h01 = self._pixel(x0, y0 + 1)
        h11 = self._pixel(x0 + 1, y0 + 1)
        return (h00 * (1 - fx) * (1 - fy) + h10 * fx * (1 - fy) +
                h01 * (1 - fx) * fy + h11 * fx * fy)


# ---------------------------------------------------------------- projection

class LocalFrame:
    """Equirectangular local ENU frame around (lat0, lon0); good to ~10 km."""

    def __init__(self, lat0: float, lon0: float):
        self.lat0, self.lon0 = lat0, lon0
        self.mpd_lat = math.pi * R_EARTH / 180.0
        self.mpd_lon = self.mpd_lat * math.cos(math.radians(lat0))

    def to_xy(self, lat: float, lon: float) -> tuple[float, float]:
        return ((lon - self.lon0) * self.mpd_lon, (lat - self.lat0) * self.mpd_lat)

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        return (self.lat0 + y / self.mpd_lat, self.lon0 + x / self.mpd_lon)


# ---------------------------------------------------------------- OSM

def fetch_overpass(lat: float, lon: float, radius: int) -> dict:
    """Overpass query, normalised to {ways: [{tags, geometry}], signs: [...]}.

    Returns nothing usable when every mirror is down; caller falls back to the OSM map API.
    """
    q = (f"[out:json][timeout:60];("
         f'way(around:{radius},{lat},{lon})[highway];'
         f'node(around:{radius},{lat},{lon})[highway~"^(stop|give_way|traffic_signals)$"];'
         f");out geom;")
    body = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for host in OVERPASS:
        try:
            req = urllib.request.Request(host, data=body,
                                         headers={**UA, "Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(req, timeout=90) as r:
                doc = json.loads(r.read())
            if "elements" not in doc:
                raise ValueError(f"no elements in answer from {host}")
            ways, signs = [], []
            for e in doc["elements"]:
                tags = e.get("tags", {})
                if e.get("type") == "way" and tags.get("highway") in ROAD_CLASSES:
                    geom = [(g["lat"], g["lon"]) for g in e.get("geometry", [])]
                    if len(geom) >= 2:
                        ways.append({"id": e.get("id"), "tags": tags, "geometry": geom})
                elif e.get("type") == "node" and tags.get("highway") in SIGN_TYPES:
                    signs.append({"id": e.get("id"), "lat": e["lat"], "lon": e["lon"], "kind": tags["highway"]})
            return {"ways": ways, "signs": signs}
        except Exception as e:  # mirror down, banned, malformed: try the next one
            last = e
    raise RuntimeError(f"Overpass failed on every endpoint: {last}")


def _osm_xml_bbox(south: float, west: float, north: float, east: float) -> bytes:
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={west},{south},{east},{north}"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _parse_osm_xml(data: bytes) -> tuple[dict, list, list]:
    """Return (node coords, highway ways, highway-tagged nodes) from an OSM API map answer."""
    root = ET.fromstring(data)
    nodes: dict[str, tuple[float, float]] = {}
    ways, signs = [], []
    for el in root:
        tags = {t.get("k"): t.get("v") for t in el if t.tag == "tag"}
        if el.tag == "node":
            lat, lon = float(el.get("lat")), float(el.get("lon"))
            nodes[el.get("id")] = (lat, lon)
            if tags.get("highway") in SIGN_TYPES:
                signs.append({"id": el.get("id"), "lat": lat, "lon": lon, "kind": tags["highway"]})
        elif el.tag == "way" and tags.get("highway") in ROAD_CLASSES:
            refs = [n.get("ref") for n in el if n.tag == "nd"]
            geom = [nodes[r] for r in refs if r in nodes]
            if len(geom) >= 2:
                ways.append({"id": el.get("id"), "geometry": geom, "tags": tags})
    return nodes, ways, signs


def _fetch_map_area(south: float, west: float, north: float, east: float,
                    depth: int = 0) -> list[bytes]:
    """OSM map API caps at 50k elements and 0.25 deg^2; split the box when it refuses."""
    try:
        return [_osm_xml_bbox(south, west, north, east)]
    except urllib.error.HTTPError as e:
        if e.code != 400 or depth >= 3:
            raise
    mid_lat, mid_lon = (south + north) / 2, (west + east) / 2
    parts = []
    for s, n in ((south, mid_lat), (mid_lat, north)):
        for w, e in ((west, mid_lon), (mid_lon, east)):
            parts += _fetch_map_area(s, w, n, e, depth + 1)
    return parts


def fetch_osm(lat: float, lon: float, radius: int) -> dict:
    """Roads and signs around a point: Overpass first, OSM map API as the fallback."""
    try:
        return fetch_overpass(lat, lon, radius)
    except RuntimeError as primary:
        print(f"      overpass unavailable ({primary}); using api.openstreetmap.org", file=sys.stderr)
    half_lat = radius / 111_320.0
    half_lon = radius / (111_320.0 * max(0.05, math.cos(math.radians(lat))))
    south, west = lat - half_lat, lon - half_lon
    north, east = lat + half_lat, lon + half_lon
    ways, signs, seen_w, seen_s = [], [], set(), set()
    for chunk in _fetch_map_area(south, west, north, east):
        _nodes, w, s = _parse_osm_xml(chunk)
        for way in w:  # bbox subdivisions overlap at the seams: keep each way once
            if way["id"] not in seen_w:
                seen_w.add(way["id"])
                ways.append(way)
        for sign in s:
            if sign["id"] not in seen_s:
                seen_s.add(sign["id"])
                signs.append(sign)
    return {"ways": ways, "signs": signs}


def way_width(tags: dict) -> float:
    w = tags.get("width")
    if w:
        try:
            return max(1.5, min(30.0, float(str(w).split()[0].replace(",", "."))))
        except ValueError:
            pass
    lanes = tags.get("lanes")
    base = ROAD_WIDTH.get(tags.get("highway", ""), 5.0)
    if lanes:
        try:
            return max(3.0, float(lanes) * 3.25)
        except ValueError:
            pass
    return base


# ---------------------------------------------------------------- mesh build

class Mesh:
    def __init__(self, color: tuple[float, float, float]):
        self.pos: list[float] = []
        self.nrm: list[float] = []
        self.col: list[float] = []
        self.idx: list[int] = []
        self.color = color

    def vertex(self, x: float, y: float, z: float, n: tuple[float, float, float] = (0, 0, 1),
               c: tuple[float, float, float] | None = None) -> int:
        self.pos += [x, y, z]
        self.nrm += list(n)
        self.col += list(c or self.color)
        return len(self.pos) // 3 - 1

    def tri(self, a: int, b: int, c: int) -> None:
        ax, ay, az = self.pos[a * 3:a * 3 + 3]
        bx, by, bz = self.pos[b * 3:b * 3 + 3]
        cx, cy, cz = self.pos[c * 3:c * 3 + 3]
        nz = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if nz < 0:  # keep CCW seen from +Z
            b, c = c, b
        self.idx += [a, b, c]

    def count(self) -> int:
        return len(self.idx) // 3


def build_terrain(dem: Dem, frame: LocalFrame, size: float, n: int,
                  grass=(0.32, 0.42, 0.20), rock=(0.45, 0.42, 0.38), snow=(0.88, 0.90, 0.92)) -> Mesh:
    m = Mesh(grass)
    step = size / (n - 1)
    half = size / 2.0
    hs: list[float] = []
    for j in range(n):
        for i in range(n):
            lat, lon = frame.to_latlon(-half + i * step, -half + j * step)
            hs.append(dem.sample(lat, lon))
    for j in range(n):
        for i in range(n):
            k = j * n + i
            x = -half + i * step
            y = -half + j * step
            h = hs[k]
            hl = hs[k - 1] if i > 0 else h
            hr = hs[k + 1] if i < n - 1 else h
            hd = hs[k - n] if j > 0 else h
            hu = hs[k + n] if j < n - 1 else h
            nx, ny, nz = (hl - hr) / (2 * step), (hd - hu) / (2 * step), 1.0
            ln = math.sqrt(nx * nx + ny * ny + 1.0)
            slope = 1.0 - 1.0 / ln
            t = max(0.0, min(1.0, (slope - 0.25) * 3.0))
            col = tuple(grass[i2] * (1 - t) + rock[i2] * t for i2 in range(3))
            if h > 1600.0:  # snow line, very rough: fine for a prototype
                s = min(1.0, (h - 1600.0) / 400.0)
                col = tuple(col[i2] * (1 - s) + snow[i2] * s for i2 in range(3))
            m.vertex(x, y, h, (nx / ln, ny / ln, 1.0 / ln), col)
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            b = a + 1
            c = a + n
            d = c + 1
            m.tri(a, b, c)
            m.tri(b, d, c)
    return m


def ribbon(points: list[tuple[float, float, float]], width: float, m: Mesh,
           color: tuple[float, float, float], lift: float = 0.08) -> None:
    if len(points) < 2:
        return
    left: list[int] = []
    right: list[int] = []
    for i, (x, y, z) in enumerate(points):
        if i == 0:
            dx, dy = points[1][0] - x, points[1][1] - y
        elif i == len(points) - 1:
            dx, dy = x - points[-2][0], y - points[-2][1]
        else:
            dx, dy = points[i + 1][0] - points[i - 1][0], points[i + 1][1] - points[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        # miter: keep the ribbon edge continuous at bends
        if 0 < i < len(points) - 1:
            ax, ay = x - points[i - 1][0], y - points[i - 1][1]
            bx, by = points[i + 1][0] - x, points[i + 1][1] - y
            la, lb = math.hypot(ax, ay) or 1.0, math.hypot(bx, by) or 1.0
            mx, my = ax / la + bx / lb, ay / la + by / lb
            ml = math.hypot(mx, my) or 1.0
            dot = max(0.35, (nx * (-my / ml) + ny * (mx / ml)))
            scale = 1.0 / dot
        else:
            scale = 1.0
        off = width / 2.0 * min(scale, 2.5)
        lx, ly = x + nx * off, y + ny * off
        rx, ry = x - nx * off, y - ny * off
        zl = points[i][2]
        left.append(m.vertex(lx, ly, zl + lift, (0, 0, 1), color))
        right.append(m.vertex(rx, ry, zl + lift, (0, 0, 1), color))
    for i in range(len(points) - 1):
        a, b, c, d = left[i], right[i], left[i + 1], right[i + 1]
        m.tri(a, c, b)
        m.tri(b, c, d)


def box(m: Mesh, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float,
        color: tuple[float, float, float]) -> None:
    hx, hy = sx / 2, sy / 2
    v = []
    for dz in (0, sz):
        for dx, dy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)):
            v.append(m.vertex(cx + dx, cy + dy, cz + dz, (0, 0, 1), color))
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    for a, b, c, d in faces:
        m.tri(v[a], v[b], v[c])
        m.tri(v[a], v[c], v[d])


# ---------------------------------------------------------------- glTF

def glb(meshes: list[tuple[Mesh, str, tuple[float, float, float]]]) -> bytes:
    buf = bytearray()
    views: list[dict] = []
    accs: list[dict] = []

    def view(data: bytes, target: int | None = None) -> int:
        while len(buf) % 4:
            buf.append(0)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(data),
                      **({"target": target} if target else {})})
        buf.extend(data)
        return len(views) - 1

    def acc(view_idx: int, comp: int, typ: str, count: int,
            minv: list[float] | None = None, maxv: list[float] | None = None) -> int:
        a = {"bufferView": view_idx, "componentType": comp, "count": count, "type": typ}
        if minv is not None:
            a["min"], a["max"] = minv, maxv
        accs.append(a)
        return len(accs) - 1

    prims = []
    for mesh, _name, mat_color in meshes:
        if not mesh.idx:
            continue
        pos = view(struct.pack("<%df" % len(mesh.pos), *mesh.pos), 34962)
        nrm = view(struct.pack("<%df" % len(mesh.nrm), *mesh.nrm), 34962)
        col = view(struct.pack("<%df" % len(mesh.col), *mesh.col), 34962)
        idx = view(struct.pack("<%dI" % len(mesh.idx), *mesh.idx), 34963)
        xs, ys, zs = mesh.pos[0::3], mesh.pos[1::3], mesh.pos[2::3]
        a_pos = acc(pos, 5126, "VEC3", len(xs), [min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)])
        a_nrm = acc(nrm, 5126, "VEC3", len(mesh.nrm) // 3)
        a_col = acc(col, 5126, "VEC3", len(mesh.col) // 3)
        a_idx = acc(idx, 5125, "SCALAR", len(mesh.idx))
        prims.append({"attributes": {"POSITION": a_pos, "NORMAL": a_nrm, "COLOR_0": a_col},
                      "indices": a_idx, "material": len(prims), "mode": 4})

    while len(buf) % 4:
        buf.append(0)
    doc = {
        "asset": {"version": "2.0", "generator": "tilegen 1.0 (pure stdlib)"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "tile"}],
        "meshes": [{"primitives": prims}],
        "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [*mc, 1.0],
                                                "metallicFactor": 0.0, "roughnessFactor": 0.9},
                       "name": name, "doubleSided": False} for (_m, name, mc) in meshes],
        "bufferViews": views, "accessors": accs,
        "buffers": [{"byteLength": len(buf)}],
    }
    js = json.dumps(doc, separators=(",", ":")).encode()
    while len(js) % 4:
        js += b" "
    total = 12 + 8 + len(js) + 8 + len(buf)
    out = bytearray(struct.pack("<4sII", b"glTF", 2, total))
    out += struct.pack("<I4s", len(js), b"JSON") + js
    out += struct.pack("<I4s", len(buf), b"BIN\x00") + bytes(buf)
    return bytes(out)


# ---------------------------------------------------------------- SVG preview

def svg_preview(size: float, roads: list[tuple[list[tuple[float, float, float]], float]],
                signs: list[tuple[float, float, str]], path: str, place: str) -> None:
    px, half = 900, size / 2.0

    def sx(x: float) -> float:
        return (x + half) / size * px

    def sy(y: float) -> float:
        return px - (y + half) / size * px

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 {px} {px}">',
             '<rect width="100%" height="100%" fill="#141a12"/>',
             f'<text x="12" y="22" fill="#9fb08f" font-family="monospace" font-size="13">{place}</text>']
    for pts, width in roads:
        if len(pts) < 2:
            continue
        d = " ".join(("M" if i == 0 else "L") + f"{sx(x):.1f},{sy(y):.1f}" for i, (x, y, _z) in enumerate(pts))
        w = max(1.2, width / size * px * 0.6)
        parts.append(f'<path d="{d}" stroke="#3b3f45" stroke-width="{w:.1f}" fill="none" stroke-linecap="round"/>')
        parts.append(f'<path d="{d}" stroke="#c9cfd6" stroke-width="0.5" fill="none" stroke-dasharray="3 7"/>')
    for x, y, kind in signs:
        c = {"stop": "#d23b3b", "give_way": "#e8e8e8", "traffic_signals": "#f0c419"}.get(kind, "#7f8c8d")
        parts.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="2.6" fill="{c}"/>')
    parts.append(f'<text x="{px-12}" y="{px-12}" fill="#6b7a63" text-anchor="end" font-family="monospace" font-size="11">'
                 'data: OpenStreetMap (ODbL) + Terrarium DEM</text>')
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build a real-world 1:1 tile as GLB (terrain + roads + signs).")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--size", type=float, default=2000.0, help="tile edge in metres")
    ap.add_argument("--grid", type=int, default=129, help="terrain vertices per edge (129 = 16 m cells at 2 km)")
    ap.add_argument("--z", type=int, default=14, help="DEM zoom (14 = ~9.5 m/px at the equator)")
    ap.add_argument("--roads", choices=["on", "off"], default="on")
    ap.add_argument("--out", default="tile.glb")
    ap.add_argument("--svg", default="")
    args = ap.parse_args(argv)

    frame = LocalFrame(args.lat, args.lon)
    dem = Dem(args.z)
    t0 = time.time()
    print(f"[1/4] DEM z{args.z}: sampling {args.grid}x{args.grid} heights...", file=sys.stderr)
    terrain = build_terrain(dem, frame, args.size, args.grid)
    print(f"      terrain: {terrain.count()} tris ({time.time()-t0:.1f}s)", file=sys.stderr)

    roads_mesh = Mesh((0.16, 0.16, 0.17))
    signs_mesh = Mesh((0.9, 0.9, 0.9))
    svg_roads: list[tuple[list[tuple[float, float, float]], float]] = []
    svg_signs: list[tuple[float, float, str]] = []
    n_ways = n_signs = 0

    if args.roads == "on":
        t1 = time.time()
        print("[2/4] OSM: querying ways + sign nodes...", file=sys.stderr)
        try:
            osm = fetch_osm(args.lat, args.lon, int(args.size * 0.75))
            for w in osm["ways"]:
                tags = w["tags"]
                if tags.get("area") == "yes" or tags.get("tunnel") == "yes":
                    continue
                pts = w["geometry"]
                proj = [frame.to_xy(la, lo) for la, lo in pts]
                xyz = [(x, y, dem.sample(la, lo)) for (x, y), (la, lo) in zip(proj, pts)]
                width = way_width(tags)
                ribbon(xyz, width, roads_mesh, (0.16, 0.16, 0.17))
                svg_roads.append((xyz, width))
                n_ways += 1
            for s in osm["signs"]:
                kind = s["kind"]
                x, y = frame.to_xy(s["lat"], s["lon"])
                z = dem.sample(s["lat"], s["lon"])
                sx, sy_, color = SIGN_TYPES[kind]
                box(signs_mesh, x, y, z + 2.0, 0.07, 0.07, 2.0, (0.25, 0.25, 0.25))
                box(signs_mesh, x, y, z + 1.75, sx, 0.05, sy_, color)
                svg_signs.append((x, y, kind))
                n_signs += 1
            print(f"      {n_ways} ways, {n_signs} signs ({time.time()-t1:.1f}s)", file=sys.stderr)
        except Exception as e:  # terrain still ships if OSM is unreachable
            print(f"      OSM failed ({e}); exporting terrain only", file=sys.stderr)

    print("[3/4] packing GLB...", file=sys.stderr)
    data = glb([(terrain, "terrain", (0.32, 0.42, 0.20)),
                (roads_mesh, "roads", (0.16, 0.16, 0.17)),
                (signs_mesh, "signs", (1.0, 1.0, 1.0))])
    with open(args.out, "wb") as f:
        f.write(data)
    print(f"      {args.out}: {len(data)/1e6:.2f} MB", file=sys.stderr)

    if args.svg:
        svg_preview(args.size, svg_roads, svg_signs, args.svg, f"{args.lat:.5f}, {args.lon:.5f} - {args.size:.0f} m")
        print(f"      {args.svg}", file=sys.stderr)

    print("[4/4] done: " + json.dumps({"ways": n_ways, "signs": n_signs,
                                      "terrain_tris": terrain.count(),
                                      "road_tris": roads_mesh.count(),
                                      "sign_tris": signs_mesh.count()}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
