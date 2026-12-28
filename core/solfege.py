"""五线谱音高 -> 简谱「数字 + 升降号 + 八度点」的映射

核心思路：
1. 调号（fifths）决定 1 = 哪个音；
2. 音名在调内音阶里的级数决定写成几（1~7）；
3. 与调号自带升降比较，差出来的才是要显示的升降记号；
4. 与基准八度比较，多出来/少出来的八度就是数字上下的点。
"""

from typing import Dict, List, Tuple

from .model import Pitch, Score, STEP_NAMES

# 升号出现顺序 F C G D A E B；降号反之
SHARP_ORDER = ["F", "C", "G", "D", "A", "E", "B"]
FLAT_ORDER = ["B", "E", "A", "D", "G", "C", "F"]

# 各调号对应的大调主音（简谱以关系大调记 1）
MAJOR_BY_FIFTHS = {
    0: ("C", 0),
    1: ("G", 0), 2: ("D", 0), 3: ("A", 0), 4: ("E", 0), 5: ("B", 0),
    6: ("F", 1), 7: ("C", 1),
    -1: ("F", 0), -2: ("B", -1), -3: ("E", -1), -4: ("A", -1),
    -5: ("D", -1), -6: ("G", -1), -7: ("C", -1),
}


def key_alters(fifths: int) -> Dict[str, int]:
    """调号给每个音名带来的固定升降。"""
    alters = {s: 0 for s in STEP_NAMES}
    if fifths > 0:
        for letter in SHARP_ORDER[: min(fifths, 7)]:
            alters[letter] = 1
    elif fifths < 0:
        for letter in FLAT_ORDER[: min(-fifths, 7)]:
            alters[letter] = -1
    return alters


def key_name(fifths: int, mode: str = "major") -> str:
    """返回简谱抬头「1 = X」里的 X。

    小调不必特殊处理：调号相同，其关系大调的主音就是「1」，
    这正是简谱记小调的通例（A 小调写成 1=C，主音落在 6）。
    """
    letter, alter = MAJOR_BY_FIFTHS.get(fifths, ("C", 0))
    suffix = "" if alter == 0 else ("♯" if alter > 0 else "♭")
    return f"{letter}{suffix}"


class Solfege:
    """把整首曲子的音高转成简谱记号。"""

    def __init__(self, score: Score, prefer_octave: int = 4):
        self.fifths = score.key_fifths
        self.alters = key_alters(self.fifths)
        letter, alter = MAJOR_BY_FIFTHS.get(self.fifths, ("C", 0))
        self.tonic_letter = letter
        self.tonic_alter = alter
        self.tonic_idx = STEP_NAMES.index(letter)
        self.tonic_octave = prefer_octave
        self.label = self._label()

    # ---------- 对外接口 ----------
    def fit_octave(self, pitches: List[Pitch]) -> None:
        """挑一个让八度点最少的基准八度，避免满页都是点。"""
        if not pitches:
            return
        best = None
        for octave in range(1, 7):
            base = octave * 7 + self.tonic_idx
            cost = 0
            for p in pitches:
                cost += abs((p.diatonic_index() - base) // 7)
            if best is None or cost < best[0]:
                best = (cost, octave)
        self.tonic_octave = best[1]
        self.label = self._label()

    def convert(self, pitch: Pitch) -> Tuple[int, str, int]:
        """返回 (级数 1~7, 升降记号字符串, 八度点数)。点数正数在上、负数在下。"""
        diff = pitch.diatonic_index() - (self.tonic_octave * 7 + self.tonic_idx)
        degree = diff % 7 + 1
        octave_shift = diff // 7

        expected = self.alters.get(pitch.step, 0)
        delta = pitch.alter - expected
        if delta == 0:
            acc = ""
        elif pitch.alter == 0:
            acc = "♮"                      # 调号里要升/降，这里还原
        elif delta > 0:
            acc = "♯" * delta
        else:
            acc = "♭" * (-delta)
        return degree, acc, octave_shift

    # ---------- 内部 ----------
    def _label(self) -> str:
        name = self.tonic_letter
        if self.tonic_alter > 0:
            name += "♯"
        elif self.tonic_alter < 0:
            name += "♭"
        return name
