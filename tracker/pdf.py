"""Build downloadable PDF documentation with ReportLab."""
import textwrap
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate, Spacer


def render_pdf(title, subtitle, sections):
    """sections: list of (heading, kind, content); kind is text | list | numbered | code."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=title, author='JosTEL Skill Track')
    ss = getSampleStyleSheet()
    body = ss['BodyText']
    h1 = ParagraphStyle('h1', parent=ss['Title'], alignment=0, fontSize=20, textColor=colors.HexColor('#0f1731'), spaceAfter=4)
    sub = ParagraphStyle('sub', parent=body, textColor=colors.HexColor('#5d6b8f'), spaceAfter=8)
    h2 = ParagraphStyle('h2', parent=ss['Heading2'], fontSize=12, textColor=colors.HexColor('#2f55e0'), spaceBefore=12, spaceAfter=4)
    code = ParagraphStyle('code', fontName='Courier', fontSize=8.5, leading=11, backColor=colors.HexColor('#0f1220'),
                          textColor=colors.HexColor('#e7ecff'), borderPadding=5, leftIndent=6, rightIndent=6, spaceAfter=5)

    flow = [Paragraph(escape(title), h1), Paragraph(escape(subtitle), sub),
            HRFlowable(width='100%', color=colors.HexColor('#d9def0'))]
    for heading, kind, content in sections:
        flow.append(Paragraph(escape(heading), h2))
        if kind == 'text':
            flow.append(Paragraph(escape(content).replace('\n', '<br/>'), body))
        elif kind in ('list', 'numbered'):
            items = [ListItem(Paragraph(escape(i), body)) for i in content]
            flow.append(ListFlowable(items, bulletType='1' if kind == 'numbered' else 'bullet', leftIndent=16))
        elif kind == 'code':
            for line in content:
                flow.append(Preformatted(textwrap.fill('$ ' + line, 88, subsequent_indent='    ', break_long_words=True), code))
        flow.append(Spacer(1, 2))
    doc.build(flow)
    return buf.getvalue()
