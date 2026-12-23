// build_docx.js — 實作構想書組版程式：proposal/chapters/*.md ＋ build/numbers.json → .docx
//
// 執行：python3 proposal/numbers.py && node proposal/build_docx.js
// 輸出：proposal/build/AETHER-LINK_實作構想書.docx
//
// 團隊格式標準（docs/PROPOSAL-STYLE-構想書格式與圖表規劃.md）
//   A4 直向；上下左右 2 cm、裝訂邊 1 cm；內文標楷體 14 pt、單行間距、段前段後 3 pt
//   一級標題 16 pt 粗體、二級 14 pt 粗體；圖說、表格 12 pt；英數 Times New Roman
//
// 章節原始檔語法
//   # / ## / ### / ####      標題（一級至四級）
//   > 文字                   本節結論框
//   ::table|標籤|標題        其後接 Markdown 表格；可接一行「^資料來源」
//   [[FIG|標籤|標題|高度cm|說明]]  圖片預留框（自動編號「圖 x-y」）
//   $$公式$$                 置中公式
//   ::placeholder|文字       待補框
//   ::refs                   其後每行一筆參考資料
//   **粗體**、{{數字key}}、@{標籤}（引用表或圖編號）、X_下標、^{上標}

const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, AlignmentType, WidthType,
  ShadingType, BorderStyle, HeightRule, VerticalAlign, PageNumber, Footer, Header, TableOfContents,
  HeadingLevel, PageBreak, SectionType, NumberFormat, TableLayoutType, ImageRun,
} = require("docx");

const HERE = __dirname;
const CH_DIR = path.join(HERE, "chapters");
const OUT = path.join(HERE, "build", "AETHER-LINK_實作構想書.docx");
const NUM = JSON.parse(fs.readFileSync(path.join(HERE, "build", "numbers.json"), "utf8"));

// ---------------------------------------------------------------- 格式常數
const CM = 567;                                   // 1 cm = 567 twips
const PAGE_W = 11906, PAGE_H = 16838;             // A4
// 版心置中：團隊標準為上下左右 2 cm＋裝訂邊 1 cm（左右共 5 cm）。裝訂邊會讓版心偏右 0.5 cm，
// 而初審以 PDF 電子送件、不裝訂，因此把 5 cm 平均分給左右（各 2.5 cm）：版心寬度不變、每頁置中。
// 若決審需要印刷裝訂，把 BINDING 改為 true 即恢復「左 2 cm＋裝訂邊 1 cm、右 2 cm」。
const BINDING = false;
const MARGIN = 2 * CM;
const GUTTER = BINDING ? 1 * CM : 0;
const MARGIN_L = BINDING ? 2 * CM : 2.5 * CM, MARGIN_R = BINDING ? 2 * CM : 2.5 * CM;
const TEXT_W = PAGE_W - MARGIN_L - MARGIN_R - GUTTER;   // 可用寬度 9071 twips（16.0 cm）
const FIG_DIRS = [path.join(__dirname, "figures", "out"), path.join(__dirname, "figures", "manual")];
const KAI = "標楷體", LATIN = "Times New Roman";
const FONT = { ascii: LATIN, hAnsi: LATIN, eastAsia: KAI, cs: LATIN };
const PT = (p) => p * 2;                          // 半點
const SP = { before: 60, after: 60, line: 240, lineRule: "auto" };  // 3 pt、單行
const C = { ink: "000000", soft: "595959", fill: "F2F2F2", head: "D9E2F3", call: "EAF1FB", line: "8EA9DB", ph: "FBF6E9", phLine: "C9A227" };

// ---------------------------------------------------------------- 行內格式
function subst(text) {
  return text.replace(/\{\{(\w+)\}\}/g, (_, k) => {
    if (!NUM[k]) throw new Error("numbers.json 找不到 key：" + k);
    return NUM[k].display;
  }).replace(/@\{([\w-]+)\}/g, (_, lbl) => {
    const r = REFS[lbl];
    if (!r) throw new Error("找不到引用標籤：" + lbl);
    return r;
  });
}

