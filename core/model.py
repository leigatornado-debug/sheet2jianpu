"""简谱生成器 —— 数据模型

约定：所有时间量都以「四分音符 = 1」为单位（quarter），
这样换算附点、连音、拍号时最省事。
"""

from dataclasses import dataclass, field
from typing import List, Optional

STEP_INDEX = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}
STEP_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
STEP_NAMES = ["C", "D", "E", "F", "G", "A", "B"]


@dataclass
class Pitch:
    """一个音高。step=音名，alter=变音（-1 降、+1 升），octave=科学音高八度（C4=中央C）。"""

    step: str
    alter: int = 0
    octave: int = 4

    @property
    def midi(self) -> int:
        return (self.octave + 1) * 12 + STEP_SEMITONE[self.step] + self.alter

    def diatonic_index(self) -> int:
        """按音名计数（忽略升降），用于算简谱的八度点。"""
        return self.octave * 7 + STEP_INDEX[self.step]

    def __str__(self) -> str:
        acc = "#" * self.alter if self.alter > 0 else "b" * (-self.alter)
        return f"{self.step}{acc}{self.octave}"


@dataclass
class Note:
    """一个音符（可以是和弦、可以是休止）。"""

    start: float                      # 相对乐曲开头的起点（quarter）
    duration: float                   # 时值（quarter）
    pitches: List[Pitch] = field(default_factory=list)   # 空列表表示休止符
    type_name: str = "quarter"        # whole/half/quarter/eighth/16th/32nd/64th
    dots: int = 0                     # 附点个数
    tie_start: bool = False
    tie_stop: bool = False
    tuplet: Optional[int] = None      # 3 表示三连音
    lyric: str = ""
    measure: int = 0
    voice: str = "1"

    @property
    def is_rest(self) -> bool:
        return not self.pitches

    @property
    def end(self) -> float:
        return self.start + self.duration


@dataclass
class Measure:
    number: int
    start: float
    length: float                     # 该小节应有的长度（quarter）
    notes: List[Note] = field(default_factory=list)
    barline: str = "single"           # single / double / final


@dataclass
class Part:
    name: str
    measures: List[Measure] = field(default_factory=list)


@dataclass
class Score:
    title: str = ""
    composer: str = ""
    key_fifths: int = 0               # 调号：正数升号、负数降号
    key_mode: str = "major"
    beats: int = 4
    beat_type: int = 4
    tempo: Optional[int] = None
    parts: List[Part] = field(default_factory=list)

    @property
    def measure_length(self) -> float:
        """一小节的长度（quarter）。6/8 就是 3 个 quarter。"""
        return self.beats * 4.0 / self.beat_type

    def all_notes(self):
        for part in self.parts:
            for measure in part.measures:
                for note in measure.notes:
                    yield note
