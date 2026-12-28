"""把绘图指令写成 SVG 文件（零依赖，浏览器/Word/Illustrator 都能打开）"""

from typing import Iterable
from xml.sax.saxutils import escape
from .layout import Prims


def to_svg(prims: Prims, background: str = "#ffffff") -> str:
    width = int(round(prims.width))
    height = int(round(prims.height))
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" version="1.1">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{background}"/>',
    ]
    for item in prims.items:
        kind = item["t"]
        if kind == "text":
            anchor = item["anchor"]
            extra = ' font-style="italic"' if False else ""
            out.append(
                f'<text x="{item["x"]:.1f}" y="{item["y"]:.1f}" '
                f'font-family="{item["font"]}" font-size="{item["size"]}" '
                f'font-weight="{item["weight"]}" fill="{item["fill"]}" '
                f'text-anchor="{anchor}" xml:space="preserve"{extra}>{escape(item["s"])}</text>'
            )
        elif kind == "line":
            out.append(
                f'<line x1="{item["x1"]:.1f}" y1="{item["y1"]:.1f}" '
                f'x2="{item["x2"]:.1f}" y2="{item["y2"]:.1f}" '
                f'stroke="{item["fill"]}" stroke-width="{item["w"]}" stroke-linecap="round"/>'
            )
        elif kind == "circle":
            out.append(f'<circle cx="{item["cx"]:.1f}" cy="{item["cy"]:.1f}" '
                       f'r="{item["r"]}" fill="{item["fill"]}"/>')
        elif kind == "path":
            out.append(f'<path d="{item["d"]}" fill="none" stroke="{item["fill"]}" '
                       f'stroke-width="{item["w"]}"/>')
    out.append("</svg>")
    return "\n".join(out)


def write_svg(prims: Prims, path: str, background: str = "#ffffff") -> str:
    text = to_svg(prims, background)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path
