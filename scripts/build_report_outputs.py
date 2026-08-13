"""Build DOCX and PDF reports from Markdown report files."""
import csv
from html import escape
from pathlib import Path
import os
import re

from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage, SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from PIL import Image as PILImage


ROOT = Path(__file__).resolve().parents[1]
REPORTS = [
    ROOT / "reports" / "reproduction_report.md",
    ROOT / "reports" / "final_reproduction_report.md",
]
REPORT_TITLE = "涨停板事件研报复现"
LATIN_FONT = "Times New Roman"
BODY_FONT = "宋体"
HEADING_FONT = "黑体"
CODE_FONT = "Consolas"
BODY_COLOR = RGBColor(0x22, 0x22, 0x22)
MUTED_COLOR = RGBColor(0x55, 0x55, 0x55)
HEADER_FILL = "EDEDED"
ROW_FILL = "F7F7F7"
TABLE_BORDER = "777777"
BODY_LINE_SPACING_PT = 20
BODY_FONT_SIZE_PT = 12
BODY_FIRST_LINE_INDENT_CM = 0.74
TABLE_WIDTH_CM = 15.6
MAX_IMAGE_WIDTH_CM = 15.2
MAX_IMAGE_HEIGHT_CM = 13.8


def strip_inline(text: str) -> str:
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.*?)(?<!\*)\*(?!\*)", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = text.replace("✅", "[PASS]")
    if text.startswith("资料来源："):
        text = text.rstrip("。")
    return text


def clean_inline(text: str) -> str:
    return strip_inline(text)


def iter_inline_runs(text: str):
    text = text.replace("✅", "[PASS]")
    pos = 0
    for match in re.finditer(r"\*\*(.*?)\*\*", text):
        if match.start() > pos:
            yield strip_inline(text[pos:match.start()]), False
        yield strip_inline(match.group(1)), True
        pos = match.end()
    if pos < len(text):
        yield strip_inline(text[pos:]), False


def add_docx_inline_runs(
    paragraph,
    text: str,
    size_pt: float = BODY_FONT_SIZE_PT,
    *,
    base_bold: bool = False,
    latin: str = LATIN_FONT,
    east_asia: str = BODY_FONT,
    color: RGBColor = BODY_COLOR,
):
    added = False
    for segment, is_bold in iter_inline_runs(text):
        if not segment:
            continue
        run = paragraph.add_run(segment)
        set_docx_run_font(
            run,
            size_pt,
            bold=base_bold or is_bold,
            latin=latin,
            east_asia=east_asia,
            color=color,
        )
        added = True
    if not added:
        run = paragraph.add_run("")
        set_docx_run_font(run, size_pt, bold=base_bold, latin=latin, east_asia=east_asia, color=color)


def parse_markdown(lines, base_dir: Path):
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\n")
        if not line.strip():
            i += 1
            continue
        if re.fullmatch(r"-{3,}", line.strip()):
            i += 1
            continue
        if line.startswith(">"):
            blocks.append(("quote", line.lstrip(">").strip()))
            i += 1
            continue
        if line.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows = []
            for row in table_lines:
                cells = [strip_inline(c.strip()) for c in row.strip("|").split("|")]
                if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    continue
                rows.append(cells)
            if rows:
                blocks.append(("table", rows))
            continue
        image_match = re.fullmatch(r"!\[(.*?)\]\((.*?)\)", line.strip())
        if image_match:
            image_path = resolve_report_path(image_match.group(2).strip(), base_dir)
            blocks.append(("image", (strip_inline(image_match.group(1)), image_path)))
            i += 1
            continue
        if line.startswith("# "):
            blocks.append(("h1", strip_inline(line[2:].strip())))
        elif line.startswith("## "):
            blocks.append(("h2", strip_inline(line[3:].strip())))
        elif line.startswith("### "):
            blocks.append(("h3", strip_inline(line[4:].strip())))
        elif line.startswith("- "):
            blocks.append(("bullet", line[2:].strip()))
        elif re.match(r"^\d+\.\s+", line):
            blocks.append(("number", re.sub(r"^\d+\.\s+", "", line).strip()))
        else:
            blocks.append(("p", line.strip()))
        i += 1
    return blocks