// 把一段文字切成 run：**粗體**、X_下標、^{上標}
function runs(text, opt = {}) {
  const size = PT(opt.size || 14);
  const out = [];
  const t = subst(text);
  if (opt.plain) return [new TextRun({ text: t, font: FONT, size, bold: opt.bold, italics: opt.italics, color: opt.color || C.ink })];
  const re = /(\*\*[^*]+\*\*)|(\^\{[^}]+\})|(_\{[^}]+\})|((?<=[A-Za-zα-ωΣλτρθηγεσ])_[A-Za-z0-9α-ω]+)/g;
  let last = 0, m;
  const push = (s, extra = {}) => {
    if (!s) return;
    out.push(new TextRun({ text: s, font: FONT, size, bold: opt.bold || extra.bold, italics: opt.italics,
      color: opt.color || C.ink, superScript: extra.sup, subScript: extra.sub }));
  };
  while ((m = re.exec(t))) {
    push(t.slice(last, m.index));
    if (m[1]) {
      // 粗體內也允許下標
      const inner = m[1].slice(2, -2);
      inner.split(/((?<=[A-Za-zα-ω])_[A-Za-z0-9α-ω]+)/).forEach((p) => {
        if (/^_[A-Za-z0-9α-ω]+$/.test(p)) push(p.slice(1), { bold: true, sub: true });
        else push(p, { bold: true });
      });
    } else if (m[2]) push(m[2].slice(2, -1), { sup: true });
    else if (m[3]) push(m[3].slice(2, -1), { sub: true });
    else if (m[4]) push(m[4].slice(1), { sub: true });
    last = m.index + m[0].length;
  }
  push(t.slice(last));
  return out;
}

const para = (text, o = {}) => new Paragraph({
  children: runs(text, o), spacing: SP, alignment: o.align || AlignmentType.JUSTIFIED,
  indent: o.noIndent ? undefined : { firstLine: o.firstLine ?? 560 }, keepNext: o.keepNext,
  ...(o.extra || {}),
});

