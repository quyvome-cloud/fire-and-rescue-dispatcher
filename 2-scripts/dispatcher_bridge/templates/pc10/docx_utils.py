"""python-docx helpers: formatting, appending page blocks, filling {placeholders}."""

import re
from xml.sax.saxutils import escape
from typing import Callable, Dict, Iterable, List, Optional

from docx.document import Document as DocumentType
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

FONT_NAME = "Times New Roman"
_PLACEHOLDER = re.compile(r"\{([a-z_0-9]+)\}")


# --- Formatting -------------------------------------------------------------
def set_run_font(run, size: float = 13, bold: bool = False, italic: bool = False, name: str = FONT_NAME) -> None:
    run.font.name = name
    rfonts = run._element.rPr.rFonts
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):   # bỏ font theme (Cambria...)
        if rfonts.get(qn(attr)) is not None:
            del rfonts.attrib[qn(attr)]
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic


def set_paragraph_spacing(paragraph, before: float = 0, after: float = 0, line_spacing: float = 1.15) -> None:
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = line_spacing


def remove_cell_borders(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        el.set(qn("w:sz"), "0")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tc_pr.append(borders)


def add_run(paragraph, text: str, size: float = 13, bold: bool = False, italic: bool = False):
    run = paragraph.add_run(text)
    set_run_font(run, size=size, bold=bold, italic=italic)
    return run


def add_text(container, text: str, *, size: float = 13, bold: bool = False, italic: bool = False,
             align=None, before: Optional[float] = None, after: Optional[float] = None,
             reuse_first: bool = False):
    """Add one formatted paragraph to a document or table cell and return it.

    ``before`` / ``after`` (points): if neither is given the paragraph keeps the style's default
    spacing; if either is given the other defaults to 0 and line spacing is set to 1.15.
    ``reuse_first``: write into the cell's existing empty first paragraph instead of adding one.
    """
    paragraph = container.paragraphs[0] if reuse_first else container.add_paragraph()
    if align is not None:
        paragraph.alignment = align
    add_run(paragraph, text, size=size, bold=bold, italic=italic)
    if before is not None or after is not None:
        set_paragraph_spacing(paragraph, before or 0, after or 0)
    return paragraph


_shape_id = 1000   # unique id for every drawing shape in the document

_FLOATING_LINE_XML = (
    '<w:drawing xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
    '<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251659264" '
    'behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1">'
    '<wp:simplePos x="0" y="0"/>'
    '<wp:positionH relativeFrom="column"><wp:align>center</wp:align></wp:positionH>'
    '<wp:positionV relativeFrom="paragraph"><wp:posOffset>{dy}</wp:posOffset></wp:positionV>'
    '<wp:extent cx="{cx}" cy="0"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
    '<wp:docPr id="{id}" name="Line {id}"/><wp:cNvGraphicFramePr/>'
    '<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
    '<wps:wsp><wps:cNvCnPr/>'
    '<wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="0"/></a:xfrm>'
    '<a:prstGeom prst="line"><a:avLst/></a:prstGeom>'
    '<a:ln w="{w}"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln></wps:spPr>'
    '<wps:bodyPr/></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing>'
)


def add_line(paragraph, width_cm: float, *, offset_cm: float = 0.6, thickness_pt: float = 0.75):
    """Attach a floating horizontal line (Word shape, "Wrap text: In front of text") to ``paragraph``.

    The line takes no space in the text flow. It is centered in the column and drawn
    ``offset_cm`` below the top of ``paragraph``; leave room for it with the paragraph's ``after`` spacing.
    """
    global _shape_id
    _shape_id += 1
    run = paragraph.add_run()
    run._r.append(parse_xml(_FLOATING_LINE_XML.format(
        cx=int(Cm(width_cm)), dy=int(Cm(offset_cm)), id=_shape_id, w=int(Pt(thickness_pt)))))
    return run


_DRAWING_NS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"'
)


def _add_floating_shape(paragraph, *, shape_xml: str, cx: int, cy: int, pos_h: str, pos_v: str,
                        behind: bool, name: str):
    """Anchor a wps shape to ``paragraph`` with no text wrapping (floats over / behind the text)."""
    global _shape_id
    _shape_id += 1
    xml = (
        f'<w:drawing {_DRAWING_NS}>'
        f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" '
        f'relativeHeight="{251659264 + _shape_id}" behindDoc="{1 if behind else 0}" locked="0" '
        f'layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>{pos_h}{pos_v}'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{_shape_id}" name="{name} {_shape_id}"/><wp:cNvGraphicFramePr/>'
        f'<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f'{shape_xml}</a:graphicData></a:graphic></wp:anchor></w:drawing>'
    )
    run = paragraph.add_run()
    run._r.append(parse_xml(xml))
    return run


