"""简谱排版：把音符流变成一组绘图指令（文字 / 线 / 点 / 曲线）。

简谱的书写规则（本模块实现的约定）：
  四分音符   1
  八分音符   1 下面一条短横线
  十六分    1 下面两条短横线
  二分音符   1 -        （一条延长线 = 一拍）
  全音符     1 - - -
  附点       数字右侧加一点，同时延长线照常累加
  八度       数字上方加点（高八度）；下方加点（低八度）
  休止符     0
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .model import Measure, Note, Score
from .solfege import Solfege

NUM_FONT = "'Times New Roman', 'Times', serif"
CN_FONT = "'Microsoft YaHei', 'PingFang SC', sans-serif"

SIZE_NUM = 30
SIZE_ACC = 23
SIZE_INFO = 21
SIZE_TITLE = 37
SIZE_SMALL = 13
SIZE_LYRIC = 17

DIGIT_W = 15.5
ACC_W = 15.0
DASH_W = 26.0
DOT_W = 10.0
GAP = 38.0

CHORD_STEP = 30.0
UNDER_Y = 7.0
UNDER_STEP = 6.0
DOT_ABOVE_Y = 26.0
DOT_STEP = 10.0
DOT_R = 2.5
MAX_STRETCH = 22.0

DASHES = {"breve": 7, "whole": 3, "half": 1, "quarter": 0, "eighth": 0,
          "16th": 0, "32nd": 0, "64th": 0}
UNDERS = {"eighth": 1, "16th": 2, "32nd": 3, "64th": 4}


# --------------------------------------------------------------------------- #
# 绘图指令容器
# --------------------------------------------------------------------------- #
class Prims:
    def __init__(self):
        self.items: List[dict] = []
        self.width = 0.0
        self.height = 0.0

    def text(self, x, y, s, size=SIZE_NUM, anchor="middle", font=NUM_FONT,
             weight="normal", fill="#111111"):
        if s == "" or s is None:
            return
        self.items.append({"t": "text", "x": x, "y": y, "s": str(s), "size": size,
                           "anchor": anchor, "font": font, "weight": weight, "fill": fill})

    def line(self, x1, y1, x2, y2, w=1.6, fill="#111111"):
        self.items.append({"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                           "w": w, "fill": fill})

    def circle(self, cx, cy, r=DOT_R, fill="#111111"):
        self.items.append({"t": "circle", "cx": cx, "cy": cy, "r": r, "fill": fill})

    def curve(self, x1, y1, x2, y2, lift, w=1.4, fill="#111111"):
        ctrl = ((x1 + x2) / 2.0, min(y1, y2) - lift * 2.0)
        d = f"M {x1:.1f} {y1:.1f} Q {ctrl[0]:.1f} {ctrl[1]:.1f} {x2:.1f} {y2:.1f}"
        self.items.append({"t": "path", "d": d, "w": w, "fill": fill})


# --------------------------------------------------------------------------- #
# 单个音符 -> 简谱单元
# --------------------------------------------------------------------------- #
@dataclass
class Cell:
    numbers: List[Tuple[int, str, int]] = field(default_factory=list)  # (级数, 升降号, 八度点)
    dashes: int = 0
    underlines: int = 0
    dotted: bool = False
    lyric: str = ""
    tie_start: bool = False
    tuplet: Optional[int] = None
    width: float = 0.0
    x: float = 0.0
    center_x: float = 0.0   # 数字中线（由绘制时写回，供连音线使用）
    top_y: float = 0.0

    @property
    def dots_above(self) -> int:
        return max([n[2] for n in self.numbers], default=0)

    @property
    def dots_below(self) -> int:
        return max([-n[2] for n in self.numbers if n[2] < 0], default=0)


def _lyric_width(text: str) -> float:
    total = 0.0
    for ch in text:
        total += 16.0 if ord(ch) > 127 else 9.0
    return total


def _make_cell(note: Note, solfege: Solfege) -> Cell:
    cell = Cell()
    if note.is_rest:
        cell.numbers = [(0, "", 0)]
    else:
        for pitch in sorted(note.pitches, key=lambda p: p.midi):
            degree, acc, shift = solfege.convert(pitch)
            cell.numbers.append((degree, acc, shift))
    cell.dashes = DASHES.get(note.type_name, 0)
    cell.underlines = UNDERS.get(note.type_name, 0)
    cell.dotted = note.dots > 0
    cell.lyric = note.lyric
    cell.tie_start = note.tie_start
    cell.tuplet = note.tuplet

    acc_len = max(len(n[1]) for n in cell.numbers)
    base = acc_len * ACC_W + DIGIT_W + 6 + cell.dashes * DASH_W
    if cell.dotted:
        base += DOT_W
    base += GAP
    cell.width = max(base, _lyric_width(cell.lyric) + 8)
    return cell


def _rest_cell(duration: float) -> Cell:
    cell = Cell(numbers=[(0, "", 0)])
    cell.dashes = max(0, int(round(duration)) - 1)
    cell.width = DIGIT_W + 6 + cell.dashes * DASH_W + GAP
    return cell


def build_cells(measure: Measure, solfege: Solfege, beat_unit: float = 1.0) -> List[Cell]:
    cells: List[Cell] = []
    notes = [n for n in measure.notes if n.duration > 0 or n.is_rest]
    notes.sort(key=lambda n: n.start)
    cursor = measure.start
    for note in notes:
        if note.start > cursor + 0.02:
            cells.append(_rest_cell(note.start - cursor))
        cells.append(_make_cell(note, solfege))
        cursor = max(cursor, note.start + note.duration)
    tail = measure.start + measure.length - cursor
    while tail > 0.02:
        step = min(beat_unit, tail)
        cells.append(_rest_cell(step))
        tail -= step
    return cells


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def render(score: Score, solfege: Solfege, page_width: float = 1240,
           show_lyrics: bool = True, measure_numbers: bool = True) -> Prims:
    prims = Prims()
    margin = 60.0
    usable = page_width - 2 * margin

    # ---------------- 抬头 ----------------
    y = 76.0 if score.title else 40.0
    if score.title:
        prims.text(page_width / 2, y, score.title, size=SIZE_TITLE, font=CN_FONT, weight="600")
        y += 18
    if score.composer:
        prims.text(page_width - margin, y + 10, score.composer, size=SIZE_LYRIC,
                   anchor="end", font=CN_FONT, fill="#5f5f5f")
    y += 40

    info_bits = [f"1 = {solfege.label}"]
    info_bits.append(f"{score.beats}/{score.beat_type}")
    if score.tempo:
        info_bits.append(f"♩ = {score.tempo}")
    prims.text(margin, y, "      ".join(info_bits), size=SIZE_INFO, anchor="start", font=NUM_FONT)
    y += 34

    content_top = y + 20

    for part_index, part in enumerate(score.parts):
        if len(score.parts) > 1:
            prims.text(margin, content_top - 8, part.name, size=SIZE_LYRIC,
                       anchor="start", font=CN_FONT, fill="#5f5f5f")

        prepared = []
        beat_unit = 4.0 / score.beat_type
        for measure in part.measures:
            cells = build_cells(measure, solfege, beat_unit)
            width = sum(c.width for c in cells) + 10
            prepared.append((measure, cells, width))

        prepared_view = [(measure.barline, cells, width) for (measure, cells, width) in prepared]
        y = _pack_and_draw(prims, prepared_view, usable, page_width, margin,
                           content_top, measure_numbers, show_lyrics)
        content_top = y + 26

    prims.width = page_width
    prims.height = max(320.0, y + 30)
    return prims


def _draw_cell(prims: Prims, cell: Cell, x: float, baseline: float, lyric_y: float,
               show_lyrics: bool) -> None:
    if not cell.numbers:
        return
    acc_len = max(len(n[1]) for n in cell.numbers)
    acc_w = acc_len * ACC_W
    num_cx = x + acc_w + DIGIT_W / 2

    # 叠起来的和弦数字（低音在下）+ 每个数字自己的升降号
    for index, (degree, acc, _shift) in enumerate(cell.numbers):
        ny = baseline - index * CHORD_STEP
        prims.text(num_cx, ny, str(degree), size=SIZE_NUM)
        if acc:
            acc_cx = num_cx - DIGIT_W / 2 - len(acc) * ACC_W / 2 - 4
            prims.text(acc_cx, ny - 2, acc, size=SIZE_ACC, anchor="middle")

    top_y = baseline - (len(cell.numbers) - 1) * CHORD_STEP
    cell.center_x = num_cx
    cell.top_y = top_y
    # 高八度点
    for k in range(cell.dots_above):
        prims.circle(num_cx, top_y - DOT_ABOVE_Y - k * DOT_STEP)
    # 低八度点：紧跟减时线下方，不能飘太远
    for k in range(cell.dots_below):
        prims.circle(num_cx, baseline + 13 + cell.underlines * UNDER_STEP + k * DOT_STEP)

    # 延长线
    dash_x = x + acc_w + DIGIT_W + 6
    for i in range(cell.dashes):
        y = baseline - 7
        prims.line(dash_x + i * DASH_W + 5, y, dash_x + i * DASH_W + 21, y, w=2.4)

    # 附点
    if cell.dotted:
        dot_x = dash_x + cell.dashes * DASH_W + 5
        prims.circle(dot_x, baseline - 7, r=2.6)

    # 减时线由 _draw_beams 统一画（连成一组更接近真实简谱）

    # 三连音标记
    if cell.tuplet:
        prims.text(num_cx, top_y - DOT_ABOVE_Y - cell.dots_above * DOT_STEP - 16,
                   str(cell.tuplet), size=SIZE_SMALL, fill="#666666")

    if show_lyrics and cell.lyric:
        prims.text(num_cx, lyric_y, cell.lyric, size=SIZE_LYRIC, font=CN_FONT, fill="#333333")


def _draw_beams(prims: Prims, cells: List[Cell], baseline: float) -> None:
    """把连续的八分/十六分音符的减时线连起来画。"""
    max_level = max((c.underlines for c in cells), default=0)
    if max_level == 0:
        return
    for level in range(1, max_level + 1):
        run: List[Cell] = []
        for cell in cells + [None]:
            joinable = (cell is not None and cell.underlines >= level
                        and cell.numbers and cell.numbers[0][0] != 0)
            if joinable:
                run.append(cell)
                continue
            if run:
                y = baseline + UNDER_Y + (level - 1) * UNDER_STEP
                prims.line(run[0].center_x - DIGIT_W / 2 - 1.5, y,
                           run[-1].center_x + DIGIT_W / 2 + 1.5, y, w=1.6)
                run = []


def _draw_barline(prims: Prims, x: float, top: float, bottom: float, style: str) -> None:
    if style in ("light-heavy", "heavy-heavy", "final"):
        prims.line(x - 6, top, x - 6, bottom, w=1.3)
        prims.line(x, top, x, bottom, w=3.4)
    elif style in ("light-light",):
        prims.line(x - 6, top, x - 6, bottom, w=1.3)
        prims.line(x, top, x, bottom, w=1.3)
    else:
        prims.line(x, top, x, bottom, w=1.4)


# --------------------------------------------------------------------------- #
# 以下为「简谱文档（JSON）」专用：前端编辑后的文档直接走这条渲染路径
# --------------------------------------------------------------------------- #
def _doc_cell(note_doc: dict) -> Cell:
    cell = Cell()
    if note_doc.get("rest"):
        cell.numbers = [(0, "", 0)]
    else:
        cell.numbers = [(int(p["degree"]), p.get("acc", ""), int(p.get("octave", 0)))
                        for p in note_doc.get("pitches", [])] or [(0, "", 0)]
    type_name = note_doc.get("type", "quarter")
    cell.dashes = DASHES.get(type_name, 0)
    cell.underlines = UNDERS.get(type_name, 0)
    cell.dotted = int(note_doc.get("dots", 0)) > 0
    cell.lyric = note_doc.get("lyric", "")
    cell.tie_start = bool(note_doc.get("tie_start", False))

    acc_len = max(len(n[1]) for n in cell.numbers)
    base = acc_len * ACC_W + DIGIT_W + 6 + cell.dashes * DASH_W
    if cell.dotted:
        base += DOT_W
    base += GAP
    cell.width = max(base, _lyric_width(cell.lyric) + 8)
    return cell


def render_doc(doc: dict, page_width: float = 1240, show_lyrics: bool = True,
               measure_numbers: bool = True) -> Prims:
    """前端文档 -> 绘图指令。"""
    prims = Prims()
    margin = 60.0
    usable = page_width - 2 * margin

    y = 76.0 if doc.get("title") else 40.0
    if doc.get("title"):
        prims.text(page_width / 2, y, doc["title"], size=SIZE_TITLE,
                   font=CN_FONT, weight="600")
        y += 18
    if doc.get("composer"):
        prims.text(page_width - margin, y + 10, doc["composer"], size=SIZE_LYRIC,
                   anchor="end", font=CN_FONT, fill="#5f5f5f")
    y += 40

    from .solfege import Solfege as _Solfege
    from .model import Score as _Score
    label = _Solfege(_Score(key_fifths=int(doc.get("key_fifths", 0)))).label
    info = [f"1 = {label}", f"{doc.get('beats', 4)}/{doc.get('beat_type', 4)}"]
    if doc.get("tempo"):
        info.append(f"♩ = {doc['tempo']}")
    prims.text(margin, y, "      ".join(info), size=SIZE_INFO, anchor="start", font=NUM_FONT)
    y += 34

    prepared = []
    measures = doc.get("measures", [])
    for index, measure_doc in enumerate(measures):
        cells = [_doc_cell(n) for n in measure_doc.get("notes", [])]
        barline = "final" if index == len(measures) - 1 else "single"
        prepared.append((barline, cells, sum(c.width for c in cells) + 10))

    end_y = _pack_and_draw(prims, prepared, usable, page_width, margin,
                           y + 20, measure_numbers, show_lyrics)
    prims.width = page_width
    prims.height = max(320.0, end_y + 30)
    return prims


def _pack_and_draw(prims: Prims, prepared: list, usable: float, page_width: float,
                   margin: float, start_y: float, measure_numbers: bool,
                   show_lyrics: bool) -> float:
    """折行、两端对齐、逐行绘制。返回最终 y。"""
    # 折行
    systems = []
    current = []
    used = 0.0
    for item in prepared:
        if current and used + item[2] > usable:
            systems.append(current)
            current, used = [], 0.0
        current.append(item)
        used += item[2]
    if current:
        systems.append(current)

    # 两端对齐（轻微拉伸）
    for system in systems:
        used_width = sum(item[2] for item in system)
        extra = usable - used_width
        if extra <= 0 or len(system) < 2:
            continue
        per_measure = extra / len(system)
        for _bar, cells, _width in system:
            if cells:
                add = min(per_measure / len(cells), MAX_STRETCH)
                for cell in cells:
                    cell.width += add

    y = start_y
    measure_counter = 0
    for system in systems:
        above = 0.0
        below = 0.0
        under_max = 0
        for _bar, cells, _width in system:
            for cell in cells:
                a = cell.dots_above * DOT_STEP + (len(cell.numbers) - 1) * CHORD_STEP
                b = cell.underlines * UNDER_STEP + cell.dots_below * DOT_STEP + 8
                above = max(above, a)
                below = max(below, b)
                under_max = max(under_max, cell.underlines)

        baseline = y + 22 + above + 24
        bar_top = baseline - 34 - above * 0.6
        bar_bottom = baseline + 12 + under_max * UNDER_STEP
        lyric_y = baseline + 46 + under_max * UNDER_STEP + (8 if below else 0)

        x = margin
        prims.line(x, bar_top, x, bar_bottom, w=2.0)
        carry: Optional[Cell] = None

        for barline, cells, _width in system:
            measure_counter += 1
            width = sum(c.width for c in cells) + 10
            if measure_numbers:
                prims.text(x + 3, y + 8, str(measure_counter), size=SIZE_SMALL,
                           anchor="start", font=NUM_FONT, fill="#9a9a9a")
            cx = x + 6
            for cell in cells:
                cell.x = cx
                _draw_cell(prims, cell, cx, baseline, lyric_y, show_lyrics)
                cx += cell.width

            _draw_beams(prims, cells, baseline)

            sequence = ([carry] if carry else []) + cells
            for a, b in zip(sequence, sequence[1:]):
                if a.tie_start and a.numbers and b.numbers:
                    top = (min(a.top_y, b.top_y) - DOT_ABOVE_Y
                           - max(a.dots_above, b.dots_above) * DOT_STEP - 2)
                    prims.curve(a.center_x, top, b.center_x, top, 8)
            if cells:
                carry = cells[-1] if cells[-1].tie_start else None

            x += width
            _draw_barline(prims, x, bar_top, bar_bottom, barline)

        y = baseline + 46 + under_max * UNDER_STEP + \
            (26 if show_lyrics else 12) + (18 if below else 0)
    return y
