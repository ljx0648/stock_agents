"""Convert the latest daily brief markdown to a styled PDF report."""
import os
import re
import sys
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak, KeepTogether
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER


# ── Color palette ────────────────────────────────────────────────────────────
DARK_BG    = colors.HexColor("#0d1117")
ACCENT     = colors.HexColor("#58a6ff")
GREEN      = colors.HexColor("#3fb950")
RED        = colors.HexColor("#f85149")
YELLOW     = colors.HexColor("#d29922")
MUTED      = colors.HexColor("#8b949e")
WHITE      = colors.white
LIGHT_GRAY = colors.HexColor("#e6edf3")
TABLE_HDR  = colors.HexColor("#161b22")
TABLE_ALT  = colors.HexColor("#f6f8fa")
BORDER     = colors.HexColor("#30363d")


def build_styles():
    base = getSampleStyleSheet()

    def S(name, **kw):
        return ParagraphStyle(name, **kw)

    return {
        "h1": S("h1", fontSize=22, fontName="Helvetica-Bold",
                 textColor=ACCENT, spaceBefore=18, spaceAfter=6),
        "h2": S("h2", fontSize=15, fontName="Helvetica-Bold",
                 textColor=WHITE, spaceBefore=14, spaceAfter=4,
                 backColor=TABLE_HDR, leftIndent=6, borderPad=4),
        "h3": S("h3", fontSize=12, fontName="Helvetica-Bold",
                 textColor=ACCENT, spaceBefore=10, spaceAfter=3),
        "body": S("body", fontSize=9, fontName="Helvetica",
                  textColor=LIGHT_GRAY, leading=14, spaceAfter=4),
        "bullet": S("bullet", fontSize=9, fontName="Helvetica",
                    textColor=LIGHT_GRAY, leading=13, leftIndent=14,
                    bulletIndent=4, spaceAfter=3),
        "code": S("code", fontSize=8, fontName="Courier",
                  textColor=GREEN, backColor=TABLE_HDR, leading=12,
                  leftIndent=10, spaceAfter=4),
        "caption": S("caption", fontSize=8, fontName="Helvetica-Oblique",
                     textColor=MUTED, spaceAfter=6),
        "header_title": S("header_title", fontSize=26, fontName="Helvetica-Bold",
                           textColor=WHITE, alignment=TA_CENTER),
        "header_sub": S("header_sub", fontSize=11, fontName="Helvetica",
                        textColor=MUTED, alignment=TA_CENTER, spaceAfter=4),
    }


# ── Strip markdown decorators ─────────────────────────────────────────────────
EMOJI_RE = re.compile(
    "[\U00010000-\U0010ffff"
    "\U0001F300-\U0001F9FF"
    "☀-⛿✀-➿"
    "\U0001FA00-\U0001FA9F"
    "⌀-⏿■-◿"
    "]+", flags=re.UNICODE)

FLAG_RE = re.compile(
    "[\U0001F1E0-\U0001F1FF]{2}", flags=re.UNICODE)

def strip_emoji(text):
    text = FLAG_RE.sub("", text)
    text = EMOJI_RE.sub("", text)
    return text.strip()