def resolve_report_path(path_text: str | Path, base_dir: Path):
    path = Path(path_text)
    if not path.is_absolute():
        path = base_dir / path
    return path


def display_width_cm(image_path: Path, max_width_cm: float = MAX_IMAGE_WIDTH_CM, max_height_cm: float = MAX_IMAGE_HEIGHT_CM) -> float:
    with PILImage.open(image_path) as img:
        width_px, height_px = img.size
    if not width_px or not height_px:
        return max_width_cm
    height_limited_width = max_height_cm * width_px / height_px
    return min(max_width_cm, height_limited_width)


def set_docx_run_font(
    run,
    size_pt: float = 10.5,
    *,
    bold: bool = False,
    latin: str = LATIN_FONT,
    east_asia: str = BODY_FONT,
    color: RGBColor = BODY_COLOR,
):
    run.bold = bold
    run.font.size = Pt(size_pt)
    run.font.name = latin
    run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), latin)
    rfonts.set(qn("w:hAnsi"), latin)
    rfonts.set(qn("w:eastAsia"), east_asia)


def set_style_font(style, size_pt: float, *, latin: str = LATIN_FONT, east_asia: str = BODY_FONT):
    style.font.name = latin
    style.font.size = Pt(size_pt)
    style.font.color.rgb = BODY_COLOR
    rpr = style._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), latin)
    rfonts.set(qn("w:hAnsi"), latin)
    rfonts.set(qn("w:eastAsia"), east_asia)


def enable_update_fields(doc: Document):
    settings = doc.settings.element
    existing = settings.find(qn("w:updateFields"))
    if existing is None:
        existing = OxmlElement("w:updateFields")
        settings.append(existing)
    existing.set(qn("w:val"), "true")


def add_toc_field(doc: Document):
    title = doc.add_paragraph("目录", style="Heading 1")
    set_paragraph_format(title, alignment=WD_ALIGN_PARAGRAPH.LEFT, before=8, after=8, exact_line=22)
    for run in title.runs:
        set_docx_run_font(run, 14.5, bold=True, east_asia=HEADING_FONT)

    p = doc.add_paragraph()
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.LEFT, after=8, exact_line=18)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), r'TOC \o "1-3" \h \z \u')
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "目录域：在 Word 中打开后按 Ctrl+A、F9 更新。"
    run.append(text)
    fld.append(run)
    p._p.append(fld)


def add_page_break(doc: Document):
    p = doc.add_paragraph()
    run = p.add_run()
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    run._r.append(br)


def looks_like_caption(text: str) -> bool:
    return bool(re.match(r"^(表|图)\s*\d+\s*[:：]", text.strip()))


def parse_caption_text(text: str):
    match = re.match(r"^(表|图)\s*(\d+)\s*[:：]\s*(.*?)\s*$", text.strip())
    if not match:
        return None
    return match.group(1), int(match.group(2)), match.group(3)


def is_source_note(text: str) -> bool:
    return text.strip().startswith("资料来源：")


def add_caption_paragraph(doc: Document, text: str, styles, *, keep_with_next: bool = False):
    caption = doc.add_paragraph(text)
    caption.style = styles["Caption"]
    caption.paragraph_format.keep_with_next = keep_with_next
    set_paragraph_format(caption, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=5, exact_line=15)
    for run in caption.runs:
        set_docx_run_font(run, 10.5, bold=True, color=BODY_COLOR)
    return caption


def add_source_note(doc: Document, text: str):
    p = doc.add_paragraph(strip_inline(text))
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=6, exact_line=14)
    for run in p.runs:
        set_docx_run_font(run, 9.5, color=MUTED_COLOR)
        run.italic = True
    return p


