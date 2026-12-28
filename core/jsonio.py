"""简谱文档（JSON）与内部对象之间的转换。

文档结构（前端编辑的就是它）：
{
  "title": "...", "composer": "...",
  "key_fifths": 0, "beats": 4, "beat_type": 4, "tempo": 96,
  "measures": [
    {"notes": [
       {"rest": false,
        "pitches": [{"degree": 1, "acc": "", "octave": 0}],
        "type": "quarter", "dots": 0, "tie_start": false, "lyric": ""}
    ]}
  ]
}
"""

from typing import Any, Dict, List

from .model import Note, Pitch, Score
from .solfege import Solfege

TYPE_NAMES = {"whole", "half", "quarter", "eighth", "16th", "32nd", "64th"}


# --------------------------------------------------------------------------- #
# 识别结果（Score）-> 简谱文档
# --------------------------------------------------------------------------- #
def score_to_doc(score: Score, solfege: Solfege) -> Dict[str, Any]:
    doc: Dict[str, Any] = {
        "title": score.title,
        "composer": score.composer,
        "key_fifths": score.key_fifths,
        "beats": score.beats,
        "beat_type": score.beat_type,
        "tempo": score.tempo,
        "measures": [],
    }
    for part in score.parts:
        for measure in part.measures:
            notes_out: List[Dict[str, Any]] = []
            for note in measure.notes:
                item: Dict[str, Any] = {
                    "rest": note.is_rest,
                    "pitches": [],
                    "type": note.type_name if note.type_name in TYPE_NAMES else "quarter",
                    "dots": note.dots,
                    "tie_start": note.tie_start,
                    "lyric": note.lyric,
                }
                if not note.is_rest:
                    for pitch in sorted(note.pitches, key=lambda p: p.midi):
                        degree, acc, octave = solfege.convert(pitch)
                        item["pitches"].append(
                            {"degree": degree, "acc": acc, "octave": octave})
                notes_out.append(item)
            doc["measures"].append({"notes": notes_out})
        break  # 图片识谱只取第一条声部，其余声部可在界面里手动加
    return doc


# --------------------------------------------------------------------------- #
# 简谱文档 -> Score（用于复用旧的渲染/导出逻辑）
# --------------------------------------------------------------------------- #
def doc_to_score(doc: Dict[str, Any]) -> Score:
    score = Score(
        title=doc.get("title", ""),
        composer=doc.get("composer", ""),
        key_fifths=int(doc.get("key_fifths", 0)),
        beats=int(doc.get("beats", 4)),
        beat_type=int(doc.get("beat_type", 4)),
        tempo=doc.get("tempo"),
    )
    from .model import Part, Measure

    part = Part(name="旋律")
    cursor = 0.0
    measure_len = score.measure_length
    for index, measure_doc in enumerate(doc.get("measures", [])):
        measure = Measure(number=index + 1, start=cursor, length=measure_len)
        pos = 0.0
        for note_doc in measure_doc.get("notes", []):
            type_name = note_doc.get("type", "quarter")
            duration = _type_duration(type_name, note_doc.get("dots", 0))
            note = Note(
                start=cursor + pos,
                duration=duration,
                type_name=type_name,
                dots=int(note_doc.get("dots", 0)),
                tie_start=bool(note_doc.get("tie_start", False)),
                lyric=note_doc.get("lyric", ""),
            )
            if note_doc.get("rest"):
                note.pitches = []
            else:
                note.pitches = [
                    Pitch(step="C", alter=0, octave=4)  # 占位，渲染时只用简谱字段
                    for _p in note_doc.get("pitches", [])
                ]
            measure.notes.append(note)
            pos += duration
        part.measures.append(measure)
        cursor += measure_len
    score.parts.append(part)
    return score


def _type_duration(type_name: str, dots: int) -> float:
    base = {"whole": 4.0, "half": 2.0, "quarter": 1.0, "eighth": 0.5,
            "16th": 0.25, "32nd": 0.125, "64th": 0.0625}.get(type_name, 1.0)
    duration = base
    for i in range(int(dots)):
        duration += base / (2 ** (i + 1))
    return duration


# --------------------------------------------------------------------------- #
# 简谱文档 -> MusicXML（导出用）
# --------------------------------------------------------------------------- #
def doc_to_musicxml(doc: Dict[str, Any]) -> str:
    fifths = int(doc.get("key_fifths", 0))
    solfege = Solfege(Score(key_fifths=fifths))
    divisions = 4

    parts_xml = []
    cursor = 0  # divisions
    for m_index, measure_doc in enumerate(doc.get("measures", [])):
        head = ""
        if m_index == 0:
            head = (
                "<attributes>"
                f"<divisions>{divisions}</divisions>"
                f"<key><fifths>{fifths}</fifths><mode>major</mode></key>"
                f"<time><beats>{doc.get('beats', 4)}</beats>"
                f"<beat-type>{doc.get('beat_type', 4)}</beat-type></time>"
                "<clef><sign>G</sign><line>2</line></clef>"
                "</attributes>"
            )
        body = []
        for note_doc in measure_doc.get("notes", []):
            type_name = note_doc.get("type", "quarter")
            dur_div = int(round(_type_duration(type_name, note_doc.get("dots", 0)) * divisions))
            dots_xml = "<dot/>" * int(note_doc.get("dots", 0))
            tie_xml = '<tie type="start"/>' if note_doc.get("tie_start") else ""
            if note_doc.get("rest"):
                body.append(
                    f"<note><rest/><duration>{dur_div}</duration>"
                    f"<type>{type_name}</type>{dots_xml}</note>")
                continue
            for pitch_doc in note_doc.get("pitches", []):
                step, alter, octave = _degree_to_pitch(
                    pitch_doc["degree"], pitch_doc["octave"], pitch_doc.get("acc", ""),
                    solfege)
                alter_xml = f"<alter>{alter}</alter>" if alter else ""
                body.append(
                    f"<note><pitch><step>{step}</step>{alter_xml}"
                    f"<octave>{octave}</octave></pitch>"
                    f"<duration>{dur_div}</duration><type>{type_name}</type>"
                    f"{dots_xml}{tie_xml}</note>")
        parts_xml.append(f'<measure number="{m_index + 1}">{head}{"".join(body)}</measure>')

    title_xml = f"<work><work-title>{doc.get('title', '')}</work-title></work>"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<score-partwise version="3.1">'
        f"{title_xml}"
        "<part-list><score-part id=\"P1\"><part-name>旋律</part-name></score-part></part-list>"
        '<part id="P1">' + "".join(parts_xml) + "</part></score-partwise>"
    )


def _degree_to_pitch(degree: int, octave_shift: int, acc: str, solfege: Solfege):
    """把简谱数字还原成五线谱音名。"""
    from .model import STEP_NAMES
    letter_idx = (solfege.tonic_idx + degree - 1) % 7
    carry = (solfege.tonic_idx + degree - 1) // 7
    letter = STEP_NAMES[letter_idx]
    key_alter = solfege.alters.get(letter, 0)
    extra = acc.count("♯") - acc.count("♭") - (1 if "♮" in acc else 0)
    alter = key_alter + extra
    if "♮" in acc:
        alter = 0
    octave = solfege.tonic_octave + octave_shift + carry
    return letter, alter, octave