// ---------------------------------------------------------------- 編號（依章）
const CHAPTER_NO = { "一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "附錄": "A" };
let chapter = "1";
const counters = {};
const REFS = {};
const FIGS_USED = [], FIGS_TODO = [];
function nextNo(kind) {
  const k = kind + chapter;
  counters[k] = (counters[k] || 0) + 1;
  return `${chapter}-${counters[k]}`;
}

// ---------------------------------------------------------------- 區塊產生器
let BREAK_NEXT_H1 = false;   // 大章換頁：用 pageBreakBefore，避免上一頁剛好填滿時多出空白頁
function heading(level, text) {
  const size = level === 1 ? 16 : 14;
  const brk = level === 1 && BREAK_NEXT_H1;
  if (brk) BREAK_NEXT_H1 = false;
  const lvl = [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3, HeadingLevel.HEADING_4][level - 1];
  return new Paragraph({
    heading: level <= 3 ? lvl : undefined, children: runs(text, { size, bold: true }), keepNext: true, keepLines: true, pageBreakBefore: brk,
    spacing: { before: level === 1 ? 240 : level === 2 ? 180 : 120, after: 60, line: 240, lineRule: "auto" },
    outlineLevel: level <= 3 ? level - 1 : undefined,
  });
}

function callout(text) {
  return new Paragraph({
    children: runs(text, { bold: true }), spacing: { before: 120, after: 120, line: 240, lineRule: "auto" },
    shading: { type: ShadingType.CLEAR, fill: C.call, color: "auto" },
    border: { left: { style: BorderStyle.SINGLE, size: 24, color: "2F5597", space: 6 } },
    indent: { left: 120, right: 120 }, alignment: AlignmentType.JUSTIFIED, keepNext: true,
  });
}

function caption(text, keepNext) {
  return new Paragraph({ children: runs(text, { size: 12, bold: true }), alignment: AlignmentType.CENTER,
    spacing: { before: 60, after: 120, line: 240, lineRule: "auto" }, keepNext });
}

const cellBorders = { top: { style: BorderStyle.SINGLE, size: 4, color: C.line }, bottom: { style: BorderStyle.SINGLE, size: 4, color: C.line },
  left: { style: BorderStyle.SINGLE, size: 4, color: C.line }, right: { style: BorderStyle.SINGLE, size: 4, color: C.line } };

function textWidth(s) {          // 估計顯示寬度：全形 2、半形 1
  let w = 0;
  for (const ch of subst(s).replace(/\*\*/g, "")) w += /[\u0000-ÿ]/.test(ch) ? 1 : 2;
  return w;
}

function table(label, title, rows, source) {
  const no = nextNo("表");
  REFS[label] = `表 ${no}`;
  const n = rows[0].length;
  // 欄寬：依各欄最長文字估計（取平方根壓縮差距），每欄至少 12%
  const need = Array.from({ length: n }, (_, j) => Math.max(...rows.map((r) => Math.sqrt(textWidth(r[j] || "") + 4))));
  const tot = need.reduce((a, b) => a + b, 0);
  let widths = need.map((x) => Math.max(0.12, x / tot));
  const s = widths.reduce((a, b) => a + b, 0);
  widths = widths.map((x) => Math.floor((x / s) * TEXT_W));
  widths[n - 1] += TEXT_W - widths.reduce((a, b) => a + b, 0);
  const trs = rows.map((r, i) => new TableRow({
    tableHeader: i === 0, cantSplit: true,
    children: r.map((c, j) => new TableCell({
      width: { size: widths[j], type: WidthType.DXA }, borders: cellBorders, verticalAlign: VerticalAlign.CENTER,
      shading: i === 0 ? { type: ShadingType.CLEAR, fill: C.head, color: "auto" } : (i % 2 === 0 ? { type: ShadingType.CLEAR, fill: "FAFAFA", color: "auto" } : undefined),
      margins: { top: 40, bottom: 40, left: 80, right: 80 },
      children: [new Paragraph({ children: runs(c, { size: 12, bold: i === 0 }), spacing: { before: 0, after: 0, line: 240, lineRule: "auto" },
        alignment: i === 0 ? AlignmentType.CENTER : AlignmentType.LEFT })],
    })),
  }));
  const out = [caption(`表 ${no}　${title}`, true),
    new Table({ width: { size: TEXT_W, type: WidthType.DXA }, columnWidths: widths, rows: trs, layout: TableLayoutType.FIXED })];
  if (source) out.push(new Paragraph({ children: runs(source, { size: 11, color: C.soft }), spacing: { before: 40, after: 120, line: 240, lineRule: "auto" } }));
  else out.push(new Paragraph({ children: [], spacing: { before: 0, after: 60 } }));
  return out;
}

function pngSize(buf) {                          // PNG 標頭讀寬高（不需額外套件）
  return { w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
}

function figure(label, title, heightCm, desc) {
  const no = nextNo("圖");
  REFS[label + ":fig"] = `圖 ${no}`;
  if (!REFS[label]) REFS[label] = `圖 ${no}`;
  const file = FIG_DIRS.map((d) => path.join(d, label + ".png")).find((f) => fs.existsSync(f));
  if (file) {
    const buf = fs.readFileSync(file);
    const { w, h } = pngSize(buf);
    const wPx = Math.round((TEXT_W / 1440) * 96);          // 版心寬度換算為 96 dpi 像素
    FIGS_USED.push(label);
    return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 0 },
      children: [new ImageRun({ type: "png", data: buf, transformation: { width: wPx, height: Math.round((wPx * h) / w) },
        altText: { title: title, description: desc, name: label } })] }),
      caption(`圖 ${no}　${title}`, false)];
  }
  FIGS_TODO.push(`${label}.png（寬 16 cm × 高約 ${heightCm} cm；300 dpi ≈ ${Math.round(16 / 2.54 * 300)} × ${Math.round(heightCm / 2.54 * 300)} 像素）`);
  const box = new Table({
    width: { size: TEXT_W, type: WidthType.DXA }, columnWidths: [TEXT_W], layout: TableLayoutType.FIXED,
    rows: [new TableRow({ height: { value: Math.round(heightCm * CM), rule: HeightRule.EXACT }, cantSplit: true, children: [new TableCell({
      width: { size: TEXT_W, type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
      shading: { type: ShadingType.CLEAR, fill: C.fill, color: "auto" },
      borders: { top: { style: BorderStyle.DASHED, size: 6, color: "7F7F7F" }, bottom: { style: BorderStyle.DASHED, size: 6, color: "7F7F7F" },
        left: { style: BorderStyle.DASHED, size: 6, color: "7F7F7F" }, right: { style: BorderStyle.DASHED, size: 6, color: "7F7F7F" } },
      margins: { left: 240, right: 240 },
      children: [
        new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 }, children: runs(`【圖 ${no} 待放：figures/manual/${label}.png｜寬 16 cm × 高約 ${heightCm} cm】`, { size: 12, bold: true, color: "404040", plain: true }) }),
        new Paragraph({ alignment: AlignmentType.CENTER, children: runs(desc, { size: 11, color: "404040" }) }),
      ] })] })],
  });
  return [box, caption(`圖 ${no}　${title}`, false)];
}