def add_horizontal_rule(doc: Document):
    p = doc.add_paragraph()
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, before=4, after=12, exact_line=8)
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "10")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def add_cover_page(doc: Document, title: str, lead_lines: list[str]):
    for _ in range(5):
        doc.add_paragraph()

    p = doc.add_paragraph()
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=8, exact_line=30)
    run = p.add_run(title)
    set_docx_run_font(run, 24, bold=True, east_asia=HEADING_FONT)

    subtitle = lead_lines[0] if lead_lines else "量化研究复现"
    p = doc.add_paragraph()
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=12, exact_line=20)
    run = p.add_run(subtitle)
    set_docx_run_font(run, 15, east_asia=HEADING_FONT, color=MUTED_COLOR)

    add_horizontal_rule(doc)

    rows = []
    for line in lead_lines[1:]:
        if "：" in line:
            left, right = line.split("：", 1)
            rows.append((left.strip(), right.strip()))
    if not rows:
        rows = [("报告类型", "课程项目报告")]

    table = doc.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    for left, right in rows:
        cells = table.add_row().cells
        set_cell_shading(cells[0], "EEEEEE")
        set_cell_shading(cells[1], "FAFAFA")
        for cell in cells:
            set_cell_borders(cell)
            set_cell_margins(cell, top=90, bottom=90, start=90, end=90)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p0 = cells[0].paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r0 = p0.add_run(left)
        set_docx_run_font(r0, 11, bold=True, east_asia=HEADING_FONT)
        p1 = cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r1 = p1.add_run(right)
        set_docx_run_font(r1, 11)

    for _ in range(6):
        doc.add_paragraph()

    p = doc.add_paragraph()
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=0, exact_line=18)
    run = p.add_run("课程项目报告")
    set_docx_run_font(run, 12, color=MUTED_COLOR)
    add_page_break(doc)


def add_navigation_page(doc: Document):
    p = doc.add_paragraph()
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=12, exact_line=24)
    run = p.add_run("目录")
    set_docx_run_font(run, 18, bold=True, east_asia=HEADING_FONT)

    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(1.0)
    p.paragraph_format.right_indent = Cm(1.0)
    set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.LEFT, after=8, exact_line=18)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), r'TOC \o "1-3" \h \z \u')
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "目录将在打开文档时自动更新。"
    run.append(text)
    fld.append(run)
    p._p.append(fld)
    add_page_break(doc)


def set_paragraph_format(
    paragraph,
    *,
    alignment=WD_ALIGN_PARAGRAPH.JUSTIFY,
    first_line: bool = False,
    before: float = 0,
    after: float = 6,
    exact_line: float | None = BODY_LINE_SPACING_PT,
):
    fmt = paragraph.paragraph_format
    paragraph.alignment = alignment
    fmt.first_line_indent = Cm(BODY_FIRST_LINE_INDENT_CM) if first_line else None
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    if exact_line is not None:
        fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        fmt.line_spacing = Pt(exact_line)


def add_bottom_border(paragraph, color: str = TABLE_BORDER):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=72, start=72, bottom=72, end=72):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.find(qn("w:tcMar"))
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, value in {"top": top, "start": start, "bottom": bottom, "end": end}.items():
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_borders(cell, color: str = TABLE_BORDER, size: str = "5"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)


def set_table_borders(table, color: str = TABLE_BORDER, size: str = "6"):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)


def add_docx_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run("第 ")
    set_docx_run_font(run, 9.5, color=MUTED_COLOR)

    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")

    field_run = paragraph.add_run()
    set_docx_run_font(field_run, 9.5, color=MUTED_COLOR)
    field_run._r.append(begin)
    field_run._r.append(instr)
    field_run._r.append(end)

    run = paragraph.add_run(" 页")
    set_docx_run_font(run, 9.5, color=MUTED_COLOR)