def clean(text):
    """Strip markdown bold/italic/code and emojis, escape XML for ReportLab."""
    text = strip_emoji(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*",     r"\1", text)
    text = re.sub(r"`(.+?)`",       r"\1", text)
    text = re.sub(r"~~(.+?)~~",     r"\1", text)
    # XML-escape
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.strip()


def bold_clean(text):
    """Keep **bold** as <b>bold</b>, strip other markdown, escape XML."""
    text = strip_emoji(text)
    # protect bold first
    parts = re.split(r"(\*\*.+?\*\*)", text)
    result = []
    for p in parts:
        m = re.match(r"\*\*(.+?)\*\*", p)
        if m:
            inner = m.group(1).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            result.append(f"<b>{inner}</b>")
        else:
            p = re.sub(r"\*(.+?)\*", r"\1", p)
            p = re.sub(r"`(.+?)`",   r"\1", p)
            p = p.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            result.append(p)
    return "".join(result).strip()


# ── Markdown table parser ─────────────────────────────────────────────────────
def parse_md_table(lines):
    """Return list-of-lists from a markdown table block."""
    rows = []
    for line in lines:
        line = line.strip()
        if not line or set(line.replace("|", "").replace("-", "").replace(":", "").replace(" ", "")) == set():
            continue
        if re.match(r"^\|?[-:| ]+\|?$", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows.append(cells)
    return rows


def make_table(rows, styles_map, col_widths=None):
    """Build a ReportLab Table from parsed markdown rows."""
    if not rows:
        return None

    cell_style = ParagraphStyle(
        "tc", fontSize=8, fontName="Helvetica",
        textColor=LIGHT_GRAY, leading=11)
    hdr_style = ParagraphStyle(
        "th", fontSize=8, fontName="Helvetica-Bold",
        textColor=WHITE, leading=11)

    data = []
    for i, row in enumerate(rows):
        s = hdr_style if i == 0 else cell_style
        data.append([Paragraph(clean(c), s) for c in row])

    ncols = max(len(r) for r in data)
    if col_widths is None:
        page_w = letter[0] - 2 * inch
        col_widths = [page_w / ncols] * ncols

    ts = TableStyle([
        ("BACKGROUND",  (0, 0), (-1, 0),  TABLE_HDR),
        ("BACKGROUND",  (0, 1), (-1, -1), colors.HexColor("#0d1117")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.HexColor("#0d1117"), colors.HexColor("#161b22")]),
        ("GRID",        (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING",  (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN",      (0, 0), (-1, -1), "TOP"),
    ])
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(ts)
    return t


# ── Cover page ────────────────────────────────────────────────────────────────
def cover_page(story, styles, date_str):
    story.append(Spacer(1, 1.8 * inch))
    story.append(Paragraph("Daily Market Intelligence Brief", styles["header_title"]))
    story.append(Spacer(1, 0.15 * inch))
    story.append(HRFlowable(width="80%", thickness=1, color=ACCENT,
                             hAlign="CENTER"))
    story.append(Spacer(1, 0.15 * inch))
    story.append(Paragraph(date_str, styles["header_sub"]))
    story.append(Paragraph(
        "7 Specialist Agents  |  Portfolio Agent  |  Synthesized Brief",
        styles["header_sub"]))
    story.append(Spacer(1, 0.4 * inch))
    story.append(Paragraph(
        "Generated by AI Agent Team  •  Confidential",
        ParagraphStyle("disc", fontSize=9, fontName="Helvetica-Oblique",
                       textColor=MUTED, alignment=TA_CENTER)))
    story.append(PageBreak())


# ── Page decorators ───────────────────────────────────────────────────────────
def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(DARK_BG)
    canvas.rect(0, 0, letter[0], letter[1], fill=1, stroke=0)
    # footer
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(inch, 0.5 * inch, "Daily Market Intelligence Brief — Confidential")
    canvas.drawRightString(letter[0] - inch, 0.5 * inch,
                           f"Page {doc.page}")
    canvas.restoreState()


# ── Main converter ────────────────────────────────────────────────────────────
def md_to_pdf(md_path, pdf_path):
    styles = build_styles()
    story = []

    with open(md_path, encoding="utf-8") as f:
        raw = f.read()

    # Extract date from filename or first line
    m = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(md_path))
    date_str = m.group(1) if m else datetime.now().strftime("%Y-%m-%d")
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        date_display = dt.strftime("%A, %B %d, %Y")
    except Exception:
        date_display = date_str

    cover_page(story, styles, date_display)

    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]

        # H1
        if line.startswith("# ") and not line.startswith("## "):
            text = clean(line[2:])
            if text and "daily market" not in text.lower():
                story.append(Paragraph(text, styles["h1"]))
                story.append(HRFlowable(width="100%", thickness=0.5,
                                        color=ACCENT))
            i += 1
            continue

        # H2
        if line.startswith("## "):
            story.append(Spacer(1, 6))
            story.append(Paragraph(clean(line[3:]), styles["h2"]))
            i += 1
            continue

        # H3
        if line.startswith("### "):
            story.append(Paragraph(clean(line[4:]), styles["h3"]))
            i += 1
            continue

        # Markdown table
        if line.strip().startswith("|") and i + 1 < len(lines):
            table_lines = []
            while i < len(lines) and (lines[i].strip().startswith("|") or
                                       re.match(r"^\s*\|?[-:| ]+\|?\s*$", lines[i])):
                table_lines.append(lines[i])
                i += 1
            rows = parse_md_table(table_lines)
            if rows:
                t = make_table(rows, styles)
                if t:
                    story.append(t)
                    story.append(Spacer(1, 6))
            continue

        # Bullet / blockquote
        if line.startswith("- ") or line.startswith("* ") or line.startswith("> "):
            prefix = "- " if (line.startswith("- ") or line.startswith("* ")) else "> "
            text = bold_clean(line[len(prefix):])
            if text:
                story.append(Paragraph(f"• {text}", styles["bullet"]))
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^-{3,}$", line.strip()) or re.match(r"^\*{3,}$", line.strip()):
            story.append(Spacer(1, 4))
            story.append(HRFlowable(width="100%", thickness=0.3, color=BORDER))
            story.append(Spacer(1, 4))
            i += 1
            continue

        # Code block
        if line.startswith("```"):
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            if code_lines:
                code_text = clean("\n".join(code_lines))
                story.append(Paragraph(code_text.replace("\n", "<br/>"),
                                       styles["code"]))
            continue

        # Normal paragraph
        stripped = line.strip()
        if stripped:
            story.append(Paragraph(bold_clean(stripped), styles["body"]))
        elif story and not isinstance(story[-1], Spacer):
            story.append(Spacer(1, 4))

        i += 1

    # Build PDF
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=0.85 * inch,
        bottomMargin=0.75 * inch,
        title="Daily Market Intelligence Brief",
        author="AI Agent Team",
    )
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"PDF saved: {pdf_path}")


if __name__ == "__main__":
    outputs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")
    # Find the most recent brief
    briefs = sorted(
        [f for f in os.listdir(outputs_dir) if f.startswith("brief_") and f.endswith(".md")],
        reverse=True
    )
    if not briefs:
        print("No brief found in outputs/")
        sys.exit(1)

    md_file = os.path.join(outputs_dir, briefs[0])
    pdf_file = md_file.replace(".md", ".pdf")
    print(f"Converting: {md_file}")
    md_to_pdf(md_file, pdf_file)