function formula(text) {
  return new Paragraph({ children: runs(text, { size: 13 }), alignment: AlignmentType.CENTER,
    spacing: { before: 60, after: 60, line: 240, lineRule: "auto" }, keepLines: true });
}

function placeholder(text) {
  return new Paragraph({ children: runs("【待補】" + text, { bold: true, color: "7F6000" }), alignment: AlignmentType.LEFT,
    shading: { type: ShadingType.CLEAR, fill: C.ph, color: "auto" }, border: { left: { style: BorderStyle.SINGLE, size: 18, color: C.phLine, space: 6 } },
    spacing: { before: 120, after: 120, line: 240, lineRule: "auto" }, indent: { left: 120 } });
}

function refLine(text) {
  return new Paragraph({ children: runs(text, { size: 12 }), alignment: AlignmentType.LEFT,
    spacing: { before: 20, after: 20, line: 240, lineRule: "auto" }, indent: { left: 560, hanging: 560 } });
}

// ---------------------------------------------------------------- 解析章節原始檔
function parseChapter(src) {
  const lines = src.split(/\r?\n/);
  const blocks = [];
  let i = 0, buf = [];
  const flush = () => { if (buf.length) { blocks.push(para(buf.join(""))); buf = []; } };
  while (i < lines.length) {
    const ln = lines[i];
    const t = ln.trim();
    if (!t) { flush(); i++; continue; }
    let m;
    if ((m = t.match(/^(#{1,4})\s+(.*)$/))) {
      flush();
      const lvl = m[1].length;
      if (lvl === 1) {
        const key = Object.keys(CHAPTER_NO).find((k) => m[2].startsWith(k));
        if (key) chapter = CHAPTER_NO[key];
      }
      blocks.push(heading(lvl, m[2]));
    } else if (t.startsWith("> ")) { flush(); blocks.push(callout(t.slice(2))); }
    else if ((m = t.match(/^::table\|([^|]+)\|(.+)$/))) {
      flush();
      const rows = [];
      i++;
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        const cells = lines[i].trim().replace(/^\||\|$/g, "").split("|").map((s) => s.trim());
        if (!cells.every((c) => /^:?-{3,}:?$/.test(c))) rows.push(cells);
        i++;
      }
      let source = null;
      if (i < lines.length && lines[i].trim().startsWith("^")) { source = lines[i].trim().slice(1); i++; }
      blocks.push(...table(m[1], m[2], rows, source));
      continue;
    } else if ((m = t.match(/^\[\[FIG\|([^|]+)\|([^|]+)\|([\d.]+)\|(.+)\]\]$/))) {
      flush(); blocks.push(...figure(m[1], m[2], parseFloat(m[3]), m[4]));
    } else if ((m = t.match(/^\$\$(.+)\$\$$/))) { flush(); blocks.push(formula(m[1])); }
    else if ((m = t.match(/^::placeholder\|(.+)$/))) { flush(); blocks.push(placeholder(m[1])); }
    else if (t === "::refs") {
      flush(); i++;
      while (i < lines.length && lines[i].trim()) { blocks.push(refLine(lines[i].trim())); i++; }
      continue;
    } else buf.push(t);
    i++;
  }
  flush();
  return blocks;
}

// 先掃一遍建立表、圖編號（讓 @{標籤} 可以引用後文的表）
function prescan(files) {
  const save = { chapter };
  for (const f of files) {
    for (const ln of fs.readFileSync(f, "utf8").split(/\r?\n/)) {
      const t = ln.trim();
      let m;
      if ((m = t.match(/^#\s+(.*)$/))) { const key = Object.keys(CHAPTER_NO).find((k) => m[1].startsWith(k)); if (key) chapter = CHAPTER_NO[key]; }
      else if ((m = t.match(/^::table\|([^|]+)\|/))) REFS[m[1]] = `表 ${nextNo("表")}`;
      else if ((m = t.match(/^\[\[FIG\|([^|]+)\|/))) { const no = nextNo("圖"); if (!REFS[m[1]]) REFS[m[1]] = `圖 ${no}`; }
    }
  }
  for (const k of Object.keys(counters)) delete counters[k];
  chapter = save.chapter;
}

// ---------------------------------------------------------------- 封面與目錄
function cover() {
  const line = (text, size, bold, after) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after, line: 240, lineRule: "auto" },
    children: [new TextRun({ text, font: FONT, size: PT(size), bold })] });
  return [
    line("", 14, false, 2400),
    line("2026 衛星數位應用創新大賽", 22, true, 360),
    line("實作構想書", 30, true, 1800),
    line("參賽隊伍名稱：AETHER-LINK 穹頂鏈", 16, true, 240),
    line("解題作品名稱：災變智慧鏈路與可驗證衛星資源調度平台", 16, true, 240),
    line("申請類別：實作組", 16, false, 2400),
    line("中華民國 115 年 10 月", 14, false, 0),
  ];
}

function tocSection() {
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [new TextRun({ text: "目　錄", font: FONT, size: PT(16), bold: true })] }),
    new TableOfContents("目錄", { hyperlink: true, headingStyleRange: "1-3" }),
    new Paragraph({ children: runs("（開啟 Word 後於目錄上按右鍵 →「更新功能變數」→「更新整個目錄」即可產生頁碼）", { size: 11, color: C.soft }), spacing: SP }),
  ];
}

// ---------------------------------------------------------------- 組裝
const files = fs.readdirSync(CH_DIR).filter((f) => f.endsWith(".md")).sort().map((f) => path.join(CH_DIR, f));
prescan(files);
const body = [];
files.forEach((f, idx) => {
  // 只有大章（檔案第一個標題為一級標題）才換頁；三-2、三-3、三-4 接續排版
  const first = fs.readFileSync(f, "utf8").split(/\r?\n/).find((l) => /^#{1,4}\s/.test(l.trim())) || "";
  BREAK_NEXT_H1 = idx > 0 && /^#\s/.test(first.trim());
  const blocks = parseChapter(fs.readFileSync(f, "utf8"));
  body.push(...blocks);
});

const pageProps = { page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN_L, right: MARGIN_R, gutter: GUTTER, header: 567, footer: 567 } } };
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: PT(11) })] })] });
const header = new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: "BFBFBF", space: 2 } },
  children: [new TextRun({ text: "AETHER-LINK 穹頂鏈｜災變智慧鏈路與可驗證衛星資源調度平台", font: FONT, size: PT(10), color: "7F7F7F" })] })] });

