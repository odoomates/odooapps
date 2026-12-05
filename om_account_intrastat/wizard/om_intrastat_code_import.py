import csv
import io
import re

from odoo import fields, models
from odoo.exceptions import UserError

CN8 = re.compile(r'^\d{8}$')


class OmIntrastatCodeImport(models.TransientModel):
    _name = 'om.intrastat.code.import'
    _description = 'Import Intrastat Commodity Codes'

    file = fields.Binary(required=True)
    filename = fields.Char()
    update_existing = fields.Boolean(
        default=True, help="Update the description and supplementary unit of the codes that already exist.")
    archive_missing = fields.Boolean(
        help="Archive the codes that are not in the file (for a new yearly list). Codes still used by "
             "products stay usable until you change them.")

    def _read_rows(self):
        """ Rows of the file as lists of strings: CSV (comma, semicolon or tab) or Excel (XLSX). """
        content = self.file.content
        if (self.filename or '').lower().endswith('.xlsx') or content[:2] == b'PK':
            try:
                import openpyxl  # noqa: PLC0415
            except ImportError as error:
                raise UserError(self.env._("Reading Excel files needs the Python library openpyxl.")) from error
            workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = workbook.worksheets[0]
            return [['' if cell is None else str(cell) for cell in row] for row in sheet.iter_rows(values_only=True)]
        for encoding in ('utf-8-sig', 'cp1252'):
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=',;\t')
            delimiter = dialect.delimiter
        except csv.Error:
            delimiter = ';'
        return list(csv.reader(io.StringIO(text), delimiter=delimiter))

    def _parse(self):
        """ {code: {'name': ..., 'supplementary_unit': ...}} from the rows: column 1 the code (spaces and dots
        allowed), column 2 the description, column 3 the supplementary unit. Other rows (headers, chapter
        and heading lines of the nomenclature) are skipped. """
        Code = self.env['om.intrastat.code']
        codes = {}
        for row in self._read_rows():
            if not row:
                continue
            code = Code._normalize_code(str(row[0]).strip())
            if code.endswith('.0'):
                code = code[:-2]
            if code.isdigit() and len(code) == 7:
                code = '0' + code  # a spreadsheet drops the leading zero of chapters 01 to 09
            if not CN8.match(code):
                continue
            name = row[1].strip() if len(row) > 1 else ''
            unit = row[2].strip() if len(row) > 2 else ''
            if unit in ('-', '—'):
                unit = ''
            codes[code] = {'name': name, 'supplementary_unit': unit}
        return codes

    def action_import(self):
        self.ensure_one()
        codes = self._parse()
        if not codes:
            raise UserError(self.env._(
                "No commodity code found. The first column must hold codes of 8 digits, the second the "
                "description and the third the supplementary unit."))
        Code = self.env['om.intrastat.code'].with_context(active_test=False)
        existing = {code.code: code for code in Code.search([])}
        to_create = []
        updated = 0
        for code, vals in codes.items():
            record = existing.get(code)
            if record:
                if not record.active:
                    record.active = True
                if self.update_existing:
                    record.write({k: v for k, v in vals.items() if v or k == 'supplementary_unit'})
                    updated += 1
            else:
                to_create.append(dict(vals, code=code))
        Code.create(to_create)
        archived = 0
        if self.archive_missing:
            old = Code.search([('active', '=', True), ('code', 'not in', list(codes))])
            archived = len(old)
            old.active = False
        message = self.env._(
            "%(created)s codes created, %(updated)s updated, %(archived)s archived.",
            created=len(to_create), updated=updated, archived=archived)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': message,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
