/* ============================================================
 * 五线谱转简谱 · 本地工作台前端逻辑（原生 JS，无框架）
 * ============================================================ */
const $ = (sel) => document.querySelector(sel);

const KEY_OPTIONS = [
  [-7, "1=♭♭C"], [-6, "1=G♭"], [-5, "1=D♭"], [-4, "1=A♭"], [-3, "1=E♭"],
  [-2, "1=B♭"], [-1, "1=F"], [0, "1=C"], [1, "1=G"], [2, "1=D"],
  [3, "1=A"], [4, "1=E"], [5, "1=B"], [6, "1=F♯"], [7, "1=C♯"],
];
const TYPE_OPTIONS = [
  ["whole", "全音符"], ["half", "二分"], ["quarter", "四分"],
  ["eighth", "八分"], ["16th", "十六分"], ["32nd", "三十二分"],
];
const ACC_OPTIONS = [["", "—"], ["♯", "♯"], ["♭", "♭"], ["♮", "♮"]];
const OCTAVE_OPTIONS = [-3, -2, -1, 0, 1, 2, 3].map((v) => [v, v === 0 ? "中" : v > 0 ? "高" + v : "低" + (-v)]);

/* ---------------- 状态 ---------------- */
let doc = emptyDoc();
let imageURL = null;
let textCache = "";
let undoStack = [];
let redoStack = [];
let imgScale = 1;
let preScale = 1;

function emptyDoc() {
  return {
    title: "", composer: "", key_fifths: 0, beats: 4, beat_type: 4, tempo: null,
    measures: [{ notes: [] }],
  };
}
function defaultNote() {
  return {
    rest: false, pitches: [{ degree: 1, acc: "", octave: 0 }],
    type: "quarter", dots: 0, tie_start: false, lyric: "",
  };
}
function snapshot() {
  undoStack.push(JSON.stringify(doc));
  if (undoStack.length > 60) undoStack.shift();
  redoStack = [];
}
function commit(mutator) {
  snapshot();
  mutator();
  refresh();
}
function undo() {
  if (!undoStack.length) return;
  redoStack.push(JSON.stringify(doc));
  doc = JSON.parse(undoStack.pop());
  refresh();
}
function redo() {
  if (!redoStack.length) return;
  undoStack.push(JSON.stringify(doc));
  doc = JSON.parse(redoStack.pop());
  refresh();
}

async function api(path, payload) {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const j = await r.json();
  if (j.error) throw new Error(j.error);
  return j;
}

let refreshTimer;
function refresh() {
  renderEditor();
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(async () => {
    try {
      const r = await api("/api/render", { doc });
      $("#preview").innerHTML = r.svg;
      textCache = r.text;
      applyPreScale();
    } catch (e) {
      setStatus("渲染失败：" + e.message);
    }
  }, 100);
}

function setStatus(text) {
  $("#status").textContent = text;
}

/* ---------------- DOM 小工具 ---------------- */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node[k] = v;
    else if (k === "checked" || k === "disabled" || k === "selected" || k === "hidden") {
      node[k] = !!v;
    } else if (v !== false && v != null) node.setAttribute(k, v);
  }
  children.flat().forEach((c) => node.append(c));
  return node;
}
function selectEl(value, options, handler) {
  const s = el("select", { onchange: (e) => handler(e.target.value) });
  options.forEach(([v, label]) => {
    const o = el("option", { value: String(v) });
    o.textContent = label;
    if (String(v) === String(value)) o.selected = true;
    s.append(o);
  });
  return s;
}

/* ============================================================
 * 右侧校正编辑器
 * ============================================================ */
