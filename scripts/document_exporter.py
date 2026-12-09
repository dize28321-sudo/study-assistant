#!/usr/bin/env python3
"""Export a Markdown study pack to Word (.docx) or PDF. Standard library only.

docx is written directly as OOXML in a zip; PDF is rendered from print-friendly
HTML via headless Edge/Chrome. If no browser is found, the HTML is kept so the
user can print it to PDF manually.

Usage:
    python document_exporter.py study-pack.md --format docx --output study-pack.docx
    python document_exporter.py study-pack.md --format pdf --output study-pack.pdf
"""

import argparse
import html
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

# ---------------- Markdown parsing (subset: headings, tables, lists, code, paragraphs) ----------------


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_markdown(text):
    lines = text.replace("\r\n", "\n").split("\n")
    blocks = []
    paragraph = []
    i = 0

    def flush():
        if paragraph:
            blocks.append({"kind": "paragraph", "text": " ".join(paragraph).strip()})
            del paragraph[:]

    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith("```"):
            flush()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            blocks.append({"kind": "code", "text": "\n".join(code)})
        elif not stripped:
            flush()
        elif re.match(r"^#{1,6}\s+", stripped):
            flush()
            m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
            blocks.append({"kind": "heading", "level": len(m.group(1)), "text": m.group(2).strip()})
        elif (
            stripped.startswith("|")
            and i + 1 < len(lines)
            and "-" in lines[i + 1]
            and re.match(r"^\s*\|?[\s:|-]+\|?\s*$", lines[i + 1])
        ):
            flush()
            rows = [split_row(stripped)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            blocks.append({"kind": "table", "rows": rows})
            continue
        elif re.match(r"^[-*+]\s+", stripped):
            flush()
            blocks.append({"kind": "bullet", "text": re.sub(r"^[-*+]\s+", "", stripped), "ordered": False})
        elif re.match(r"^\d+[.)]\s+", stripped):
            flush()
            blocks.append({"kind": "bullet", "text": stripped, "ordered": True})
        else:
            paragraph.append(stripped)
        i += 1
    flush()
    return blocks


def inline_runs(text):
    """Split **bold** into (text, bold) runs; backticks are stripped."""
    runs = []
    for idx, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if part:
            runs.append((part.replace("`", ""), idx % 2 == 1))
    return runs or [("", False)]


# ---------------- DOCX (OOXML via zipfile) ----------------


def w_run(text, bold=False, size=21, mono=False):
    font = "Consolas" if mono else "Calibri"
    props = '<w:rFonts w:ascii="{0}" w:hAnsi="{0}" w:eastAsia="Microsoft YaHei"/>'.format(font)
    if bold:
        props += "<w:b/>"
    props += '<w:sz w:val="{0}"/><w:szCs w:val="{0}"/>'.format(size)
    return '<w:r><w:rPr>{}</w:rPr><w:t xml:space="preserve">{}</w:t></w:r>'.format(
        props, html.escape(text, quote=False)
    )


def w_paragraph(text, size=21, bold=False, indent=None):
    ppr = '<w:pPr><w:spacing w:after="120" w:line="300" w:lineRule="auto"/>'
    if indent:
        ppr += '<w:ind w:left="{}"/>'.format(indent)
    ppr += "</w:pPr>"
    runs = "".join(w_run(t, bold or b, size) for t, b in inline_runs(text))
    return "<w:p>{}{}</w:p>".format(ppr, runs)


def w_table(rows):
    borders = "".join(
        '<w:{} w:val="single" w:sz="4" w:space="0" w:color="999999"/>'.format(edge)
        for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]
    )
    parts = [
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
        "<w:tblBorders>{}</w:tblBorders></w:tblPr>".format(borders)
    ]
    for r, row in enumerate(rows):
        parts.append("<w:tr>")
        for cell in row:
            shade = '<w:shd w:val="clear" w:fill="F2F2F2"/>' if r == 0 else ""
            parts.append(
                "<w:tc><w:tcPr>{}</w:tcPr>{}</w:tc>".format(shade, w_paragraph(cell, bold=(r == 0)))
            )
        parts.append("</w:tr>")
    parts.append("</w:tbl><w:p/>")
    return "".join(parts)


HEADING_SIZES = {1: 32, 2: 28, 3: 24, 4: 22, 5: 22, 6: 22}


def export_docx(blocks, output):
    body = []
    for block in blocks:
        kind = block["kind"]
        if kind == "heading":
            body.append(w_paragraph(block["text"], size=HEADING_SIZES[block["level"]], bold=True))
        elif kind == "paragraph":
            body.append(w_paragraph(block["text"]))
        elif kind == "bullet":
            text = block["text"] if block["ordered"] else "• " + block["text"]
            body.append(w_paragraph(text, indent=360))
        elif kind == "code":
            for line in block["text"].split("\n"):
                body.append(
                    "<w:p><w:pPr><w:spacing w:after=\"0\"/></w:pPr>{}</w:p>".format(
                        w_run(line, size=18, mono=True)
                    )
                )
        elif kind == "table":
            body.append(w_table(block["rows"]))
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>{}"
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr>'
        "</w:body></w:document>"
    ).format("".join(body))
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
    print("已生成 Word：{}".format(output))


