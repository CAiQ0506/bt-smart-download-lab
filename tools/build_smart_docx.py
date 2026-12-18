"""Create the black-ink SimSun research supplement from its reviewed content."""
import argparse,json,re
from pathlib import Path
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT

p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
sections=json.loads((a.root/'report-content.json').read_text(encoding='utf-8'))
doc=Document();section=doc.sections[0]
section.page_width=Cm(21);section.page_height=Cm(29.7)
section.top_margin=Cm(2.1);section.bottom_margin=Cm(1.9)
section.left_margin=section.right_margin=Cm(2.2)
section.header_distance=section.footer_distance=Cm(.8)
for style in doc.styles:
    if hasattr(style,'font'):
        for border in style.element.xpath('./w:pPr/w:pBdr'):
            border.getparent().remove(border)
        style.font.name='宋体';style.font.color.rgb=RGBColor(0,0,0)
        rpr=style.element.get_or_add_rPr();fonts=rpr.find(qn('w:rFonts'))
        if fonts is None:fonts=OxmlElement('w:rFonts');rpr.insert(0,fonts)
        for key in ['ascii','hAnsi','eastAsia','cs']:fonts.set(qn('w:'+key),'宋体')
normal=doc.styles['Normal'];normal.font.size=Pt(12)
normal.paragraph_format.line_spacing=1.25;normal.paragraph_format.space_after=Pt(6)
normal.paragraph_format.first_line_indent=Pt(24)
for key,size in [('Title',20),('Heading 1',16),('Heading 2',14)]:
    st=doc.styles[key];st.font.size=Pt(size);st.font.bold=True
    st.paragraph_format.first_line_indent=Pt(0);st.paragraph_format.left_indent=Pt(0)
    st.paragraph_format.space_before=Pt(12);st.paragraph_format.space_after=Pt(7)
    st.paragraph_format.keep_with_next=True

footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
footer.paragraph_format.first_line_indent=Pt(0)
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
doc.add_paragraph('智能下载策略与性能对比研究','Title')

def words(text,style=None):
    par=doc.add_paragraph(style=style)
    par.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    for chunk in re.split(r'(`[^`]+`)',text):
        par.add_run(chunk.strip('`') if chunk.startswith('`') else chunk)
    return par
def data_table(source):
    lines=[line for line in source.splitlines() if line.strip()]
    values=[[c.strip() for c in line.strip().strip('|').split('|')] for line in lines]
    values=[row for row in values if not all(re.fullmatch(r':?-+:?',v) for v in row)]
    table=doc.add_table(rows=0,cols=len(values[0]));table.alignment=WD_TABLE_ALIGNMENT.CENTER
    table.autofit=True
    for i,row in enumerate(values):
        cells=table.add_row().cells
        for j,text in enumerate(row):
            cells[j].text=text;cells[j].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            tcpr=cells[j]._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
            for side in ['top','left','bottom','right']:
                edge=OxmlElement('w:'+side);edge.set(qn('w:val'),'single');edge.set(qn('w:sz'),'4');edge.set(qn('w:color'),'000000');borders.append(edge)
            tcpr.append(borders)
            margin=OxmlElement('w:tcMar')
            for side in ['top','bottom','left','right']:
                node=OxmlElement('w:'+side);node.set(qn('w:w'),'70');node.set(qn('w:type'),'dxa');margin.append(node)
            tcpr.append(margin)
            for par in cells[j].paragraphs:
                par.paragraph_format.first_line_indent=Pt(0);par.paragraph_format.space_after=Pt(2)
                par.paragraph_format.line_spacing=1.12
                par.paragraph_format.keep_with_next=i<len(values)-1
                par.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
                for run in par.runs:run.font.size=Pt(10.5);run.font.bold=i==0
        trpr=table.rows[-1]._tr.get_or_add_trPr()
        if i==0:trpr.append(OxmlElement('w:tblHeader'))
        trpr.append(OxmlElement('w:cantSplit'))
    after=doc.add_paragraph();after.paragraph_format.first_line_indent=Pt(0);after.paragraph_format.space_after=Pt(2)
figure_number=0
for title,paragraphs in sections:
    doc.add_paragraph(title,'Heading 1')
    paragraphs=list(paragraphs)
    if title.startswith(('三 ','四 ','六 ')):
        ti=next((i for i,v in enumerate(paragraphs) if v.startswith('|')),None)
        fi=next((i for i,v in enumerate(paragraphs) if v.startswith('![')),None)
        if ti is not None and fi is not None and ti>fi:
            tab=paragraphs.pop(ti);paragraphs.insert(fi,tab)
    for text in paragraphs:
        if text.startswith('|'):data_table(text)
        elif text.startswith('!['):
            match=re.fullmatch(r'!\[(.+)\]\((.+)\)',text);figure_number+=1
            par=doc.add_paragraph();par.alignment=WD_ALIGN_PARAGRAPH.CENTER
            par.paragraph_format.first_line_indent=Pt(0);par.paragraph_format.keep_with_next=True
            inline=par.add_run().add_picture(str(a.root/match[2]),width=Cm(16.5))
            inline._inline.docPr.set('descr',match[1])
            caption=doc.add_paragraph(f'图{figure_number}　{match[1]}')
            caption.alignment=WD_ALIGN_PARAGRAPH.CENTER;caption.paragraph_format.first_line_indent=Pt(0)
            caption.paragraph_format.space_after=Pt(7)
            for run in caption.runs:run.font.size=Pt(10.5)
        elif text.startswith('```'):
            par=doc.add_paragraph();par.paragraph_format.first_line_indent=Pt(0)
            par.paragraph_format.left_indent=Cm(.2);par.paragraph_format.line_spacing=1.1
            par.add_run('\n'.join(text.splitlines()[1:-1])).font.size=Pt(10)
        else:words(text)
a.output.parent.mkdir(parents=True,exist_ok=True);doc.save(a.output)
# Clear unused built-in theme/table text defaults as well as visible runs.
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree as E
with ZipFile(a.output) as package:parts={name:package.read(name) for name in package.namelist()}
for name,content in parts.items():
    if not(name.startswith('word/') and name.endswith('.xml')):continue
    tree=E.fromstring(content)
    for border in list(tree.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
    for color in tree.iter(qn('w:color')):
        color.attrib.clear();color.set(qn('w:val'),'000000')
    for fonts in tree.iter(qn('w:rFonts')):
        fonts.attrib.clear()
        for key in ['ascii','hAnsi','eastAsia','cs']:fonts.set(qn('w:'+key),'宋体')
    for math_font in tree.iter('{http://schemas.openxmlformats.org/officeDocument/2006/math}mathFont'):
        math_font.set('{http://schemas.openxmlformats.org/officeDocument/2006/math}val','宋体')
    for node in tree.iter():
        if node.tag.startswith('{http://schemas.openxmlformats.org/drawingml/2006/main}') and 'typeface' in node.attrib:
            node.set('typeface','宋体')
    parts[name]=E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
with ZipFile(a.output,'w',ZIP_DEFLATED) as package:
    for name,content in parts.items():package.writestr(name,content)
print(json.dumps({'output':str(a.output),'figures':figure_number},ensure_ascii=False))