def add_docx_header_footer(section):
    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.paragraph_format.space_after = Pt(0)
    run = header.add_run(REPORT_TITLE)
    set_docx_run_font(run, 9.5, color=MUTED_COLOR)

    footer = section.footer.paragraphs[0]
    add_docx_page_number(footer)


def build_docx(blocks, docx_path):
    doc = Document()
    enable_update_fields(doc)
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.4)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.55)
    section.right_margin = Cm(2.55)
    add_docx_header_footer(section)

    styles = doc.styles
    set_style_font(styles["Normal"], BODY_FONT_SIZE_PT)
    set_style_font(styles["Title"], 20, east_asia=HEADING_FONT)
    set_style_font(styles["Heading 1"], 14.5, east_asia=HEADING_FONT)
    set_style_font(styles["Heading 2"], 12.5, east_asia=HEADING_FONT)
    set_style_font(styles["Heading 3"], 11.5, east_asia=HEADING_FONT)
    set_style_font(styles["Caption"], 9.5)

    cover_title = REPORT_TITLE
    lead_lines: list[str] = []
    body_start = 0
    for idx, (kind, value) in enumerate(blocks):
        if kind == "h1":
            cover_title = value
            continue
        if kind == "quote":
            lead_lines.append(value)
            continue
        if kind == "h2":
            body_start = idx
            break
    else:
        body_start = 0

    add_cover_page(doc, cover_title, lead_lines)
    add_navigation_page(doc)

    pending_table_caption = None
    pending_figure_caption = None

    for kind, value in blocks[body_start:]:
        plain_value = strip_inline(value) if isinstance(value, str) else value
        if kind == "p" and looks_like_caption(plain_value):
            caption = parse_caption_text(plain_value)
            if caption:
                cap_kind, number, title = caption
                if cap_kind == "表":
                    pending_table_caption = f"表 {number}：{title}"
                else:
                    pending_figure_caption = f"图 {number}：{title}"
                continue

        if kind == "h1":
            p = doc.add_paragraph(value)
            set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=12, exact_line=26)
            for run in p.runs:
                set_docx_run_font(run, 20, bold=True, east_asia=HEADING_FONT)
        elif kind == "h2":
            p = doc.add_paragraph(value, style="Heading 1")
            set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.LEFT, before=10, after=7, exact_line=22)
            for run in p.runs:
                set_docx_run_font(run, 14.5, bold=True, east_asia=HEADING_FONT)
        elif kind == "h3":
            p = doc.add_paragraph(value, style="Heading 2")
            set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.LEFT, before=6, after=5, exact_line=20)
            for run in p.runs:
                set_docx_run_font(run, 12.5, bold=True, east_asia=HEADING_FONT)
        elif kind == "bullet":
            p = doc.add_paragraph(style="List Bullet")
            set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.JUSTIFY, after=4, exact_line=BODY_LINE_SPACING_PT)
            add_docx_inline_runs(p, value)
        elif kind == "number":
            p = doc.add_paragraph(style="List Number")
            set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.JUSTIFY, after=4, exact_line=BODY_LINE_SPACING_PT)
            add_docx_inline_runs(p, value)
        elif kind == "quote":
            p = doc.add_paragraph()
            set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=6, exact_line=18)
            add_docx_inline_runs(p, value, 10, color=MUTED_COLOR)
        elif kind == "table":
            if pending_table_caption:
                add_caption_paragraph(doc, pending_table_caption, styles, keep_with_next=True)
                pending_table_caption = None
            max_cols = max(len(row) for row in value)
            table = doc.add_table(rows=len(value), cols=max_cols)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False
            set_table_borders(table)
            col_width = Cm(TABLE_WIDTH_CM / max_cols)
            for r, row in enumerate(value):
                for c in range(max_cols):
                    cell = table.cell(r, c)
                    cell.width = col_width
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    set_cell_borders(cell)
                    set_cell_margins(cell)
                    if r == 0:
                        set_cell_shading(cell, HEADER_FILL)
                    elif r % 2 == 0:
                        set_cell_shading(cell, ROW_FILL)
                    cell.text = row[c] if c < len(row) else ""
                    for p in cell.paragraphs:
                        p.paragraph_format.keep_together = False
                        p.paragraph_format.keep_with_next = False
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if r == 0 else WD_ALIGN_PARAGRAPH.JUSTIFY
                        p.paragraph_format.space_before = Pt(0)
                        p.paragraph_format.space_after = Pt(0)
                        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
                        p.paragraph_format.line_spacing = Pt(13.5)
                        for run in p.runs:
                            set_docx_run_font(
                                run,
                                8.5 if max_cols >= 5 else 9,
                                bold=(r == 0),
                                east_asia=HEADING_FONT if r == 0 else BODY_FONT,
                            )
        elif kind == "image":
            alt_text, image_path = value
            if image_path.exists():
                width_cm = display_width_cm(image_path)
                p = doc.add_paragraph()
                set_paragraph_format(p, alignment=WD_ALIGN_PARAGRAPH.CENTER, after=3, exact_line=None)
                p.paragraph_format.keep_together = True
                p.add_run().add_picture(str(image_path), width=Cm(width_cm))
                figure_caption = pending_figure_caption or (f"图：{alt_text}" if alt_text else "")
                pending_figure_caption = None
                if figure_caption:
                    add_caption_paragraph(doc, figure_caption, styles)
        else:
            if kind == "p" and is_source_note(value):
                add_source_note(doc, value)
            else:
                p = doc.add_paragraph()
                set_paragraph_format(p, first_line=True)
                add_docx_inline_runs(p, value)
    doc.save(docx_path)