function renderEditor() {
  const root = $("#editor");
  root.innerHTML = "";

  /* ---- 文档设置 ---- */
  const settings = el("div", { class: "doc-settings" });
  settings.append(
    el("div", {},
      el("label", {}, "标题"),
      el("input", {
        value: doc.title, placeholder: "乐曲标题",
        oninput: (e) => commit(() => { doc.title = e.target.value; }),
      })
    ),
    el("div", {},
      el("label", {}, "作曲/来源"),
      el("input", {
        value: doc.composer,
        oninput: (e) => commit(() => { doc.composer = e.target.value; }),
      })
    ),
    el("div", { class: "row" },
      el("div", {},
        el("label", {}, "调号"),
        selectEl(doc.key_fifths, KEY_OPTIONS, (v) => commit(() => { doc.key_fifths = parseInt(v); }))
      ),
      el("div", {},
        el("label", {}, "速度"),
        el("input", {
          type: "number", value: doc.tempo ?? "", placeholder: "如 96",
          oninput: (e) => commit(() => { doc.tempo = e.target.value ? parseInt(e.target.value) : null; }),
        })
      )
    ),
    el("div", { class: "row" },
      el("div", {},
        el("label", {}, "每小节拍数"),
        selectEl(doc.beats, [2, 3, 4, 5, 6, 7, 8, 9, 12].map((v) => [v, String(v)]),
          (v) => commit(() => { doc.beats = parseInt(v); }))
      ),
      el("div", {},
        el("label", {}, "以几分音符为一拍"),
        selectEl(doc.beat_type, [[2, "二分"], [4, "四分"], [8, "八分"], [16, "十六分"]],
          (v) => commit(() => { doc.beat_type = parseInt(v); }))
      )
    )
  );
  root.append(settings);

  /* ---- 小节 ---- */
  doc.measures.forEach((measure, m) => {
    const card = el("div", { class: "measure-card" });
    card.append(
      el("div", { class: "measure-title" },
        `第 ${m + 1} 小节`,
        el("div", { class: "ops" },
          el("button", {
            class: "btn btn-small", title: "上移",
            onclick: () => moveMeasure(m, -1),
          }, "↑"),
          el("button", {
            class: "btn btn-small", title: "下移",
            onclick: () => moveMeasure(m, 1),
          }, "↓"),
          el("button", {
            class: "btn btn-small btn-danger", title: "删除小节",
            onclick: () => commit(() => {
              doc.measures.splice(m, 1);
              if (!doc.measures.length) doc.measures = [{ notes: [] }];
            }),
          }, "🗑")
        )
      )
    );

    measure.notes.forEach((note, n) => {
      const row = el("div", { class: "note-row" });

      /* 休止开关 */
      row.append(
        el("label", { class: "check-line" },
          el("input", {
            type: "checkbox", checked: note.rest,
            onchange: (e) => commit(() => {
              note.rest = e.target.checked;
              if (note.rest) note.pitches = [];
              else note.pitches = [{ degree: 1, acc: "", octave: 0 }];
            }),
          }),
          "休止符"
        )
      );

      if (!note.rest) {
        /* 音高（和弦可多个） */
        const chips = el("div", { style: "display:flex;gap:6px;flex-wrap:wrap" });
        note.pitches.forEach((p, pidx) => {
          const chip = el("div", { class: "pitch-chip" });
          chip.append(
            selectEl(p.degree, [1, 2, 3, 4, 5, 6, 7].map((v) => [v, String(v)]),
              (v) => commit(() => { p.degree = parseInt(v); })),
            selectEl(p.acc, ACC_OPTIONS, (v) => commit(() => { p.acc = v; })),
            selectEl(p.octave, OCTAVE_OPTIONS, (v) => commit(() => { p.octave = parseInt(v); }))
          );
          if (note.pitches.length > 1) {
            chip.append(el("button", {
              class: "btn btn-small btn-danger",
              onclick: () => commit(() => { note.pitches.splice(pidx, 1); }),
            }, "×"));
          }
          chips.append(chip);
        });
        chips.append(el("button", {
          class: "btn btn-small",
          onclick: () => commit(() => note.pitches.push({ degree: 1, acc: "", octave: 0 })),
        }, "＋音"));
        row.append(chips);
      }

      /* 时值 / 附点 / 连音 */
      const grid = el("div", { class: "note-grid" },
        el("div", {}, el("label", {}, "时值"),
          selectEl(note.type, TYPE_OPTIONS, (v) => commit(() => { note.type = v; }))),
        el("div", {}, el("label", {}, "附点"),
          selectEl(note.dots, [[0, "无"], [1, "一个"]],
            (v) => commit(() => { note.dots = parseInt(v); }))),
        el("div", {}, el("label", {}, "连音线"),
          el("input", {
            type: "checkbox", checked: note.tie_start,
            onchange: (e) => commit(() => { note.tie_start = e.target.checked; }),
          }))
      );
      row.append(grid);

      /* 歌词 */
      row.append(
        el("input", {
          value: note.lyric, placeholder: "歌词（可选）",
          oninput: (e) => commit(() => { note.lyric = e.target.value; }),
        })
      );

      row.append(el("button", {
        class: "btn btn-small btn-danger",
        onclick: () => commit(() => { measure.notes.splice(n, 1); }),
      }, "删除此音符"));
      card.append(row);
    });

    card.append(el("button", {
      class: "btn btn-small", style: "margin:9px",
      onclick: () => commit(() => measure.notes.push(defaultNote())),
    }, "＋ 音符"));
    root.append(card);
  });

  root.append(el("button", {
    class: "btn",
    onclick: () => commit(() => doc.measures.push({ notes: [] })),
  }, "＋ 空白小节"));
}