# ---------------- PDF (print HTML + headless browser) ----------------

HTML_CSS = """
@page { size: A4; margin: 18mm; }
body { font-family: 'Microsoft YaHei','PingFang SC',sans-serif; color: #222;
       line-height: 1.65; max-width: 760px; margin: 0 auto; padding: 24px; }
h1 { font-size: 24px; border-bottom: 2px solid #34558b; padding-bottom: 8px; }
h2 { font-size: 20px; color: #34558b; margin-top: 28px; }
h3 { font-size: 17px; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; }
th, td { border: 1px solid #bbb; padding: 6px 10px; text-align: left; font-size: 14px; }
th { background: #f0f3f8; }
pre { background: #f6f6f6; padding: 12px; overflow-x: auto; font-size: 13px; }
ul, ol { margin: 8px 0; }
li { margin: 4px 0; }
"""


def inline_html(text):
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    return escaped.replace("`", "")


def render_html(blocks, title):
    parts = [
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
        "<title>{}</title><style>{}</style></head><body>".format(html.escape(title), HTML_CSS),
    ]
    list_tag = None

    def close_list():
        nonlocal list_tag
        if list_tag:
            parts.append("</{}>".format(list_tag))
            list_tag = None

    for block in blocks:
        kind = block["kind"]
        if kind == "bullet":
            tag = "ol" if block["ordered"] else "ul"
            if list_tag != tag:
                close_list()
                parts.append("<{}>".format(tag))
                list_tag = tag
            parts.append("<li>{}</li>".format(inline_html(block["text"])))
            continue
        close_list()
        if kind == "heading":
            level = min(block["level"], 6)
            parts.append("<h{0}>{1}</h{0}>".format(level, inline_html(block["text"])))
        elif kind == "paragraph":
            parts.append("<p>{}</p>".format(inline_html(block["text"])))
        elif kind == "code":
            parts.append("<pre>{}</pre>".format(html.escape(block["text"])))
        elif kind == "table":
            parts.append("<table>")
            for r, row in enumerate(block["rows"]):
                tag = "th" if r == 0 else "td"
                parts.append(
                    "<tr>{}</tr>".format(
                        "".join("<{0}>{1}</{0}>".format(tag, inline_html(c)) for c in row)
                    )
                )
            parts.append("</table>")
    close_list()
    parts.append("</body></html>")
    return "".join(parts)


def find_browser():
    roots = [
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("PROGRAMFILES", ""),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    relatives = [
        r"Microsoft\Edge\Application\msedge.exe",
        r"Google\Chrome\Application\chrome.exe",
    ]
    for root in roots:
        for rel in relatives:
            path = os.path.join(root, rel) if root else ""
            if path and os.path.exists(path):
                return path
    return None


def export_pdf(blocks, title, output):
    html_path = output.with_suffix(".html")
    html_path.write_text(render_html(blocks, title), encoding="utf-8")
    browser = find_browser()
    if not browser:
        print("未找到 Edge/Chrome。已生成打印版 HTML：{}".format(html_path))
        print("用浏览器打开后打印并另存为 PDF 即可。")
        return
    cmd = [
        browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
        "--print-to-pdf={}".format(output), html_path.as_uri(),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=120)
    except (subprocess.TimeoutExpired, OSError) as exc:
        print("浏览器调用失败（{}）。请用浏览器打开 {} 手动打印为 PDF。".format(exc, html_path))
        return
    if output.exists() and output.stat().st_size > 0:
        print("已生成 PDF：{}".format(output))
    else:
        print("PDF 生成失败，请用浏览器打开 {} 后手动打印为 PDF。".format(html_path))


def main():
    parser = argparse.ArgumentParser(description="将 Markdown 学习包导出为 Word 或 PDF（仅标准库）")
    parser.add_argument("input", type=Path, help="Markdown 输入文件")
    parser.add_argument("--format", choices=["docx", "pdf"], required=True, help="导出格式")
    parser.add_argument("--output", type=Path, help="输出路径，默认为输入文件同名换后缀")
    parser.add_argument("--title", help="文档标题，默认取输入文件名")
    args = parser.parse_args()

    if not args.input.exists():
        parser.error("输入文件不存在: {}".format(args.input))
    output = args.output or args.input.with_suffix("." + args.format)
    title = args.title or args.input.stem

    text = args.input.read_text(encoding="utf-8")
    blocks = parse_markdown(text)
    if args.format == "docx":
        export_docx(blocks, output)
    else:
        export_pdf(blocks, title, output)


if __name__ == "__main__":
    main()
