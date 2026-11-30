"""Read-only OOXML baseline: additions are allowed; inherited content is frozen."""
from hashlib import sha256
from pathlib import Path
import re
from zipfile import BadZipFile

from docx import Document
from docx.oxml.ns import qn
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError


def signature(node):
    """Compare semantic XML, ignoring editor revision IDs and namespace spelling."""
    if node is None:
        return None
    attrs = tuple(sorted((k, v) for k, v in node.attrib.items()
                         if not k.startswith(qn('w:rsid'))))
    return (node.tag, attrs, node.text if node.tag in {qn('w:t'), qn('w:instrText')} else None,
            tuple(signature(c) for c in node if c.tag not in {qn('w:bookmarkStart'),qn('w:bookmarkEnd')}))


def text(node):
    return ''.join(n.text or '' for n in node.iter(qn('w:t')))


def formatted_text(node):
    """Per-character run formatting protects a fixed label before a filled value."""
    return [(ch,signature(run.find(qn('w:rPr'))))
            for run in node.iter(qn('w:r')) for ch in text(run)]


def compare(candidate, template):
    """Return evidence plus internal candidate nodes inherited from the template.

    Nonempty template paragraphs and tables must occur in source order. Empty
    table cells are fill slots; nonempty cells and all row/cell geometry remain
    frozen. There is deliberately no automatic placeholder/substring exemption.
    """
    try:
        base = Document(template) if isinstance(template, (str, Path)) else template
    except (OSError, ValueError, KeyError, PackageNotFoundError, BadZipFile, XMLSyntaxError) as error:
        return ({'status':'failed','errors':[{'code':'template_baseline_diff',
                 'kind':'template_unreadable','detail':str(error)}]},set(),set())
    errors, frozen, tables = [], set(), set()

    def fail(kind, **detail):
        errors.append({'code': 'template_baseline_diff', 'kind': kind, **detail})

    default_tags={n.tag for root in (base.styles.element,candidate.styles.element)
                  for n in root if n.tag!=qn('w:style')}
    for tag in sorted(default_tags):
        originals=[n for n in base.styles.element if n.tag==tag]
        matches=[n for n in candidate.styles.element if n.tag==tag]
        if [signature(n) for n in originals]!=[signature(n) for n in matches]:
            fail('style_defaults',element=tag.split('}')[-1])
    for style in base.styles:
        matches=[s for s in candidate.styles if s.style_id==style.style_id]
        if len(matches)!=1 or signature(style.element) != signature(matches[0].element):
            fail('style', style_id=style.style_id, name=style.name)
    # Freeze complete original numbering definitions, including indirect bindings.
    for node in base.part.numbering_part.element:
        key = 'numId' if node.tag == qn('w:num') else 'abstractNumId'
        identifier = node.get(qn('w:' + key))
        matches = [n for n in candidate.part.numbering_part.element
                   if n.tag == node.tag and n.get(qn('w:' + key)) == identifier]
        if len(matches) != 1 or signature(node) != signature(matches[0]):
            fail('numbering', identifier=identifier, element=node.tag.split('}')[-1])

    children = list(candidate.element.body)
    cursor = 0
    for index, node in enumerate(base.element.body):
        if node.tag == qn('w:sectPr'):
            if signature(node) != signature(candidate.element.body.sectPr):
                fail('section_properties', template_index=index)
            continue
        if node.tag == qn('w:p'):
            # Empty placeholders may be filled, but original empty paragraphs
            # that remain are frozen too. Do not consume arbitrary new content.
            if not text(node).strip() and not node.xpath('.//w:drawing|.//w:pict|.//w:fldChar|.//w:instrText|.//w:sectPr'):
                if cursor < len(children) and signature(node) == signature(children[cursor]):
                    frozen.add(children[cursor]); cursor += 1
                continue
            found = next((i for i in range(cursor, len(children))
                          if children[i].tag == node.tag and
                          ((text(node).strip() and text(children[i]) == text(node)) or
                           (not text(node).strip() and signature(children[i])==signature(node)))), None)
            if found is None:
                fail('paragraph_missing_or_changed', template_index=index, text=text(node)[:100])
                continue
            other = children[found]; cursor = found + 1; frozen.add(other)
            if signature(node) != signature(other):
                fail('paragraph_format', template_index=index, text=text(node)[:100])
        elif node.tag == qn('w:tbl'):
            rows = node.findall(qn('w:tr'))
            # Anchor by the first nonempty row, never by grid width alone.
            anchor = next((text(r) for r in rows if text(r).strip()
                           and not any(re.fullmatch(r'(?:项目单位|项目名称)[：:]',text(c)) for c in r.findall(qn('w:tc')))), '')
            found = next((i for i in range(cursor, len(children)) if children[i].tag == node.tag
                          and any(text(r) == anchor for r in children[i].findall(qn('w:tr')))), None)
            if found is None:
                fail('table_missing_or_changed', template_index=index, header=anchor[:100]); continue
            cursor=found+1
            # Every replicated template table inherits the same frozen skeleton.
            fixed_rows={text(r) for r in rows if text(r).strip()
                        and not any(re.fullmatch(r'(?:项目单位|项目名称)[：:]',text(c)) for c in r.findall(qn('w:tc')))
                        and not re.fullmatch(r'[\d.…\s]+',text(r))}
            copies=[child for child in children if child.tag==node.tag
                    and any(text(r) in fixed_rows for r in child.findall(qn("w:tr")))]
            for other in copies:
                tables.add(other)
                for tag in ('tblPr', 'tblGrid'):
                    if signature(node.find(qn('w:' + tag))) != signature(other.find(qn('w:' + tag))):
                        fail('table_' + tag, template_index=index)
                target_rows = other.findall(qn('w:tr'))
                row_cursor=0
                for ri,row in enumerate(rows):
                    source_cells=row.findall(qn('w:tc'))
                    label=next((text(c) for c in source_cells if text(c).strip()),'')
                    if label.strip() in {'…','...','……'}:
                        # Explicit repeat marker: expanded data rows may replace it.
                        continue
                    def matches(target):
                        values=[text(c) for c in target.findall(qn('w:tc'))]
                        return not label or label in values or (re.fullmatch(r'(?:项目单位|项目名称)[：:]',label) and any(v.startswith(label) for v in values))
                    target_index=next((i for i in range(row_cursor,len(target_rows)) if matches(target_rows[i])),None)
                    if target_index is None:
                        fail('table_row_missing',template_index=index,row=ri,text=label[:100]);continue
                    target=target_rows[target_index];row_cursor=target_index+1
                    frozen.add(target)
                    if signature(row.find(qn('w:trPr'))) != signature(target.find(qn('w:trPr'))):
                        fail('row_properties', template_index=index, row=ri)
                    cells, targets = row.findall(qn('w:tc')), target.findall(qn('w:tc'))
                    if len(cells) != len(targets):
                        fail('row_cells', template_index=index, row=ri)
                    for ci, (cell, dest) in enumerate(zip(cells, targets)):
                        if signature(cell.find(qn('w:tcPr'))) != signature(dest.find(qn('w:tcPr'))):
                            fail('cell_properties', template_index=index, row=ri, cell=ci)
                        if text(cell).strip():
                            frozen.update(dest.iter(qn('w:p')))
                            label=re.fullmatch(r'(?:项目单位|项目名称)[：:]',text(cell))
                            if label and text(dest).startswith(text(cell)):
                                original=cell.findall(qn('w:p'));filled=dest.findall(qn('w:p'))
                                if len(original)!=len(filled) or any(signature(p.find(qn('w:pPr')))!=signature(q.find(qn('w:pPr'))) or formatted_text(p)!=formatted_text(q)[:len(formatted_text(p))] for p,q in zip(original,filled)):
                                    fail('filled_label_format', template_index=index,row=ri,cell=ci)
                            elif signature(cell) != signature(dest):
                                fail('nonfillable_cell', template_index=index, row=ri, cell=ci)
        else:
            found=next((i for i in range(cursor,len(children))
                        if signature(children[i])==signature(node)),None)
            if found is None:fail('body_element_missing_or_changed',template_index=index)
            else:
                cursor=found+1;frozen.update(children[found].iter(qn('w:p')))
    result = {'status': 'failed' if errors else 'passed', 'errors': errors,
              'inherited_paragraphs': sum(n.tag==qn('w:p') for n in frozen), 'inherited_tables': len(tables),
              'inherited_styles':len(base.styles),
              'template_sha256': sha256(Path(template).read_bytes()).hexdigest()
              if isinstance(template, (str, Path)) else None}
    return result, frozen, tables