def register_chinese_font():
    # Font search order: $REPORT_CJK_FONT override first, then common Windows /
    # macOS / Linux CJK font paths. First existing font wins.
    candidates = []
    env_font = os.environ.get("REPORT_CJK_FONT")
    if env_font:
        candidates.append(Path(env_font))
    candidates += [
        Path(r"C:\Windows\Fonts\simsun.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ]
    for font_path in candidates:
        if font_path.exists():
            pdfmetrics.registerFont(TTFont("ReportCJK", str(font_path)))
            return "ReportCJK"
    return "Helvetica"


def pdf_paragraph(text, style):
    chunks = []
    for segment, is_bold in iter_inline_runs(text):
        safe = escape(segment)
        chunks.append(f"<b>{safe}</b>" if is_bold else safe)
    return Paragraph("".join(chunks), style)


def build_pdf(blocks, pdf_path):
    font = register_chinese_font()
    base = getSampleStyleSheet()
    styles = {
        "h1": ParagraphStyle("h1", parent=base["Title"], fontName=font, fontSize=18, leading=24, alignment=TA_CENTER, spaceAfter=12, textColor=colors.black),
        "h2": ParagraphStyle("h2", parent=base["Heading1"], fontName=font, fontSize=13, leading=18, alignment=TA_LEFT, spaceBefore=10, spaceAfter=7, textColor=colors.black),
        "h3": ParagraphStyle("h3", parent=base["Heading2"], fontName=font, fontSize=11.5, leading=16, alignment=TA_LEFT, spaceBefore=6, spaceAfter=5, textColor=colors.black),
        "p": ParagraphStyle("p", parent=base["BodyText"], fontName=font, fontSize=BODY_FONT_SIZE_PT, leading=BODY_LINE_SPACING_PT, firstLineIndent=BODY_FIRST_LINE_INDENT_CM * cm, alignment=TA_JUSTIFY, spaceAfter=5, textColor=colors.HexColor("#222222")),
        "table": ParagraphStyle("table", parent=base["BodyText"], fontName=font, fontSize=7.5, leading=10.5, alignment=TA_CENTER, spaceAfter=0, textColor=colors.HexColor("#222222")),
        "bullet": ParagraphStyle("bullet", parent=base["BodyText"], fontName=font, fontSize=BODY_FONT_SIZE_PT, leading=BODY_LINE_SPACING_PT, leftIndent=14, firstLineIndent=-8, alignment=TA_JUSTIFY, spaceAfter=3, textColor=colors.HexColor("#222222")),
        "quote": ParagraphStyle("quote", parent=base["BodyText"], fontName=font, fontSize=9.5, leading=14, alignment=TA_CENTER, textColor=colors.HexColor("#555555"), spaceAfter=5),
        "caption": ParagraphStyle("caption", parent=base["BodyText"], fontName=font, fontSize=8.5, leading=12, alignment=TA_CENTER, textColor=colors.HexColor("#555555"), spaceAfter=6),
    }
    story = []
    for kind, value in blocks:
        if kind == "table":
            data = [[pdf_paragraph(cell, styles["table"]) for cell in row] for row in value]
            max_cols = max(len(row) for row in data)
            for row in data:
                while len(row) < max_cols:
                    row.append(pdf_paragraph("", styles["table"]))
            col_width = (A4[0] - 5.1 * cm) / max_cols
            table = Table(data, colWidths=[col_width] * max_cols, repeatRows=1)
            table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDEDED")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F7F7")]),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#555555")),
                ("INNERGRID", (0, 0), (-1, -1), 0.55, colors.HexColor("#666666")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.HexColor("#555555")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]))
            story.extend([table, Spacer(1, 6)])
        elif kind in ("h1", "h2", "h3"):
            story.append(pdf_paragraph(value, styles[kind]))
        elif kind in ("bullet", "number"):
            prefix = "- " if kind == "bullet" else ""
            story.append(pdf_paragraph(prefix + value, styles["bullet"]))
        elif kind == "quote":
            story.append(pdf_paragraph(value, styles["quote"]))
        elif kind == "image":
            alt_text, image_path = value
            if image_path.exists():
                img = RLImage(str(image_path))
                max_width = MAX_IMAGE_WIDTH_CM * cm
                max_height = MAX_IMAGE_HEIGHT_CM * cm
                scale = min(max_width / img.imageWidth, max_height / img.imageHeight, 1)
                img.drawWidth = img.imageWidth * scale
                img.drawHeight = img.imageHeight * scale
                img.hAlign = "CENTER"
                story.append(img)
                if alt_text:
                    story.append(pdf_paragraph(alt_text, styles["caption"]))
        else:
            story.append(pdf_paragraph(value, styles["p"]))

    def draw_page_frame(canvas, doc):
        canvas.saveState()
        canvas.setFont(font, 8.5)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawRightString(A4[0] - 2.55 * cm, A4[1] - 1.25 * cm, REPORT_TITLE)
        canvas.line(2.55 * cm, 1.45 * cm, A4[0] - 2.55 * cm, 1.45 * cm)
        page_text = f"第 {canvas.getPageNumber()} 页"
        canvas.drawCentredString(A4[0] / 2, 1.05 * cm, page_text)
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        rightMargin=2.55 * cm,
        leftMargin=2.55 * cm,
        topMargin=2.4 * cm,
        bottomMargin=2.2 * cm,
    )
    doc.build(story, onFirstPage=draw_page_frame, onLaterPages=draw_page_frame)