function moveMeasure(m, dir) {
  const target = m + dir;
  if (target < 0 || target >= doc.measures.length) return;
  commit(() => {
    const [item] = doc.measures.splice(m, 1);
    doc.measures.splice(target, 0, item);
  });
}

/* ============================================================
 * 上传 / 识别 / 导入
 * ============================================================ */
function showOverlay(show, text) {
  $("#overlay").hidden = !show;
  if (text) $("#overlayText").textContent = text;
}
function showImage() {
  const img = $("#sourceImage");
  img.src = imageURL;
  img.hidden = false;
  $(".drop-inner").style.display = "none";
  imgScale = 1;
  img.style.transform = "scale(1)";
}
async function handleFile(file, isImage) {
  if (isImage) showOverlay(true, "正在调用 Audiveris 识谱…");
  try {
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch(isImage ? "/api/recognize" : "/api/import-musicxml",
      { method: "POST", body: fd });
    const j = await r.json();
    if (j.error) throw new Error(j.error);
    doc = j.doc;
    if (isImage) {
      imageURL = URL.createObjectURL(file);
      showImage();
    }
    undoStack = []; redoStack = [];
    refresh();
    setStatus(isImage ? "识别完成，请在右侧逐小节核对校正" : "MusicXML 已导入");
  } catch (e) {
    setStatus("处理失败：" + e.message);
  }
  showOverlay(false);
}

$("#btnPick").onclick = () => $("#fileImage").click();
$("#btnImportXml").onclick = () => $("#fileXml").click();
$("#fileImage").onchange = (e) => e.target.files[0] && handleFile(e.target.files[0], true);
$("#fileXml").onchange = (e) => e.target.files[0] && handleFile(e.target.files[0], false);

/* 拖放 */
const dz = $("#dropzone");
["dragenter", "dragover"].forEach((ev) =>
  dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) =>
  dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", (e) => {
  const file = e.dataTransfer.files[0];
  if (!file) return;
  const isImage = !/\.(musicxml|xml|mxl)$/i.test(file.name);
  handleFile(file, isImage);
});

/* 示例 */
$("#btnDemo").onclick = async () => {
  try {
    const r = await fetch("examples/xiaoxingxing.musicxml");
    const blob = await r.blob();
    handleFile(new File([blob], "xiaoxingxing.musicxml"), false);
  } catch (e) {
    setStatus("示例载入失败：" + e.message);
  }
};

/* ============================================================
 * 缩放
 * ============================================================ */
$("#btnZoomIn").onclick = () => { imgScale = Math.min(4, imgScale + 0.2); applyImgScale(); };
$("#btnZoomOut").onclick = () => { imgScale = Math.max(0.2, imgScale - 0.2); applyImgScale(); };
$("#btnZoomFit").onclick = () => { imgScale = 1; applyImgScale(); };
function applyImgScale() { $("#sourceImage").style.transform = `scale(${imgScale})`; }

