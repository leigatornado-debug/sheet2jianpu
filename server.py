"""本地 HTTP 服务：只监听 127.0.0.1，完全离线。

接口：
  GET  /api/health           检测 Audiveris
  POST /api/recognize        上传五线谱图片 -> 识别 -> 简谱文档 JSON
  POST /api/render           简谱文档 -> SVG
  POST /api/import-musicxml  手动导入 MusicXML -> 简谱文档
  POST /api/export-musicxml  简谱文档 -> MusicXML
"""

import json
import mimetypes
import os
import re
import sys
from http.server import BaseHTTPRequestHandler

from core import omr
from core.jsonio import doc_to_musicxml, score_to_doc
from core.layout import render_doc
from core.model import Score
from core.parse_musicxml import parse as parse_musicxml
from core.solfege import Solfege
from core.svg import to_svg

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT, "web")
WORKSPACE = os.path.join(ROOT, "workspace")
UPLOADS = os.path.join(WORKSPACE, "uploads")
os.makedirs(UPLOADS, exist_ok=True)


# --------------------------------------------------------------------------- #
# 极简 multipart/form-data 解析
# --------------------------------------------------------------------------- #
def parse_multipart(body: bytes, boundary: str):
    chunks = body.split(b"--" + boundary.encode())
    result = []
    for chunk in chunks:
        if not chunk or chunk in (b"--", b"--\r\n", b"\r\n", b"--\n"):
            continue
        chunk = chunk[2:] if chunk.startswith(b"\r\n") else chunk
        if chunk.endswith(b"\r\n"):
            chunk = chunk[:-2]
        header_blob, sep, content = chunk.partition(b"\r\n\r\n")
        if not sep:
            continue
        filename = None
        for line in header_blob.decode("utf-8", "replace").split("\r\n"):
            match = re.search(r'filename="([^"]*)"', line)
            if match:
                filename = match.group(1)
        result.append({"filename": filename, "content": content})
    return result


def _recognize(image_path: str):
    xml_path = omr.to_musicxml(image_path, work_dir=os.path.join(WORKSPACE, "tmp"))
    score = parse_musicxml(xml_path)
    solfege = Solfege(score)
    solfege.fit_octave([p for note in score.all_notes() for p in note.pitches])
    return score_to_doc(score, solfege), score


def _doc_to_text(doc: dict) -> str:
    from core.jsonio import _type_duration
    lines = []
    label = Solfege(Score(key_fifths=int(doc.get("key_fifths", 0)))).label
    head = f"1 = {label}   {doc.get('beats', 4)}/{doc.get('beat_type', 4)}"
    if doc.get("tempo"):
        head += f"   ♩ = {doc['tempo']}"
    if doc.get("title"):
        lines.append(doc["title"])
    lines.append(head)
    buffer = ""
    per_line = 4
    for index, measure in enumerate(doc.get("measures", [])):
        items = []
        for note in measure.get("notes", []):
            if note.get("rest"):
                body = "0"
            else:
                numbers = []
                for p in note.get("pitches", []):
                    octv = int(p.get("octave", 0))
                    marks = "'" * octv if octv > 0 else "," * (-octv)
                    numbers.append(f"{p.get('acc', '')}{p['degree']}{marks}")
                body = "+".join(numbers)
                if len(numbers) > 1:
                    body = "[" + body + "]"
            body += "_" * {"eighth": 1, "16th": 2, "32nd": 3}.get(note.get("type"), 0)
            if note.get("dots"):
                body += "."
            if note.get("type") in ("whole", "half"):
                body += " -" * (3 if note.get("type") == "whole" else 1)
            items.append(body)
        buffer += "| " + " ".join(items) + " "
        if (index + 1) % per_line == 0:
            lines.append(buffer + "|")
            buffer = ""
    if buffer:
        lines.append(buffer + "|")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    server_version = "JianpuLocal/1.0"

    def log_message(self, fmt, *args):  # 安静一点
        sys.stderr.write("[http] " + fmt % args + "\n")

    # ---------------- 工具 ----------------
    def _send(self, code: int, body: bytes, content_type: str, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, code=200):
        self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def send_error_json(self, message: str, code=500):
        self.send_json({"error": str(message)}, code)

    # ---------------- GET ----------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            exe = omr.find_audiveris()
            return self.send_json({"audiveris": exe, "ready": bool(exe)})
        if path in ("/", "/index.html"):
            return self._serve_file(os.path.join(WEB_DIR, "index.html"))
        return self._serve_file(os.path.join(WEB_DIR, path.lstrip("/")))

    def _serve_file(self, file_path: str):
        if not os.path.isfile(file_path) or not os.path.abspath(file_path).startswith(WEB_DIR):
            return self.send_error_json("not found", 404)
        ctype = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
        if file_path.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        if file_path.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        with open(file_path, "rb") as fh:
            self._send(200, fh.read(), ctype)

    # ---------------- POST ----------------
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""
        path = self.path.split("?", 1)[0]
        try:
            if path == "/api/recognize":
                doc = self._handle_upload(body, recognize=True)
                return self.send_json(doc)
            if path == "/api/import-musicxml":
                doc = self._handle_upload(body, recognize=False)
                return self.send_json(doc)
            if path == "/api/render":
                payload = json.loads(body.decode("utf-8"))
                prims = render_doc(payload["doc"])
                return self.send_json({"svg": to_svg(prims),
                                       "text": _doc_to_text(payload["doc"])})
            if path == "/api/export-musicxml":
                payload = json.loads(body.decode("utf-8"))
                return self.send_json({"musicxml": doc_to_musicxml(payload["doc"])})
            self.send_error_json("unknown api", 404)
        except Exception as exc:
            self.send_error_json(exc, 500)

    def _handle_upload(self, body: bytes, recognize: bool):
        ctype = self.headers.get("Content-Type", "")
        match = re.search(r"boundary=([^;]+)", ctype)
        if not match:
            raise ValueError("请求格式不对，需要 multipart/form-data")
        parts = parse_multipart(body, match.group(1).strip('"'))
        if not parts:
            raise ValueError("没有收到文件")
        part = parts[0]
        filename = os.path.basename(part["filename"] or "upload.bin")
        safe = re.sub(r'[\\/:*?"<>|]+', "_", filename)
        saved = os.path.join(UPLOADS, safe)
        with open(saved, "wb") as fh:
            fh.write(part["content"])
        if recognize:
            doc, _score = _recognize(saved)
        else:
            score = parse_musicxml(saved)
            solfege = Solfege(score)
            solfege.fit_octave([p for note in score.all_notes() for p in note.pitches])
            doc = score_to_doc(score, solfege)
        return {"doc": doc, "source": safe}
