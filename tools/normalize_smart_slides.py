"""Use SimSun and black ink for all slide, chart, theme and notes text."""
import sys
from io import BytesIO
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree as E
A='http://schemas.openxmlformats.org/drawingml/2006/main'
FONT='宋体'
def tag(name):return '{'+A+'}'+name
def workbook_fonts(data):
 # Literal chart workbooks initially have no styles part. Supply an explicit
 # default so editing chart data also uses the requested family.
 S='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
 R='http://schemas.openxmlformats.org/package/2006/relationships'
 C='http://schemas.openxmlformats.org/package/2006/content-types'
 with ZipFile(BytesIO(data)) as package:parts={n:package.read(n) for n in package.namelist()}
 if 'xl/styles.xml' not in parts:
  parts['xl/styles.xml']=f'''<styleSheet xmlns="{S}"><fonts count="1"><font><sz val="11"/><color rgb="FF000000"/><name val="{FONT}"/><charset val="134"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''.encode('utf-8')
  rel=E.fromstring(parts['xl/_rels/workbook.xml.rels'])
  ids={n.get('Id') for n in rel};i=1
  while f'rId{i}' in ids:i+=1
  E.SubElement(rel,'{'+R+'}Relationship',Id=f'rId{i}',Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles',Target='styles.xml')
  parts['xl/_rels/workbook.xml.rels']=E.tostring(rel)
  ct=E.fromstring(parts['[Content_Types].xml'])
  E.SubElement(ct,'{'+C+'}Override',PartName='/xl/styles.xml',ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml')
  parts['[Content_Types].xml']=E.tostring(ct)
 for n,content in list(parts.items()):
  if not n.endswith('.xml'):continue
  tree=E.fromstring(content)
  for node in tree.iter():
   if node.tag=='{'+S+'}name' and node.getparent().tag=='{'+S+'}font':node.set('val',FONT)
   if node.tag=='{'+S+'}rFont':node.set('val',FONT)
   if node.tag=='{'+A+'}latin' or node.tag=='{'+A+'}ea' or node.tag=='{'+A+'}cs':node.set('typeface',FONT)
  parts[n]=E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
 output=BytesIO()
 with ZipFile(output,'w',ZIP_DEFLATED) as package:
  for n,content in parts.items():package.writestr(n,content)
 return output.getvalue()

with ZipFile(sys.argv[1]) as source,ZipFile(sys.argv[2],'w',ZIP_DEFLATED) as out:
 for name in source.namelist():
  data=source.read(name)
  if name.startswith('ppt/') and name.endswith('.xml'):
   tree=E.fromstring(data)
   for node in list(tree.iter()):
    if 'typeface' in node.attrib:node.set('typeface',FONT)
    if node.tag in {tag('rPr'),tag('defRPr'),tag('endParaRPr')}:
     for child in list(node):
      if child.tag in {tag(k) for k in ['solidFill','noFill','gradFill','pattFill','blipFill','grpFill']}:node.remove(child)
     fill=E.Element(tag('solidFill'));E.SubElement(fill,tag('srgbClr'),val='000000');node.insert(0,fill)
     for kind in ['latin','ea','cs']:
      font=node.find(tag(kind))
      if font is None:font=E.SubElement(node,tag(kind))
      font.set('typeface',FONT)
   data=E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)
  if name.endswith('.xlsx'):data=workbook_fonts(data)
  out.writestr(name,data)
