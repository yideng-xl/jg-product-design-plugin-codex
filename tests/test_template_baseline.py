"""Template identity and freeze-boundary regressions, independent of customer data."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

SCRIPTS=Path(__file__).resolve().parents[1]/'skills/write-technical-bid/scripts'
sys.path.insert(0,str(SCRIPTS))
import bid_format
import bid_gate
from template_baseline import compare, signature


class TemplateBaseline(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.profile={'font':'宋体','size_half_points':24,
                      'spacing':{'before':0,'after':0,'line':360,'lineRule':'auto'}}
        d=Document()
        for name,identifier in [('Heading 1','2'),('Heading 2','3')]:
            s=d.styles[name];s.element.set(qn('w:styleId'),identifier)
            s.font.name='仿宋';s.font.size=Pt(16)
            bid_format.put(s.element.get_or_add_pPr(),'outlineLvl',{'val':int(identifier)-2})
        d.add_heading('说明：',1);d.add_paragraph('编制说明：此段必须保持原样。')
        d.add_heading('技术方案',2)
        t=d.add_table(rows=3,cols=2)
        t.cell(0,0).text='名称';t.cell(0,1).text='要求'
        t.cell(2,0).merge(t.cell(2,1)).text='编制说明：固定不可填行。'
        bid_format.put(t.rows[0]._tr.get_or_add_trPr(),'tblHeader',{})
        self.template=self.root/'template.docx';d.save(self.template)
        self.candidate=Document(self.template)

    def errors(self,d=None):
        return compare(d or self.candidate,self.template)[0]['errors']

    def test_numeric_ids_and_frozen_body_are_valid_without_uniform_format(self):
        self.assertEqual(self.errors(),[])
        self.assertEqual([bid_format.heading_level(p) for p in self.candidate.paragraphs],[1,0,2])
        self.assertEqual(bid_format.audit(self.candidate,self.profile,self.template),[])

    def test_normalize_only_new_content_and_preserve_xml_after_save(self):
        d=self.candidate;p=d.add_paragraph('新增叙述内容。')
        d.tables[0].cell(1,0).text='填充数据'
        before=signature(d.styles.element)
        bid_format.normalize(d,self.profile,self.template)
        self.assertEqual(signature(d.styles.element),before)
        self.assertEqual(p.runs[0].font.size,Pt(12))
        out=self.root/'candidate.docx';d.save(out)
        self.assertEqual(self.errors(Document(out)),[])
        self.assertEqual(bid_format.audit(Document(out),self.profile,self.template),[])
        self.assertEqual(Document(out).paragraphs[0].style.style_id,'2')

    def test_renamed_style_id_and_changed_name_fail(self):
        for attribute,value in [('styleId','Heading1')]:
            d=Document(self.template);d.styles['Heading 1'].element.set(qn('w:'+attribute),value)
            self.assertTrue(self.errors(d))
        d=Document(self.template);d.styles['Heading 1'].name='renamed'
        self.assertTrue(self.errors(d))
        d=Document(self.template)
        d.styles.element.append(deepcopy(d.styles['Heading 1'].element))
        self.assertTrue(self.errors(d))

    def test_style_font_spacing_outline_and_numbering_are_frozen(self):
        for tag,attrs in [('spacing',{'line':360}),('outlineLvl',{'val':3}),('numPr',{})]:
            d=Document(self.template);bid_format.put(d.styles['Heading 1'].element.get_or_add_pPr(),tag,attrs)
            self.assertTrue(self.errors(d),tag)
        d=Document(self.template);d.styles['Heading 1'].font.size=Pt(12)
        self.assertTrue(self.errors(d))
        d=Document(self.template)
        defaults=d.styles.element.find(qn('w:docDefaults'))
        defaults.append(__import__('docx').oxml.OxmlElement('w:rPrDefault'))
        self.assertTrue(self.errors(d))
        d=Document(self.template);d.part.numbering_part.element[0].set(qn('w:abstractNumId'),'999')
        self.assertTrue(self.errors(d))

    def test_original_paragraph_text_and_direct_format_cannot_change(self):
        for mutation in ('text','spacing','font','style'):
            d=Document(self.template);p=d.paragraphs[1]
            if mutation=='text':p.runs[0].text='替换说明'
            if mutation=='spacing':p.paragraph_format.line_spacing=1.5
            if mutation=='font':p.runs[0].font.name='宋体'
            if mutation=='style':p.style='Heading 1'
            self.assertTrue(self.errors(d),mutation)
            with self.assertRaises(ValueError):bid_format.normalize(d,self.profile,self.template)

    def test_table_grid_headers_and_nonfillable_rows_fail(self):
        for mutation in ('grid','header','text','cell'):
            d=Document(self.template);t=d.tables[0]
            if mutation=='grid':t._tbl.tblGrid[0].set(qn('w:w'),'3000')
            if mutation=='header':t.rows[0]._tr.trPr.remove(t.rows[0]._tr.trPr[0])
            if mutation=='text':t.cell(2,0).text='被修改的说明'
            if mutation=='cell':t.cell(2,0).paragraphs[0].paragraph_format.line_spacing=1.5
            self.assertTrue(self.errors(d),mutation)

    def test_inserted_rows_do_not_shift_fixed_note_row(self):
        t=self.candidate.tables[0];row=deepcopy(t.rows[1]._tr)
        t._tbl.insert(list(t._tbl).index(t.rows[2]._tr),row)
        self.assertEqual(self.errors(),[])
        t.rows[-1].cells[0].text='丢失说明'
        self.assertTrue(self.errors())

    def test_all_replicated_tables_are_frozen(self):
        t=self.candidate.tables[0];copy=deepcopy(t._tbl)
        t._tbl.addnext(copy)
        self.assertEqual(self.errors(),[])
        copy.find(qn('w:tblGrid'))[0].set(qn('w:w'),'10')
        self.assertTrue(self.errors())

    def test_replicated_table_with_changed_header_is_not_treated_as_new(self):
        from docx.table import Table
        t=self.candidate.tables[0];copy=deepcopy(t._tbl);t._tbl.addnext(copy)
        Table(copy,self.candidate).cell(0,0).text='被改写的表头'
        self.assertTrue(self.errors())

    def test_standalone_indent_repair_respects_template(self):
        before=signature(self.candidate.element)
        self.assertEqual(bid_format.normalize_body_indents(self.candidate,self.profile,self.template),[])
        self.assertEqual(before,signature(self.candidate.element))

    def test_gate_inherited_table_properties_are_not_new_content_failures(self):
        d=Document(self.template);t=d.tables[0]
        t._tbl.tblGrid[0].set(qn('w:w'),'72')
        bid_format.put(t.rows[1]._tr.get_or_add_trPr(),'tblHeader',{})
        t.cell(0,0).paragraphs[0].paragraph_format.keep_with_next=True
        d.save(self.template)
        source=self.root/'inherited.docx';d.save(source)
        config={'template':str(self.template),'formatting':self.profile,'warranty_years':3}
        result=bid_gate.audit_docx(source,config)
        codes={e['code'] for e in result['errors']}
        self.assertFalse({'ghost_column','nonfirst_header','table_keep_next','cell_width_mismatch'} & codes)
        extra=deepcopy(t.rows[1]._tr);extra.get_or_add_trPr().append(__import__('docx').oxml.OxmlElement('w:tblHeader'))
        t._tbl.append(extra);d.save(source)
        self.assertIn('nonfirst_header',{e['code'] for e in bid_gate.audit_docx(source,config)['errors']})

    def test_added_content_drift_and_missing_required_heading_fail_separately(self):
        self.candidate.add_paragraph('新增正文')
        result=bid_format.audit_template(self.candidate,self.profile,self.template)
        self.assertEqual(result['template_baseline_diff']['errors'],[])
        self.assertIn('font_size_drift',{e['code'] for e in result['added_content']['errors']})
        self.profile['required_headings']=[{'text':'新增独立节','level':2}]
        self.assertIn('missing_independent_heading',{e['code'] for e in bid_format.audit(self.candidate,self.profile,self.template)})

    def test_numeric_ids_are_not_renamed_even_without_baseline(self):
        bid_format.normalize(self.candidate,self.profile)
        self.assertEqual(self.candidate.styles['Heading 1'].style_id,'2')
        self.assertEqual(self.candidate.styles['Heading 2'].style_id,'3')
        self.assertEqual(bid_format.audit(self.candidate,self.profile),[])

    def test_template_mismatch_blocks_run_before_repair_or_render(self):
        from argparse import Namespace
        self.candidate.paragraphs[1].text='负对照原文'
        source=self.root/'changed.docx';self.candidate.save(source)
        config=self.root/'config.json';config.write_text(json.dumps({'template':str(self.template),'formatting':self.profile}))
        work=self.root/'work'
        result=bid_gate.run(Namespace(config=str(config),work_dir=str(work),input=str(source)))
        self.assertEqual(result,2)
        self.assertFalse((work/'clean.docx').exists())
        self.assertEqual(json.loads((work/'gate.json').read_text())['stage'],'input_preflight')

    def test_required_new_heading_reuses_template_numeric_style(self):
        self.profile['required_headings']=[{'text':'新增独立节','level':2}]
        p=self.candidate.add_paragraph('新增独立节')
        bid_format.normalize(self.candidate,self.profile,self.template)
        self.assertEqual(p.style.style_id,'3')
        self.assertEqual(self.errors(),[])

    def test_new_heading_cannot_use_unrelated_numbering(self):
        p=self.candidate.add_heading('新增标题',2)
        list_p=self.candidate.add_paragraph('列表项','List Number')
        info=bid_format.num_info(self.candidate,list_p)
        bid_format.bind(p,info['id'],0)
        result=bid_format.audit(self.candidate,self.profile,self.template)
        self.assertIn('heading_numbering_binding',{e['code'] for e in result})

    def test_filled_metadata_label_keeps_original_font(self):
        d=Document(self.template);t=d.tables[0]
        t.cell(0,0).text='项目单位：';d.save(self.template)
        p=d.tables[0].cell(0,0).paragraphs[0];p.add_run('示例单位')
        self.assertEqual(self.errors(d),[])
        p.runs[0].font.name='黑体'
        self.assertTrue(self.errors(d))

    def test_repair_and_cli_baseline_fail_closed_without_touching_inputs(self):
        source=self.root/'source.docx';self.candidate.save(source)
        original=source.read_bytes();template_bytes=self.template.read_bytes()
        output=self.root/'repaired.docx'
        bid_gate.repair(source,output,formatting=self.profile,template=self.template)
        self.assertEqual(self.errors(Document(output)),[])
        report=self.root/'report.json'
        command=[sys.executable,str(SCRIPTS/'bid_gate.py'),'baseline',str(source),
                 '--template',str(self.template),'--report',str(report)]
        self.assertEqual(subprocess.run(command,capture_output=True).returncode,0)
        self.candidate.paragraphs[1].text='负对照';self.candidate.save(source)
        self.assertEqual(subprocess.run(command,capture_output=True).returncode,2)
        self.assertEqual(json.loads(report.read_text())['status'],'failed')
        with self.assertRaises(ValueError):bid_gate.repair(source,output,formatting=self.profile,template=self.template)
        self.assertEqual(self.template.read_bytes(),template_bytes)
        self.assertNotEqual(source.read_bytes(),original)

    def test_missing_template_is_a_failed_gate(self):
        result,_,_=compare(self.candidate,self.root/'missing.docx')
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['errors'][0]['code'],'template_baseline_diff')

    def test_cli_cannot_write_report_over_template(self):
        source=self.root/'candidate.docx';self.candidate.save(source)
        before=self.template.read_bytes()
        result=subprocess.run([sys.executable,str(SCRIPTS/'bid_gate.py'),'baseline',str(source),
                               '--template',str(self.template),'--report',str(self.template)],capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(before,self.template.read_bytes())

    def test_empty_field_paragraph_is_frozen_instead_of_a_fill_slot(self):
        from docx.oxml import OxmlElement
        d=Document(self.template);p=d.add_paragraph()
        field=OxmlElement('w:fldChar');field.set(qn('w:fldCharType'),'begin')
        p.add_run()._r.append(field);d.save(self.template)
        d=Document(self.template)
        self.assertEqual(self.errors(d),[])
        d.paragraphs[-1].paragraph_format.line_spacing=2.0
        self.assertTrue(self.errors(d))


if __name__=='__main__':unittest.main()