def add_border_frame(paragraph, width_cm: float, height_cm: float, *, thickness_pt: float = 2.25):
    """Floating rectangle outline (no fill, behind the text) whose top-left corner is the page's
    top-left margin corner. Pass the usable page width/height (page size minus margins)."""
    cx, cy = int(Cm(width_cm)), int(Cm(height_cm))
    shape = (
        '<wps:wsp><wps:cNvSpPr/><wps:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
        f'<a:ln w="{int(Pt(thickness_pt))}"><a:solidFill><a:srgbClr val="000000"/></a:solidFill><a:miter lim="800000"/></a:ln>'
        '</wps:spPr><wps:bodyPr/></wps:wsp>'
    )
    return _add_floating_shape(
        paragraph, shape_xml=shape, cx=cx, cy=cy, behind=True, name="Border",
        pos_h='<wp:positionH relativeFrom="margin"><wp:posOffset>0</wp:posOffset></wp:positionH>',
        pos_v='<wp:positionV relativeFrom="margin"><wp:posOffset>0</wp:posOffset></wp:positionV>')


def add_corner_text_box(paragraph, text: str, *, width_cm: float = 4.0, height_cm: float = 1.0,
                        size: float = 13, bold: bool = True, italic: bool = False,
                        above: bool = True, gap_cm: float = 0.1, inset_cm: float = 0.4,
                        outline: bool = False):
    """Floating text box at the top-right corner of the page's text area, text right-aligned.

    above=True : the box sits just ABOVE the text area (outside a border frame drawn on the margin
                 edge), ``gap_cm`` above that edge. Needs top margin >= ``height_cm``.
    above=False: the box sits just INSIDE the corner, ``inset_cm`` from the edges.
    outline=True draws a thin box around the text.
    """
    cx, cy = int(Cm(width_cm)), int(Cm(height_cm))
    side = 0 if above else int(Cm(inset_cm))
    top = 0 if above else int(Cm(inset_cm))
    bottom = int(Cm(gap_cm)) if above else 0
    outline_xml = ('<a:ln w="9525"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln>'
                   if outline else '<a:ln><a:noFill/></a:ln>')
    font = (f'<w:rFonts w:ascii="{FONT_NAME}" w:hAnsi="{FONT_NAME}" w:eastAsia="{FONT_NAME}" w:cs="{FONT_NAME}"/>')
    shape = (
        '<wps:wsp><wps:cNvSpPr txBox="1"/><wps:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>{outline_xml}</wps:spPr>'
        '<wps:txbx><w:txbxContent><w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:jc w:val="right"/></w:pPr>'
        f'<w:r><w:rPr>{font}{"<w:b/>" if bold else ""}{"<w:i/>" if italic else ""}'
        f'<w:sz w:val="{int(size * 2)}"/></w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
        '</w:txbxContent></wps:txbx>'
        f'<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="{side}" tIns="{top}" rIns="{side}" '
        f'bIns="{bottom}" anchor="{"b" if above else "t"}"><a:noAutofit/></wps:bodyPr></wps:wsp>'
    )
    pos_v = (f'<wp:positionV relativeFrom="margin"><wp:posOffset>{-cy}</wp:posOffset></wp:positionV>' if above
             else '<wp:positionV relativeFrom="margin"><wp:align>top</wp:align></wp:positionV>')
    return _add_floating_shape(
        paragraph, shape_xml=shape, cx=cx, cy=cy, behind=False, name="Text Box",
        pos_h='<wp:positionH relativeFrom="margin"><wp:align>right</wp:align></wp:positionH>',
        pos_v=pos_v)


# --- Page blocks and placeholders --------------------------------------------
def _body_elements(doc: DocumentType) -> list:
    return [el for el in doc.element.body.iterchildren() if el.tag != qn("w:sectPr")]


def append_block(doc: DocumentType, builder: Callable[[DocumentType], None]) -> list:
    """Run ``builder(doc)`` and return the body elements it added."""
    before = len(_body_elements(doc))
    builder(doc)
    return _body_elements(doc)[before:]


def fill_placeholders(doc: DocumentType, elements: Iterable, values: Dict[str, str]) -> List[str]:
    """Replace ``{name}`` with values[name] inside the given elements.

    Returns the placeholder names that stayed unfilled (no value available).
    """
    paragraphs = [Paragraph(p, doc) for el in elements for p in el.iter(qn("w:p"))]
    for paragraph in paragraphs:
        for run in paragraph.runs:
            if "{" in run.text:
                run.text = _PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), run.text)
    unfilled: List[str] = []
    for paragraph in paragraphs:
        unfilled += _PLACEHOLDER.findall(paragraph.text)
    return list(dict.fromkeys(unfilled))

NBSP = "\u00a0"

