import json
import math
import os
import re
import sys
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS_DIR = os.path.join(os.path.dirname(HERE), "svgparts")

COLORS = {
    "red": "#d92b2b",
    "black": "#1c1c1c",
    "yellow": "#f2c200",
    "orange": "#f08c00",
    "brown": "#8a5a2b",
    "blue": "#2f7de1",
    "green": "#2e9e55",
    "white": "#f6f6f6",
    "grey": "#8d8d8d",
    "purple": "#8a56c2",
}
BENCH = "#e9e5de"
CASING = "#2a2622"
CORNER = 7.0


def load_part(name):
    with open(os.path.join(PARTS_DIR, name + ".json")) as handle:
        meta = json.load(handle)
    with open(os.path.join(PARTS_DIR, name + ".svg")) as handle:
        text = handle.read()
    text = re.sub(r"<\?xml.*?\?>", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    inner = re.sub(r"^\s*<svg[^>]*>", "", text.strip(), count=1, flags=re.S)
    inner = re.sub(r"</svg>\s*$", "", inner)
    return meta, inner


def prefix_ids(inner, prefix):
    ids = set(re.findall(r'\bid="([^"]+)"', inner))
    for name in sorted(ids, key=len, reverse=True):
        fresh = prefix + name
        inner = inner.replace('id="%s"' % name, 'id="%s"' % fresh)
        inner = inner.replace("url(#%s)" % name, "url(#%s)" % fresh)
        inner = inner.replace('href="#%s"' % name, 'href="#%s"' % fresh)
    return inner


class Placed:
    def __init__(self, spec, card_id):
        self.ref = spec["ref"]
        self.name = spec["part"]
        self.x = float(spec["x"])
        self.y = float(spec["y"])
        self.scale = float(spec.get("scale", 1.0))
        self.rot = int(spec.get("rot", 0)) % 360
        if self.rot not in (0, 90, 180, 270):
            raise SystemExit("part %s: rot must be 0, 90, 180 or 270" % self.ref)
        self.meta, inner = load_part(self.name)
        self.inner = prefix_ids(inner, "%s-%s-" % (card_id, self.ref))
        self.w = float(self.meta["w"])
        self.h = float(self.meta["h"])

    def size(self):
        if self.rot in (90, 270):
            return self.h * self.scale, self.w * self.scale
        return self.w * self.scale, self.h * self.scale

    def box(self):
        width, height = self.size()
        return self.x, self.y, self.x + width, self.y + height

    def point(self, px, py):
        s = self.scale
        if self.rot == 0:
            return self.x + px * s, self.y + py * s
        if self.rot == 90:
            return self.x + (self.h - py) * s, self.y + px * s
        if self.rot == 180:
            return self.x + (self.w - px) * s, self.y + (self.h - py) * s
        return self.x + py * s, self.y + (self.w - px) * s

    def pin(self, name):
        if name not in self.meta["pins"]:
            raise SystemExit("part %s (%s) has no pin %s; pins: %s" % (
                self.ref, self.name, name, ", ".join(sorted(self.meta["pins"]))))
        px, py = self.meta["pins"][name]
        return self.point(px, py)

    def centre(self):
        x0, y0, x1, y1 = self.box()
        return (x0 + x1) / 2, (y0 + y1) / 2

    def svg(self):
        s = self.scale
        if self.rot == 0:
            transform = "translate(%.2f %.2f) scale(%.4f)" % (self.x, self.y, s)
        elif self.rot == 90:
            transform = "translate(%.2f %.2f) rotate(90) scale(%.4f)" % (self.x + self.h * s, self.y, s)
        elif self.rot == 180:
            transform = "translate(%.2f %.2f) rotate(180) scale(%.4f)" % (
                self.x + self.w * s, self.y + self.h * s, s)
        else:
            transform = "translate(%.2f %.2f) rotate(270) scale(%.4f)" % (self.x, self.y + self.w * s, s)
        return '<g transform="%s">%s</g>' % (transform, self.inner)


def resolve(anchor, placed):
    if isinstance(anchor, (list, tuple)):
        return float(anchor[0]), float(anchor[1])
    if "." in anchor:
        ref, pin = anchor.split(".", 1)
        if ref not in placed:
            raise SystemExit("unknown part ref %s in %s" % (ref, anchor))
        return placed[ref].pin(pin)
    if anchor not in placed:
        raise SystemExit("unknown part ref %s" % anchor)
    return placed[anchor].centre()


def rounded_path(points):
    if len(points) < 2:
        return ""
    parts = ["M%.1f %.1f" % points[0]]
    for index in range(1, len(points) - 1):
        before, corner, after = points[index - 1], points[index], points[index + 1]
        into = math.hypot(corner[0] - before[0], corner[1] - before[1])
        out = math.hypot(after[0] - corner[0], after[1] - corner[1])
        radius = min(CORNER, into / 2, out / 2)
        if radius < 0.5:
            parts.append("L%.1f %.1f" % corner)
            continue
        start = (corner[0] - (corner[0] - before[0]) / into * radius,
                 corner[1] - (corner[1] - before[1]) / into * radius)
        end = (corner[0] + (after[0] - corner[0]) / out * radius,
               corner[1] + (after[1] - corner[1]) / out * radius)
        parts.append("L%.1f %.1f Q%.1f %.1f %.1f %.1f" % (start[0], start[1], corner[0], corner[1], end[0], end[1]))
    parts.append("L%.1f %.1f" % points[-1])
    return " ".join(parts)


def segments_of(points):
    return [(points[i], points[i + 1]) for i in range(len(points) - 1)]


def crossing(first, second):
    (ax, ay), (bx, by) = first
    (cx, cy), (dx, dy) = second
    denominator = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
    if abs(denominator) < 1e-9:
        return None
    t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / denominator
    u = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / denominator
    if 0.02 < t < 0.98 and 0.02 < u < 0.98:
        return ax + t * (bx - ax), ay + t * (by - ay)
    return None


def text_width(text, size):
    return len(text) * size * 0.6 + 10


def compose(layout):
    card_id = layout["id"]
    width = float(layout["width"])
    height = float(layout["height"])
    warnings = []
    placed = {}
    for spec in layout.get("parts", []):
        if spec["ref"] in placed:
            raise SystemExit("duplicate part ref %s" % spec["ref"])
        placed[spec["ref"]] = Placed(spec, card_id)

    for ref, part in placed.items():
        x0, y0, x1, y1 = part.box()
        if x0 < 0 or y0 < 0 or x1 > width or y1 > height:
            warnings.append("part %s lies outside the canvas" % ref)
    refs = list(placed)
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            a, b = placed[refs[i]].box(), placed[refs[j]].box()
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                warnings.append("parts %s and %s overlap" % (refs[i], refs[j]))

    out = []
    out.append('<svg class="dia" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %g %g" role="img" aria-label="%s">' % (
        width, height, escape(layout.get("describe", ""), quote=True)))
    out.append('<rect x="0" y="0" width="%g" height="%g" rx="8" fill="%s"/>' % (width, height, BENCH))
    for part in placed.values():
        out.append(part.svg())

    wire_paths = []
    for index, wire in enumerate(layout.get("wires", [])):
        color = wire.get("color", "black")
        if color not in COLORS:
            raise SystemExit("wire %d: unknown color %s; choose from %s" % (index, color, ", ".join(sorted(COLORS))))
        points = [resolve(wire["from"], placed)]
        points += [(float(x), float(y)) for x, y in wire.get("via", [])]
        points.append(resolve(wire["to"], placed))
        for point in points:
            if not (0 <= point[0] <= width and 0 <= point[1] <= height):
                warnings.append("wire %d (%s to %s) leaves the canvas" % (index, wire["from"], wire["to"]))
                break
        wire_paths.append((index, wire, points))
        path = rounded_path(points)
        dash = ' stroke-dasharray="7 5"' if wire.get("existing") else ""
        out.append('<path d="%s" fill="none" stroke="%s" stroke-width="5.2" stroke-linecap="round" stroke-linejoin="round"%s/>' % (
            path, CASING, dash))
        out.append('<path d="%s" fill="none" stroke="%s" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"%s/>' % (
            path, COLORS[color], dash))
        for end in (points[0], points[-1]):
            out.append('<circle cx="%.1f" cy="%.1f" r="3.4" fill="%s" stroke="%s" stroke-width="1.2"/>' % (
                end[0], end[1], COLORS[color], CASING))

    for junction in layout.get("junctions", []):
        x, y = resolve(junction, placed)
        out.append('<circle cx="%.1f" cy="%.1f" r="4.4" fill="%s" stroke="#ffffff" stroke-width="1.2"/>' % (x, y, CASING))

    for i in range(len(wire_paths)):
        for j in range(i + 1, len(wire_paths)):
            for first in segments_of(wire_paths[i][2]):
                for second in segments_of(wire_paths[j][2]):
                    hit = crossing(first, second)
                    if hit:
                        warnings.append("wires %d (%s to %s) and %d (%s to %s) cross at (%.0f, %.0f)" % (
                            wire_paths[i][0], wire_paths[i][1]["from"], wire_paths[i][1]["to"],
                            wire_paths[j][0], wire_paths[j][1]["from"], wire_paths[j][1]["to"], hit[0], hit[1]))

    tag_boxes = []
    for tag in layout.get("tags", []):
        ax, ay = resolve(tag["at"], placed)
        size = float(tag.get("size", 12))
        cx = ax + float(tag.get("dx", 0))
        cy = ay + float(tag.get("dy", 0))
        text = str(tag["text"])
        box_w = text_width(text, size)
        box_h = size + 8
        tone = tag.get("tone", "plain")
        fill = {"plain": "#ffffff", "warn": "#fff1c2", "muted": "#f1eee9"}.get(tone, "#ffffff")
        border = {"plain": CASING, "warn": "#b07a00", "muted": "#8d867d"}.get(tone, CASING)
        if abs(cx - ax) > 1 or abs(cy - ay) > 1:
            out.append('<path d="M%.1f %.1f L%.1f %.1f" stroke="%s" stroke-width="1.1" fill="none"/>' % (ax, ay, cx, cy, border))
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" stroke="%s" stroke-width="1.1"/>' % (
            cx - box_w / 2, cy - box_h / 2, box_w, box_h, box_h / 2, fill, border))
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-family="Menlo, Consolas, monospace" font-size="%g" font-weight="700" fill="#1c1a17">%s</text>' % (
            cx, cy + size * 0.36, size, escape(text)))
        box = (cx - box_w / 2, cy - box_h / 2, cx + box_w / 2, cy + box_h / 2)
        if box[0] < 0 or box[1] < 0 or box[2] > width or box[3] > height:
            warnings.append("tag '%s' lies outside the canvas" % text)
        for other_text, other in tag_boxes:
            if box[0] < other[2] and other[0] < box[2] and box[1] < other[3] and other[1] < box[3]:
                warnings.append("tags '%s' and '%s' overlap" % (text, other_text))
        tag_boxes.append((text, box))

    for label in layout.get("labels", []):
        size = float(label.get("size", 13))
        anchor = label.get("anchor", "start")
        fill = "#6d665d" if label.get("muted") else "#1c1a17"
        weight = "700" if label.get("bold") else "500"
        out.append('<text x="%g" y="%g" text-anchor="%s" font-family="Helvetica, Arial, sans-serif" font-size="%g" font-weight="%s" fill="%s">%s</text>' % (
            float(label["x"]), float(label["y"]), anchor, size, weight, fill, escape(str(label["text"]))))

    out.append("</svg>")
    return "\n".join(out), warnings


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: compose.py <layout.json> <out.svg> [preview.html]")
    with open(sys.argv[1]) as handle:
        layout = json.load(handle)
    svg, warnings = compose(layout)
    with open(sys.argv[2], "w") as handle:
        handle.write(svg)
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w") as handle:
            handle.write('<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#111">'
                         '<div style="max-width:700px;padding:10px">%s</div></body></html>' % svg)
    for warning in warnings:
        print("WARNING " + warning)
    print("OK %s: %d parts, %d wires, %d warnings" % (
        layout["id"], len(layout.get("parts", [])), len(layout.get("wires", [])), len(warnings)))


if __name__ == "__main__":
    main()