def parse_percent_text(value: str | float | int | None):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("about", "").replace("+", "").replace("%", "").strip()
    return float(text)


def read_csv_by_key(path: Path, key_column: str):
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return {row[key_column]: row for row in csv.DictReader(f)}


def add_bar_labels(ax, bars, *, suffix: str = "%"):
    x_min, x_max = ax.get_xlim()
    span = x_max - x_min
    for bar in bars:
        width = bar.get_width()
        y = bar.get_y() + bar.get_height() / 2
        ha = "left" if width >= 0 else "right"
        offset = span * 0.015 if width >= 0 else -span * 0.015
        ax.text(width + offset, y, f"{width:.2f}{suffix}", va="center", ha=ha, fontsize=8.5)


def build_core_result_summary_figure():
    summary = read_csv_by_key(ROOT / "tables" / "reproduction_summary.csv", "Metric")
    comparison = read_csv_by_key(ROOT / "tables" / "table_original_vs_reproduction.csv", "metric")
    output_path = ROOT / "figures" / "fig00_core_result_summary.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    def summary_pair(metric: str):
        row = summary[metric]
        return parse_percent_text(row["Original"]), parse_percent_text(row["Reproduced"])

    def comparison_pair(metric: str):
        row = comparison[metric]
        return float(row["original_value"]) * 100, float(row["reproduction_value"]) * 100

    event_labels = ["涨停5日CAAR", "跌停5日CAAR", "政策前5日CAAR", "政策后5日CAAR"]
    event_values = [
        summary_pair("Up open-board 5d CAAR"),
        summary_pair("Down open-board 5d CAAR"),
        comparison_pair("policy_pre_caar_5d"),
        comparison_pair("policy_post_caar_5d"),
    ]
    factor_labels = ["HS300 MOM1 RankIC", "HS300 MOM1多空年化"]
    factor_values = [
        summary_pair("Derived HS300 MOM1 RankIC"),
        comparison_pair("hs300_mom1_long_short_ann_ret"),
    ]

    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(11.2, 5.2),
        dpi=180,
        gridspec_kw={"width_ratios": [1.25, 1.0]},
        constrained_layout=True,
    )
    colors_pair = ("#5B7DB1", "#D08C60")

    for ax, labels, values, title, xlim in [
        (axes[0], event_labels, event_values, "事件研究与政策比较", (-1.55, 0.35)),
        (axes[1], factor_labels, factor_values, "因子复现", (0, 24)),
    ]:
        y = list(range(len(labels)))
        original = [v[0] for v in values]
        reproduced = [v[1] for v in values]
        bar_h = 0.34
        bars_original = ax.barh([i - bar_h / 2 for i in y], original, height=bar_h, label="原研报", color=colors_pair[0])
        bars_reproduced = ax.barh([i + bar_h / 2 for i in y], reproduced, height=bar_h, label="本文复现", color=colors_pair[1])
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=10)
        ax.invert_yaxis()
        ax.axvline(0, color="#444444", linewidth=0.8)
        ax.set_xlim(*xlim)
        ax.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.35)
        ax.set_title(title, fontsize=13, fontweight="bold", pad=10)
        add_bar_labels(ax, bars_original)
        add_bar_labels(ax, bars_reproduced)
        for spine in ("top", "right", "left"):
            ax.spines[spine].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", labelsize=9)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.02), fontsize=10)
    fig.suptitle("核心复现指标对照总览", fontsize=15, fontweight="bold", y=1.08)
    fig.text(0.5, -0.02, "资料来源：本文复现；单位均为百分比。", ha="center", fontsize=9, color="#555555")
    fig.savefig(output_path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    build_core_result_summary_figure()
    for md_path in REPORTS:
        if not md_path.exists():
            continue
        blocks = parse_markdown(md_path.read_text(encoding="utf-8").splitlines(), md_path.parent)
        docx_path = md_path.with_suffix(".docx")
        # Canonical public PDF name (tracked); DOCX stays local-only.
        pdf_path = ROOT / "reports" / "price_limit_event_study_reproduction.pdf"
        build_docx(blocks, docx_path)
        build_pdf(blocks, pdf_path)
        print(f"Wrote {docx_path}")
        print(f"Wrote {pdf_path}")


if __name__ == "__main__":
    main()