def glue_last_words(doc: DocumentType, elements: Iterable) -> None:
    """Nối hai chữ cuối của mỗi đoạn bằng NBSP để dòng cuối không bao giờ chỉ còn một chữ lẻ.
    Gọi SAU fill_placeholders."""
    for el in elements:
        for p in el.iter(qn("w:p")):
            runs = [r for r in Paragraph(p, doc).runs if r.text]
            if not runs:
                continue
            for i, run in enumerate(reversed(runs)):
                text = run.text
                # run cuối: bỏ khoảng trắng thừa ở đuôi; các run trước: lấy khoảng trắng cuối cùng
                end = len(text.rstrip(" ")) if i == 0 else len(text)
                pos = text.rfind(" ", 0, end)
                if pos != -1:
                    run.text = text[:pos] + NBSP + text[pos + 1:]
                    break

# --- Highlight unfilled {placeholders} in red --------------------------------
from copy import deepcopy
from docx.shared import RGBColor
from docx.text.run import Run

_ANY_PLACEHOLDER = re.compile(r"\{[^{}]+\}")
_RED = RGBColor(0xFF, 0x00, 0x00)


def _is_text_run(r) -> bool:
    """A run made only of <w:t> text (plus its rPr) - safe to split."""
    return all(c.tag in (qn("w:rPr"), qn("w:t")) for c in r)


def _run_text(r) -> str:
    return "".join(t.text or "" for t in r.findall(qn("w:t")))


def _set_run_text(r, text: str) -> None:
    ts = r.findall(qn("w:t"))
    for t in ts[1:]:
        r.remove(t)
    t = ts[0] if ts else OxmlElement("w:t")
    if not ts:
        r.append(t)
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _paint_paragraph(p, paragraph_parent) -> int:
    """Colour every {...} in one <w:p> red, splitting runs as needed. Returns the number of placeholders."""
    runs = [r for r in p.findall(qn("w:r"))]
    # concatenated text; non-text runs act as a barrier ("\x00")
    spans, text = [], ""
    for r in runs:
        t = _run_text(r) if _is_text_run(r) else "\x00"
        spans.append((r, len(text), len(text) + len(t), t))
        text += t
    matches = [(m.start(), m.end()) for m in _ANY_PLACEHOLDER.finditer(text) if "\x00" not in m.group(0)]
    if not matches:
        return 0
    for r, a, b, t in spans:
        if not t or t == "\x00":
            continue
        cuts = {0, len(t)}
        for s, e in matches:
            for c in (s, e):
                if a < c < b:
                    cuts.add(c - a)
        cuts = sorted(cuts)
        pieces = []
        for x, y in zip(cuts, cuts[1:]):
            inside = any(s <= a + x and a + y <= e for s, e in matches)
            pieces.append((t[x:y], inside))
        if len(pieces) == 1 and not pieces[0][1]:
            continue
        anchor = r
        for k, (seg, inside) in enumerate(pieces):
            if k == 0:
                target = r
            else:
                target = deepcopy(r)
                anchor.addnext(target)
            _set_run_text(target, seg)
            if inside:
                Run(target, paragraph_parent).font.color.rgb = _RED
            anchor = target
    return len(matches)


def highlight_unfilled_placeholders(doc) -> int:
    """Colour every remaining ``{...}`` red (FF0000): body, tables (nested too), headers and footers.

    Runs are split so only the placeholder text turns red - all other font properties are kept.
    A placeholder spread over several runs is coloured in every run it touches.
    Call right before ``doc.save``. Returns the number of placeholders coloured.
    """
    roots = [doc.element.body]
    for section in doc.sections:
        for part in (section.header, section.first_page_header, section.even_page_header,
                     section.footer, section.first_page_footer, section.even_page_footer):
            if not part.is_linked_to_previous:
                roots.append(part._element)
    total = 0
    for root in roots:
        for p in list(root.iter(qn("w:p"))):
            total += _paint_paragraph(p, doc)
    return total



def set_document_default_font(doc, name: str = FONT_NAME) -> None:
    """Đặt Times New Roman làm font mặc định của cả tài liệu (docDefaults + mọi style),
    để ký tự không nằm trong run (dấu đoạn, ô trống, khoảng trắng...) cũng không rơi về Cambria/Calibri."""
    def _fix(rfonts):
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if rfonts.get(qn(attr)) is not None:
                del rfonts.attrib[qn(attr)]
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attr), name)

    styles = doc.styles.element
    defaults = styles.find(qn("w:docDefaults"))
    if defaults is not None:
        for rfonts in defaults.iter(qn("w:rFonts")):
            _fix(rfonts)
    for rfonts in styles.iter(qn("w:rFonts")):
        _fix(rfonts)
    normal = doc.styles["Normal"].element
    rpr = normal.get_or_add_rPr()
    if rpr.find(qn("w:rFonts")) is None:
        rpr.insert(0, OxmlElement("w:rFonts"))
        _fix(rpr.find(qn("w:rFonts")))
