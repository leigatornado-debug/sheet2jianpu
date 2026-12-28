"""读取 MusicXML（.musicxml / .xml / .mxl）"""

import io
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional

from .model import Measure, Note, Part, Pitch, Score


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _text(el, path: str) -> Optional[str]:
    node = el.find(path)
    if node is None or node.text is None:
        return None
    value = node.text.strip()
    return value or None


def _read_bytes(path: str) -> bytes:
    if path.lower().endswith(".mxl"):
        with zipfile.ZipFile(path) as archive:
            target = None
            if "META-INF/container.xml" in archive.namelist():
                container = ET.fromstring(archive.read("META-INF/container.xml"))
                for el in container.iter():
                    if _local(el.tag) == "rootfile" and el.get("full-path"):
                        target = el.get("full-path")
                        break
            if target is None:
                for name in archive.namelist():
                    low = name.lower()
                    if low.endswith((".xml", ".musicxml")) and not low.startswith("meta-inf"):
                        target = name
                        break
            if target is None:
                raise ValueError("压缩包里找不到 MusicXML 文件")
            return archive.read(target)
    with open(path, "rb") as fh:
        return fh.read()


def _pitch_of(note_el) -> Optional[Pitch]:
    pitch_el = note_el.find("pitch")
    if pitch_el is None:
        return None
    step = _text(pitch_el, "step") or "C"
    alter_raw = _text(pitch_el, "alter")
    alter = int(round(float(alter_raw))) if alter_raw else 0
    octave = int(_text(pitch_el, "octave") or 4)
    return Pitch(step=step, alter=alter, octave=octave)


def parse(path: str) -> Score:
    root = ET.fromstring(_read_bytes(path))
    if _local(root.tag) == "score-timewise":
        raise ValueError("暂不支持 timewise 格式，请用 MuseScore 另存为「未压缩的 MusicXML」")

    score = Score()
    title = _text(root, "work/work-title") or _text(root, "movement-title")
    if not title:
        for el in root.iter():
            if _local(el.tag) == "credit-words" and el.text and el.text.strip():
                title = el.text.strip()
                break
    score.title = title or ""

    for el in root.iter():
        if _local(el.tag) == "creator" and el.get("type") == "composer" and el.text:
            score.composer = el.text.strip()
            break

    tempo_found = None
    for el in root.iter():
        if _local(el.tag) == "sound" and el.get("tempo"):
            try:
                tempo_found = int(round(float(el.get("tempo"))))
            except ValueError:
                pass
            break
    score.tempo = tempo_found

    divisions = 1
    fifths = 0
    mode = "major"
    beats, beat_type = 4, 4

    for part_el in root.findall("part"):
        part = Part(name=_text(part_el, "part-name") or "旋律")
        part_el_name = part_el.find("part-name")
        if part_el_name is not None and part_el_name.text:
            part.name = part_el_name.text.strip()
        cursor = 0.0  # 全曲绝对位置（quarter）

        for measure_el in part_el.findall("measure"):
            pos = 0          # 小节内位置（divisions）
            max_pos = 0
            last_note: Optional[Note] = None
            local_notes = []
            barline = "single"

            for el in list(measure_el):
                tag = _local(el.tag)
                if tag == "attributes":
                    value = _text(el, "divisions")
                    if value:
                        divisions = int(value)
                    key_el = el.find("key")
                    if key_el is not None:
                        f = _text(key_el, "fifths")
                        if f is not None:
                            fifths = int(f)
                            score.key_fifths = fifths
                        m = _text(key_el, "mode")
                        if m:
                            mode = m
                            score.key_mode = mode
                    time_el = el.find("time")
                    if time_el is not None:
                        b = _text(time_el, "beats")
                        bt = _text(time_el, "beat-type")
                        if b and bt:
                            beats, beat_type = int(b), int(bt)
                            score.beats, score.beat_type = beats, beat_type
                elif tag == "backup":
                    pos -= int(_text(el, "duration") or 0)
                elif tag == "forward":
                    pos += int(_text(el, "duration") or 0)
                elif tag == "barline" and el.get("location") in (None, "right"):
                    style = _text(el, "bar-style")
                    if style in ("light-heavy", "heavy-light", "heavy-heavy", "light-light", "dashed", "dotted"):
                        barline = style
                elif tag == "note":
                    dur_div = int(_text(el, "duration") or 0)
                    is_chord = el.find("chord") is not None
                    is_grace = el.find("grace") is not None
                    pitch = _pitch_of(el)

                    if is_chord and last_note is not None:
                        if pitch is not None:
                            last_note.pitches.append(pitch)
                        continue

                    start_div = pos
                    if is_grace:
                        dur_div = 0
                    note = Note(
                        start=0.0,
                        duration=dur_div / float(divisions) if divisions else 0.0,
                        pitches=[pitch] if pitch is not None else [],
                        type_name=_text(el, "type") or "quarter",
                        dots=len(el.findall("dot")),
                        voice=_text(el, "voice") or "1",
                        measure=0,
                    )
                    tuplet = _text(el, "time-modification/actual-notes")
                    if tuplet:
                        note.tuplet = int(tuplet)
                    tie_types = [t.get("type") for t in el.findall("tie")]
                    for tied in el.findall("notations/tied"):
                        tie_types.append(tied.get("type"))
                    note.tie_start = "start" in tie_types
                    note.tie_stop = "stop" in tie_types
                    lyric = _text(el, "lyric/text")
                    note.lyric = lyric or ""

                    note._start_abs = cursor + start_div / float(divisions or 1)  # type: ignore[attr-defined]
                    note.start = note._start_abs  # type: ignore[attr-defined]
                    local_notes.append(note)
                    last_note = note
                    pos += dur_div
                    max_pos = max(max_pos, pos)

            nominal = beats * 4.0 / beat_type
            length = max_pos / float(divisions or 1)
            if length <= 0:
                length = nominal
            if length > nominal * 4:
                length = nominal

            measure = Measure(number=len(part.measures) + 1, start=cursor, length=length,
                              notes=local_notes, barline=barline)
            part.measures.append(measure)
            cursor += length

        if part.measures:
            part.measures[-1].barline = "final" if part.measures[-1].barline == "single" else part.measures[-1].barline
        score.parts.append(part)

    score.key_fifths = fifths
    score.key_mode = mode
    score.beats, score.beat_type = beats, beat_type
    return score


def select_voice(score: Score, voice: str = "1") -> Score:
    """钢琴谱等多声部文件，默认只留主旋律（voice 1），避免叠成一团。"""
    for part in score.parts:
        voices = {n.voice for m in part.measures for n in m.notes}
        if len(voices) <= 1:
            continue
        for measure in part.measures:
            kept = [n for n in measure.notes if n.voice == voice]
            if kept:
                measure.notes = kept
    return score