$("#btnPreZoomIn").onclick = () => { preScale = Math.min(3, preScale + 0.15); applyPreScale(); };
$("#btnPreZoomOut").onclick = () => { preScale = Math.max(0.4, preScale - 0.15); applyPreScale(); };
$("#btnPreZoomFit").onclick = () => { preScale = 1; applyPreScale(); };
function applyPreScale() { $("#preview").style.transform = `scale(${preScale})`; }

/* ============================================================
 * 导出
 * ============================================================ */
function downloadBlob(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

function rasterizePng() {
  return new Promise((resolve, reject) => {
    const svgEl = $("#preview svg");
    if (!svgEl) return reject(new Error("还没有可导出的简谱"));
    const w = svgEl.width.baseVal.value;
    const h = svgEl.height.baseVal.value;
    const blob = new Blob([svgEl.outerHTML], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      const scale = 2;
      const canvas = document.createElement("canvas");
      canvas.width = w * scale; canvas.height = h * scale;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0);
      URL.revokeObjectURL(url);
      canvas.toBlob((b) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(b);
      });
    };
    img.onerror = reject;
    img.src = url;
  });
}

$("#btnExportPng").onclick = async () => {
  try {
    const dataUrl = await rasterizePng();
    const b = await (await fetch(dataUrl)).blob();
    downloadBlob(b, (doc.title || "jianpu") + ".png");
  } catch (e) { setStatus(e.message); }
};

$("#btnExportSvg").onclick = () => {
  const svgEl = $("#preview svg");
  if (svgEl) downloadBlob(new Blob([svgEl.outerHTML], { type: "image/svg+xml" }),
    (doc.title || "jianpu") + ".svg");
};
$("#btnExportTxt").onclick = () => {
  if (textCache) downloadBlob(new Blob([textCache], { type: "text/plain;charset=utf-8" }),
    (doc.title || "jianpu") + ".txt");
};
$("#btnExportXml").onclick = async () => {
  try {
    const j = await api("/api/export-musicxml", { doc });
    downloadBlob(new Blob([j.musicxml], { type: "application/xml" }),
      (doc.title || "jianpu") + ".musicxml");
  } catch (e) { setStatus("导出失败：" + e.message); }
};

/* ============================================================
 * 主题 / 帮助 / 健康检查 / 快捷键
 * ============================================================ */
$("#btnTheme").onclick = () => {
  document.body.classList.toggle("dark");
  localStorage.setItem("jp-theme", document.body.classList.contains("dark") ? "dark" : "light");
};
if (localStorage.getItem("jp-theme") === "dark") document.body.classList.add("dark");

$("#btnHelp").onclick = () => { $("#helpModal").hidden = false; };
$("#btnCloseHelp").onclick = () => { $("#helpModal").hidden = true; };

fetch("/api/health").then((r) => r.json()).then((j) => {
  const badge = $("#omrBadge");
  if (j.ready) {
    badge.className = "badge badge-ok";
    badge.textContent = "Audiveris 就绪";
  } else {
    badge.className = "badge badge-bad";
    badge.textContent = "未装 Audiveris（点 ？ 查看）";
  }
}).catch(() => {});

$("#btnUndo").onclick = undo;
$("#btnRedo").onclick = redo;
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.key.toLowerCase() === "z") { e.preventDefault(); undo(); }
  if (e.ctrlKey && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); }
});

$("#meta").textContent = "项目目录：E:\\Event\\music\\omr-jianpu";
setStatus("就绪。可拖入图片，或点「载入示例」先体验。");

if (location.hash === "#demo") {
  $("#btnDemo").click();
}
if (location.hash === "#exporttest") {
  const obs = new MutationObserver(async () => {
    if (!$("#preview svg")) return;
    obs.disconnect();
    try {
      const url = await rasterizePng();
      const img = new Image();
      img.src = url;
      img.style.cssText = "position:fixed;inset:0;z-index:99999;background:#fff;width:100%";
      document.body.appendChild(img);
    } catch (e) { document.body.insertAdjacentText("beforeend", "EXPORT FAIL: " + e.message); }
  });
  obs.observe($("#preview"), { childList: true });
  $("#btnDemo").click();
}
