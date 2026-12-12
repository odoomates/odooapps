import csv
import io
import hashlib
from html import escape
import unicodedata
from collections import Counter
from itertools import chain
from urllib.parse import urlencode

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes


# Only characters not representable in ISO-8859-15 may be substituted.
FEC_CHARACTER_SUBSTITUTIONS = {
    "\u2014\u2013\u2011\u2010\u2212": "-",
    "\u2019\u2018": "'",
    "\u201c\u201d\u201e": '"',
    "\u2026": "...",
    "\u2022": "-",
    "\u202f\u2009": " ",
}
FEC_SUBSTITUTABLE_FIELDS = frozenset({
    "JournalLib", "CompteLib", "CompAuxLib", "EcritureLib",
})
FEC_SUBSTITUTION_FAMILIES = {
    char: (family, replacement)
    for family, replacement in FEC_CHARACTER_SUBSTITUTIONS.items()
    for char in family
}


class FecExportWizard(models.TransientModel):
    _inherit = 'l10n_fr.fec.export.wizard'

    company_id = fields.Many2one('res.company', required=True,
        default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)])

    @api.onchange('company_id')
    def _onchange_fec_company(self):
        self.excluded_journal_ids = False
        self.fec_confirm_lock = False
        self.fec_file = False
        self.filename = False

    def write(self, vals):
        if 'company_id' in vals:
            self.check_access('write')
            if vals['company_id'] not in self.env.user.company_ids.ids:
                raise UserError(self.env._("Select an authorized company."))
            for wizard in self:
                if wizard.company_id.id != vals['company_id'] and wizard.fec_file:
                    raise UserError(self.env._("Create a new FEC assistant to change company."))
        return super().write(vals)

    fec_file = fields.Binary(readonly=True, attachment=False)
    fec_encoding = fields.Selection([
        ('utf-8', 'UTF-8'), ('iso-8859-15', 'ISO-8859-15'),
    ], string='Encoding', required=True, default='utf-8')
    fec_confirm_lock = fields.Boolean(
        string='Lock the period up to the end date',
        help="An official FEC (Test File unticked) sets the Global Lock Date of the company to the end date, as Odoo "
             "does when it generates an official FEC: no entry up to that date can be posted or changed any more. "
             "Nothing changes if the lock date is already on or after the end date. An accounting administrator can "
             "move the Global Lock Date back later in the Accounting settings; the Hard Lock Date is never changed.")

    @api.onchange('test_file', 'date_from', 'date_to', 'export_type', 'excluded_journal_ids', 'fec_encoding',
                  'company_id')
    def _onchange_fec_confirm_lock(self):
        self.fec_confirm_lock = False

    fec_substitution_count = fields.Integer(readonly=True)

    fec_review_summary = fields.Html(readonly=True, sanitize=True)
    fec_review_digest = fields.Char(readonly=True)
    fec_review_blocked = fields.Boolean(readonly=True)

    def _fec_review_values(self, content):
        analysis = self._fec_analyze_encoding(content)
        labels = [self.env._('Dashes'), self.env._('Apostrophes'), self.env._('Quotation marks'),
                  self.env._('Ellipsis'), self.env._('Bullets'), self.env._('Typographic spaces')]
        names = dict(zip(FEC_CHARACTER_SUBSTITUTIONS, labels, strict=False))
        space_names = {"\u202f": self.env._('Narrow no-break space'), "\u2009": self.env._('Thin space')}
        rows = []
        for group in analysis['families']:
            chars = ', '.join(space_names.get(c, c) for c in group['characters'])
            replacement = group['replacement'] if group['replacement'] != ' ' else self.env._('Space')
            rows.append((False, names[group['family']], chars, replacement, group['count']))
        for group in analysis['groups']:
            if not group['allowed']:
                char = group['character']
                display = space_names.get(char, char if char.isprintable() and not char.isspace() else group['code'])
                rows.append((True, self.env._('Blocked'), f"{display} — {group['field']}", self.env._('None'),
                             group['count']))
        headings = [self.env._('Family'), self.env._('Detected characters'), self.env._('Replacement'),
                    self.env._('Occurrences')]
        table = '<table class="table table-sm"><thead><tr>'
        for index, value in enumerate(headings):
            align = ' class="text-center"' if index >= 2 else ''
            table += f'<th{align}>{escape(str(value))}</th>'
        table += '</tr></thead><tbody>'
        for blocked, *row in rows:
            table += '<tr class="text-danger">' if blocked else '<tr>'
            for index, value in enumerate(row):
                align = ' class="text-center"' if index >= 2 else ''
                table += f'<td{align}>{escape(str(value))}</td>'
            table += '</tr>'
        total = analysis['substitutable_count'] + analysis['blocking_count']
        total_label = escape(str(self.env._('Total occurrences')))
        table += (f'</tbody><tfoot><tr><th colspan="3">{total_label}</th>'
                  f'<th class="text-center">{total}</th></tr></tfoot></table>')
        return {'fec_review_summary': table, 'fec_review_blocked': bool(analysis['blocking_count']),
                'fec_review_digest': self._fec_digest(content)}

    def _fec_digest(self, content):
        settings = (self.company_id.id, str(self.date_from), str(self.date_to), self.test_file,
                    self.export_type, sorted(self.excluded_journal_ids.ids), self.fec_encoding,
                    self.fec_confirm_lock)
        return hashlib.sha256(repr(settings).encode() + b'\0' + content).hexdigest()

    def _fec_analyze_encoding(self, content):
        """Count every incompatible character without modifying the FEC.

        Keep bounded location samples, but count all occurrences, including
        repeated characters within the same field.
        """
        self.ensure_one()
        text = content.decode('utf-8')
        reader = csv.reader(io.StringIO(text, newline=''), delimiter='|', strict=True)
        headers = next(reader, [])
        groups = {}
        for number, row in enumerate(chain([headers], reader), 1):
            for index, value in enumerate(row):
                field = headers[index] if index < len(headers) else str(index + 1)
                for char, count in Counter(value).items():
                    try:
                        char.encode('iso-8859-15', errors='strict')
                    except UnicodeEncodeError:
                        substitution = FEC_SUBSTITUTION_FAMILIES.get(char)
                        allowed = bool(number > 1 and field in FEC_SUBSTITUTABLE_FIELDS and substitution)
                        family, replacement = substitution if allowed else (None, None)
                        key = (char, field, allowed)
                        group = groups.setdefault(key, {
                            'character': char,
                            'code': f'U+{ord(char):04X}',
                            'name': unicodedata.name(char, 'UNKNOWN'),
                            'field': field,
                            'family': family,
                            'replacement': replacement,
                            'allowed': allowed,
                            'count': 0,
                            'locations': [],
                        })
                        group['count'] += count
                        if len(group['locations']) < 20:
                            group['locations'].append({
                                'row': number,
                                'journal': row[0] if number > 1 and row else '',
                                'entry': row[2] if number > 1 and len(row) > 2 else '',
                                'count': count,
                            })
        families = {}
        for group in groups.values():
            if group['allowed']:
                family = families.setdefault(group['family'], {
                    'replacement': group['replacement'], 'characters': set(), 'count': 0,
                })
                family['characters'].add(group['character'])
                family['count'] += group['count']
        return {
            'groups': list(groups.values()),
            'families': [dict(families[key], family=key,
                              characters=''.join(c for c in key if c in families[key]['characters']))
                         for key in FEC_CHARACTER_SUBSTITUTIONS if key in families],
            'substitutable_count': sum(g['count'] for g in groups.values() if g['allowed']),
            'blocking_count': sum(g['count'] for g in groups.values() if not g['allowed']),
        }

    def _fec_encode(self, content):
        self.ensure_one()
        if self.fec_encoding == 'utf-8':
            return content
        text = content.decode('utf-8')
        try:
            return text.encode('iso-8859-15', errors='strict')
        except UnicodeEncodeError:
            reader = csv.reader(io.StringIO(text, newline=''), delimiter='|')
            headers = next(reader, [])
            details = []
            count = 0
            for number, row in enumerate(reader, 2):
                for index, value in enumerate(row):
                    for char in sorted(set(value)):
                        try:
                            char.encode('iso-8859-15')
                        except UnicodeEncodeError:
                            count += 1
                            if len(details) < 20:
                                details.append(self.env._(
                                    "Row %(row)s — journal %(journal)s — entry %(entry)s — field %(field)s: "
                                    "%(character)s (%(code)s, %(name)s)",
                                    row=number, journal=row[0], entry=row[2] if len(row) > 2 else '',
                                    field=headers[index] if index < len(headers) else str(index + 1),
                                    character=repr(char), code=f'U+{ord(char):04X}',
                                    name=unicodedata.name(char, 'UNKNOWN')))
            raise UserError(self.env._(
                "ISO-8859-15 cannot represent some characters. Select UTF-8. No characters have been replaced.\n"
                "Detected incompatible character groups: %(count)s (first 20 shown).\n%(details)s",
                count=count, details='\n'.join(details))) from None

    def _fec_validated_wizard(self):
        self.ensure_one()
        self.check_access('write')
        company = self.company_id
        if not company or company not in self.env.companies:
            raise UserError(self.env._("Select an authorized company."))
        # The company and its branches selected in the company switcher, as the Odoo export does; never
        # another company, whose accounts have no code for this one.
        companies = company._accessible_branches()
        # Inspect all selected journals before company rules can hide them.
        if any(journal.company_id not in companies for journal in self.sudo().excluded_journal_ids):
            raise UserError(self.env._("Excluded journals must belong to the selected company or its branches."))
        self = self.with_context(allowed_company_ids=(company | companies).ids).with_company(company)
        if not self.date_from or not self.date_to or self.date_from > self.date_to:
            raise UserError(self.env._("Please select a valid date range."))
        if not self.test_file:
            if self.export_type != 'official' or self.excluded_journal_ids:
                raise UserError(self.env._("An export with unposted entries or excluded journals requires test mode."))
            if not self.fec_confirm_lock:
                raise UserError(self.env._(
                    "Confirm the accounting lock before generating an official file outside test mode."))
        return self

    def _fec_apply_substitutions(self, content):
        analysis = self._fec_analyze_encoding(content)
        if analysis['blocking_count']:
            raise UserError(self.env._("Some characters cannot be substituted. Export in UTF-8 or cancel."))
        reader = csv.reader(io.StringIO(content.decode('utf-8'), newline=''), delimiter='|', strict=True)
        headers = next(reader, [])
        indexes = {i for i, name in enumerate(headers) if name in FEC_SUBSTITUTABLE_FIELDS}
        translation = {ord(char): replacement for char, (_, replacement) in FEC_SUBSTITUTION_FAMILIES.items()}
        with io.StringIO(newline='') as buffer:
            writer = csv.writer(buffer, delimiter='|', lineterminator='\r\n')
            writer.writerow(headers)
            for row in reader:
                writer.writerow([value.translate(translation) if i in indexes else value
                                 for i, value in enumerate(row)])
            return buffer.getvalue()[:-2].encode('iso-8859-15', errors='strict')

    def generate_fec(self, *, authorized_digest=None):
        self = self._fec_validated_wizard()
        lock_requested = not self.test_file
        company = self.env.company
        with self.env.cr.savepoint():
            # Generate using the native test mode, without advancing the lock.
            if lock_requested:
                self.write({'test_file': True})
            result = super(FecExportWizard, self.with_context(fec_test_mode=True)).generate_fec()
            raw_content = b''.join(result['file_content'])
            if lock_requested:
                self.write({'test_file': False})
            substitution_count = 0
            if authorized_digest is not None:
                if self.fec_encoding != 'iso-8859-15' or self._fec_digest(raw_content) != authorized_digest:
                    raise UserError(self.env._(
                        "The FEC content or export settings have changed. Start the export again."))
                content = self._fec_apply_substitutions(raw_content)
                substitution_count = self._fec_analyze_encoding(raw_content)['substitutable_count']
            else:
                content = self._fec_encode(raw_content)
            self.write({'filename': result['file_name'], 'fec_file': BinaryBytes(content),
                        'fec_substitution_count': substitution_count,
                        'fec_confirm_lock': False, 'fec_review_digest': False,
                        'fec_review_summary': False, 'fec_review_blocked': False})
            # Preserve the native lock condition and all company.write checks.
            if lock_requested and (not company.fiscalyear_lock_date or company.fiscalyear_lock_date < self.date_to):
                company.write({'fiscalyear_lock_date': self.date_to})
        return dict(result, file_content=[content])

    def create_fec_report_action(self):
        self.ensure_one()
        self = self._fec_validated_wizard()
        if self.fec_encoding == 'iso-8859-15':
            content = b''.join(self.with_context(fec_test_mode=True)._get_fec_stream())
            try:
                content.decode('utf-8').encode('iso-8859-15')
            except UnicodeEncodeError:
                self.write(self._fec_review_values(content))
                return {
                    'type': 'ir.actions.act_window',
                    'name': self.env._('Confirm character substitutions'),
                    'res_model': self._name, 'res_id': self.id,
                    'views': [(self.env.ref('om_l10n_fr_fec.fec_export_review_view').id, 'form')],
                    'target': 'new',
                }
        self.generate_fec()
        return self._fec_result_action()

    def action_fec_review_authorize(self):
        self = self._fec_validated_wizard()
        if not self.fec_review_digest or self.fec_review_blocked or self.fec_encoding != 'iso-8859-15':
            raise UserError(self.env._("Start the ISO-8859-15 export again before authorizing substitutions."))
        self.generate_fec(authorized_digest=self.fec_review_digest)
        return self._fec_result_action()

    def action_fec_review_utf8(self):
        self = self._fec_validated_wizard()
        if not self.fec_review_digest or self.fec_encoding != 'iso-8859-15':
            raise UserError(self.env._("Start the ISO-8859-15 export again before authorizing substitutions."))
        self.write({'fec_encoding': 'utf-8', 'fec_review_digest': False})
        self.generate_fec()
        return self._fec_result_action()

    def _fec_result_action(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('FEC export completed'),
            'res_model': self._name, 'res_id': self.id,
            'views': [(self.env.ref('om_l10n_fr_fec.fec_export_result_view').id, 'form')],
            'target': 'new',
        }

    def action_fec_download(self):
        self.ensure_one()
        self.check_access('read')
        if not self.company_id or self.company_id not in self.env.companies:
            raise UserError(self.env._("Select an authorized company."))
        if not self.fec_file:
            raise UserError(self.env._("No FEC file has been generated."))
        return self._fec_download_action()

    def _fec_download_action(self):
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?' + urlencode({
                'model': self._name, 'id': self.id, 'field': 'fec_file',
                'filename_field': 'filename', 'download': 'true',
            }),
            'target': 'download',
        }
