import io

import xlsxwriter
from lxml import etree

from odoo import models
from odoo.exceptions import UserError

# columns of Lampiran 9 (Daftar Penyusutan dan Amortisasi Fiskal) of the annual corporate income tax return,
# in the order of the Coretax XML template and of its Excel converter template (both sheets)
L9_COLUMNS = [
    'CodeOfAsset', 'GroupOfAsset', 'MonthOfAcquisition', 'YearOfAcquisition', 'AcquisitionPrice',
    'RemainingValue', 'CommercialMethode', 'FiscalMethode', 'FiscalDepretiationThisYear', 'Notes',
]
# om_account_asset computation method -> Coretax commercial method code
COMMERCIAL_METHODS = {'linear': 'GL', 'degressive': 'SM', 'degressive_then_linear': 'ML', 'none': 'ML'}
FISCAL_METHODS = {'sl': 'GL', 'db': 'SM'}
XSI = 'http://www.w3.org/2001/XMLSchema-instance'


class OmL10nIdAssetYear(models.Model):
    _inherit = 'om.l10n.id.asset.year'

    def _get_lampiran9_rows(self):
        """ :return: (depreciation rows, amortization rows), each row a list of the L9_COLUMNS values. """
        self.ensure_one()
        missing = self.line_ids.filtered(lambda line: not line.code_id)
        if missing:
            raise UserError(self.env._(
                'Set the Coretax asset code of these assets first: %s',
                ', '.join(missing.mapped('asset_id.display_name'))))
        decimals = 0 if self.currency_id.name == 'IDR' else 2
        tangible, intangible = [], []
        for line in self.line_ids:
            note = line.note or line.asset_id.name
            if line.disposal_date:
                note = self.env._('%(note)s (disposed of on %(date)s)', note=note,
                                  date=line.disposal_date.strftime('%d-%m-%Y'))
            row = [
                line.code_id.code,
                line.group_id.xml_label,
                line.acquisition_date.month,
                line.acquisition_date.year,
                round(line.cost, decimals),
                round(line.opening_value, decimals),
                COMMERCIAL_METHODS.get(line.asset_id.method, 'ML'),
                FISCAL_METHODS[line.method],
                round(line.depreciation, decimals),
                note[:255],
            ]
            (intangible if line.code_id.kind == 'intangible' else tangible).append(row)
        return tangible, intangible

    @staticmethod
    def _l9_text(value):
        if isinstance(value, float):
            return ('%d' % value) if value == int(value) else ('%.2f' % value)
        return str(value)

    def _get_lampiran9_xml(self):
        self.ensure_one()
        tangible, intangible = self._get_lampiran9_rows()
        root = etree.Element('DepreciationAmortization', nsmap={'xsi': XSI})
        root.set('{%s}noNamespaceSchemaLocation' % XSI, 'schema.xsd')
        for list_tag, row_tag, rows in (('ListOfDepreciation', 'Depreciation', tangible),
                                        ('ListOfAmortization', 'Amortization', intangible)):
            container = etree.SubElement(root, list_tag)
            for row in rows:
                node = etree.SubElement(container, row_tag)
                for tag, value in zip(L9_COLUMNS, row):
                    etree.SubElement(node, tag).text = self._l9_text(value)
        return etree.tostring(root, xml_declaration=True, encoding='utf-8', pretty_print=True)

    def _get_lampiran9_xlsx(self):
        """ Same rows in the layout of the Excel template of the Coretax converter. """
        self.ensure_one()
        tangible, intangible = self._get_lampiran9_rows()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        header = workbook.add_format({'bold': True})
        text = workbook.add_format({'num_format': '@'})
        for title, rows in (('Depreciation', tangible), ('Amortization', intangible)):
            sheet = workbook.add_worksheet(title)
            for col, label in enumerate(L9_COLUMNS):
                sheet.write(0, col, label, header)
                sheet.set_column(col, col, 40 if label == 'Notes' else 18)
            for row_index, row in enumerate(rows, start=1):
                for col, value in enumerate(row):
                    if col == 0:
                        sheet.write_string(row_index, col, value, text)
                    else:
                        sheet.write(row_index, col, value)
        workbook.close()
        return output.getvalue()

    def _download(self, content, filename, mimetype):
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'raw': content,
            'mimetype': mimetype,
            'res_model': self._name,
            'res_id': self.id,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'new',
        }

    def _lampiran9_filename(self, extension):
        return 'Lampiran9_%s_%s.%s' % (self.company_id.name.replace(' ', '_'), self.year, extension)

    def action_export_lampiran9_xml(self):
        self.ensure_one()
        return self._download(self._get_lampiran9_xml(), self._lampiran9_filename('xml'), 'application/xml')

    def action_export_lampiran9_xlsx(self):
        self.ensure_one()
        return self._download(
            self._get_lampiran9_xlsx(), self._lampiran9_filename('xlsx'),
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
