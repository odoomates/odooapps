"""Reads the Active Taxpayers List (income tax) of the FBR saved as a CSV, text or Excel file, and sets the ATL status
of the partners from it. The layout of the file is not fixed here: every NTN (7 or 8 digits) and CNIC (13 digits)
found in a row is matched with the NTN or the CNIC of the partners."""
import csv
import io
import re

from odoo import fields, models
from odoo.exceptions import UserError

NUMBER = re.compile(r'\d[\d-]{5,15}\d')


class OmL10nPkAtlImport(models.TransientModel):
    _name = 'om.l10n.pk.atl.import'
    _description = 'Import the Active Taxpayers List'

    file = fields.Binary(string='ATL File', required=True)
    filename = fields.Char()
    date = fields.Date(string='List Date', required=True, default=fields.Date.context_today)
    mark_others = fields.Boolean(
        string='Others are not on the ATL', default=True,
        help="The partners with an NTN or a CNIC not found in the file are set as not on the ATL.")
    result = fields.Text(readonly=True)

    def _om_rows(self):
        data = self.file.content
        if (self.filename or '').lower().endswith(('.xlsx', '.xlsm')):
            try:
                import openpyxl  # noqa: PLC0415
            except ImportError as error:
                raise UserError(self.env._("Excel files need the Python library openpyxl: save the list as CSV.")) \
                    from error
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            for sheet in book.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    yield ['' if cell is None else str(cell) for cell in row]
            return
        text = data.decode('utf-8-sig', errors='replace')
        yield from csv.reader(io.StringIO(text), delimiter=';' if text.count(';') > text.count(',') else ',')

    def _om_numbers(self):
        """The NTNs and CNICs of the file, the digits only."""
        numbers = set()
        for row in self._om_rows():
            for cell in row:
                for match in NUMBER.findall(str(cell)):
                    digits = match.replace('-', '')
                    if len(digits) in (7, 8, 13):
                        numbers.add(digits)
        return numbers

    def action_import(self):
        self.ensure_one()
        numbers = self._om_numbers()
        if not numbers:
            raise UserError(self.env._("No NTN or CNIC found in the file."))
        ntns = {number[:7] for number in numbers if len(number) in (7, 8)}
        partners = self.env['res.partner'].search([('parent_id', '=', False)])
        active = inactive = self.env['res.partner']
        for partner in partners:
            ntn, cnic = partner._om_pk_ntn(), partner._om_pk_cnic()
            if not ntn and not cnic:
                continue
            # an NTN is written with or without its check digit (1234567-8)
            if (len(ntn) in (7, 8) and ntn[:7] in ntns) or (len(ntn) == 13 and ntn in numbers) \
                    or (cnic and cnic in numbers):
                active |= partner
            elif self.mark_others:
                inactive |= partner
        active.write({'om_pk_atl_status': 'active', 'om_pk_atl_date': self.date})
        inactive.write({'om_pk_atl_status': 'inactive', 'om_pk_atl_date': self.date})
        self.result = self.env._("%(numbers)s numbers read; %(active)s partners on the ATL, %(inactive)s not on it.",
                                 numbers=len(numbers), active=len(active), inactive=len(inactive))
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new'}