const doc = new Document({
  creator: "AETHER-LINK 穹頂鏈", title: "2026 衛星數位應用創新大賽 實作構想書",
  styles: {
    default: { document: { run: { font: FONT, size: PT(14) }, paragraph: { spacing: SP } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: PT(16), bold: true, color: C.ink }, paragraph: { spacing: { before: 240, after: 60 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: PT(14), bold: true, color: C.ink }, paragraph: { spacing: { before: 180, after: 60 }, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: PT(14), bold: true, color: C.ink }, paragraph: { spacing: { before: 120, after: 60 }, outlineLevel: 2 } },
    ],
  },
  sections: [
    { properties: { ...pageProps }, children: cover() },
    { properties: { ...pageProps, type: SectionType.NEXT_PAGE }, children: tocSection() },
    { properties: { ...pageProps, type: SectionType.NEXT_PAGE, page: { ...pageProps.page, pageNumbers: { start: 1, formatType: NumberFormat.DECIMAL } } },
      headers: { default: header }, footers: { default: footer }, children: body },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, buf);
  const nFig = Object.keys(counters).filter((k) => k.startsWith("圖")).reduce((a, k) => a + counters[k], 0);
  const nTab = Object.keys(counters).filter((k) => k.startsWith("表")).reduce((a, k) => a + counters[k], 0);
  console.log(`輸出：${path.relative(process.cwd(), OUT)}（${nTab} 個表、${nFig} 個圖：已放入 ${FIGS_USED.length}、待放 ${FIGS_TODO.length}）`);
  if (FIGS_TODO.length) console.log("待放的圖（放進 proposal/figures/manual/ 後重新產生即自動嵌入）：\n  " + FIGS_TODO.join("\n  "));
});
