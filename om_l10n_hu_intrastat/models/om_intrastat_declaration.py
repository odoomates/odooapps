"""The Intrastat questionnaires of the Hungarian Central Statistical Office (KSH): 2010 dispatches and 2012 arrivals, by
the CSV file KSH-Elektra imports (description of 19 December 2025 for 2026)."""
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round

from odoo.addons.om_l10n_hu_vat.models.hu_calendar import next_working_day

QUESTIONNAIRES = {'dispatch': '2010', 'arrival': '2012'}
PREFACE = ('MC01', 'M003_G', 'M003', 'MEV', 'MHO', 'JHNEV', 'JBEOSZTAS', 'JTELEFON', 'JEMAIL', 'KNEV', 'KTELEFON',
           'KEMAIL',
           'MEGJEGYZES', 'VGEA002')
COLUMNS = {
    'dispatch': ('T_SORSZ', 'TEKOD', 'UKOD', 'RTA', 'SZAORSZ', 'KGM', 'KIEGME', 'SZAOSSZ', 'STAERT', 'PADO'),
    'arrival': ('T_SORSZ', 'TEKOD', 'UKOD', 'FTA', 'SZAORSZ', 'KGM', 'KIEGME', 'SZAOSSZ', 'STAERT'),
}
# the natures of transaction of the guide of KSH
NATURES = ('11', '12', '21', '22', '23', '31', '32', '33', '34', '41', '42', '51', '52', '59', '80', '91', '99')
# after processing under contract: the statistical value is always given
VALUE_NATURES = ('51', '52')
PRIVATE_NATURE = '12'


class OmIntrastatDeclaration(models.Model):
    _inherit = 'om.intrastat.declaration'

    om_hu_is_hungarian = fields.Boolean(compute='_compute_om_hu_info', string='Hungarian Company')
    om_hu_due_date = fields.Date(compute='_compute_om_hu_info', string='Due Date',
                                 help="15th of the next month, moved to the next working day.")

    @api.depends('company_id', 'date_to')
    def _compute_om_hu_info(self):
        for decl in self:
            decl.om_hu_is_hungarian = decl._om_hu_is_hungarian()
            decl.om_hu_due_date = decl.om_hu_is_hungarian and decl.date_to and next_working_day(
                (decl.date_to + timedelta(days=1)).replace(day=15))

    def _om_hu_is_hungarian(self):
        self.ensure_one()
        return bool(self.company_id) and self._om_intrastat_company_country().code == 'HU'

    @api.model
    def _om_intrastat_export_formats(self):
        return [*super()._om_intrastat_export_formats(), ('hu_csv', self.env._("Hungary: KSH-Elektra CSV"))]

    # ------------------------------------------------------------------
    # The items of the questionnaire
    # ------------------------------------------------------------------

    def _om_hu_items(self):
        """[(key, totals)]: the lines with the same commodity code, nature, partner country, country of origin and VAT
        number are one item of the questionnaire, whatever their mode of transport or delivery terms."""
        self.ensure_one()
        items = {}
        for line in self.line_ids:
            nature = line.transaction_id.code or ''
            # private customers have no VAT number in the questionnaire
            vat = '' if self.flow == 'arrival' or nature == PRIVATE_NATURE else re.sub(
                r'[^0-9A-Z+*]', '', (line.partner_vat or '').upper())
            key = (line.code_id, nature, line.country_id, line.origin_country_id, vat)
            item = items.setdefault(key, {'net_mass': 0.0, 'supplementary_units': 0.0, 'value': 0.0,
                                          'statistical_value': 0.0})
            for field in item:
                item[field] += line[field]
        return list(items.items())

    @api.model
    def _om_hu_quantity(self, quantity):
        """Three decimals below one, whole above; blank for zero."""
        rounded = float_round(quantity, precision_digits=3 if abs(quantity) < 1 else 0, rounding_method='HALF-UP')
        return ('%.3f' % rounded).rstrip('0').rstrip('.') if rounded else ''

    @api.model
    def _om_hu_amount(self, amount):
        return str(int(float_round(amount, precision_digits=0, rounding_method='HALF-UP')) or '')

    def _om_hu_needs_value(self, nature):
        return nature in VALUE_NATURES or self.company_id['om_hu_intrastat_value_%s' % self.flow]

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _om_hu_tax_number(self):
        """The first eight digits of the tax number (torzsszam)."""
        self.ensure_one()
        digits = re.sub(r'\D', '', self.company_id.vat or '')
        return digits[:8] if len(digits) in (8, 11) else ''

    def _om_intrastat_issues(self):
        """The data the Hungarian questionnaires need: no mode of transport, one of net mass and supplementary units."""
        if not self._om_hu_is_hungarian():
            return super()._om_intrastat_issues()
        issues = []
        if self.missing_line_ids:
            issues.append(self.env._("Invoice lines of goods without a commodity code, not declared: %(count)s",
                            count=len(self.missing_line_ids)))
        counts = dict.fromkeys(('value', 'mass', 'units', 'origin', 'nature', 'vat'), 0)
        for (code, nature, _country, origin, vat), item in self._om_hu_items():
            counts['value'] += item['value'] <= 0
            if code.supplementary_unit:
                counts['units'] += not self._om_hu_quantity(item['supplementary_units'])
            else:
                counts['mass'] += not self._om_hu_quantity(item['net_mass'])
            counts['origin'] += not origin
            counts['nature'] += nature not in NATURES
            counts['vat'] += self.flow == 'dispatch' and nature != PRIVATE_NATURE and not vat
        messages = {
            'value': self.env._("Items with a value of zero or less: %(count)s. A return of goods is declared in the "
                                "other flow with "
                       "nature 21 and a discount is not declared: see the Credit Notes setting of Intrastat and the "
                       "option "
                       "to leave an invoice out.", count=counts['value']),
            'mass': self.env._("Items without net mass (set the Net Mass or the Weight of the products): %(count)s",
                      count=counts['mass']),
            'units': self.env._("Items without supplementary units: %(count)s", count=counts['units']),
            'origin': self.env._("Items without country of origin: %(count)s", count=counts['origin']),
            'nature': self.env._("Items with a nature of transaction that is not in the list of KSH: %(count)s",
                        count=counts['nature']),
            'vat': self.env._("Items without the VAT number of the customer (nature 12 for private customers): "
                              "%(count)s",
                     count=counts['vat']),
        }
        return issues + [message for key, message in messages.items() if counts[key]]

    # ------------------------------------------------------------------
    # The CSV file of KSH-Elektra
    # ------------------------------------------------------------------

    def _om_hu_preface(self):
        approver, contact = self.company_id.om_hu_intrastat_approver_id, self.company_id.om_hu_intrastat_contact_id
        number = self._om_hu_tax_number()
        return [QUESTIONNAIRES[self.flow], number, number, '%02d' % (self.year % 100), '%02d' % int(self.month),
                approver.name, approver.function, approver.phone, approver.email, contact.name, contact.phone,
                contact.email, '', '']

    def _om_hu_rows(self):
        rows = []
        items = sorted(self._om_hu_items(), key=lambda item: (
            item[0][0].code, item[0][1], item[0][2].code or '', item[0][3].code or '', item[0][4]))
        for number, ((code, nature, country, origin, vat), item) in enumerate(items, start=1):
            units = bool(code.supplementary_unit)
            row = ['%05d' % number, code.code, nature, country.code, origin.code,
                   '' if units else self._om_hu_quantity(item['net_mass']),
                   self._om_hu_quantity(item['supplementary_units']) if units else '',
                   self._om_hu_amount(item['value']),
                   self._om_hu_amount(item['statistical_value']) if self._om_hu_needs_value(nature) else '']
            rows.append(row + [vat] if self.flow == 'dispatch' else row)
        return rows

    def _om_intrastat_export_hu_csv(self):
        self.ensure_one()
        if not self._om_hu_is_hungarian():
            raise UserError(self.env._("This file is for the companies in Hungary."))
        if self.currency_id.name != 'HUF':
            raise UserError(self.env._("The questionnaire is in HUF and the books of the company are not."))
        if not self._om_hu_tax_number():
            raise UserError(self.env._("Set the Hungarian tax number of the company, e.g. 12345678-2-42."))
        issues = self._om_intrastat_issues()
        if issues:
            raise UserError('\n'.join(issues))

        def text(row):
            # the semicolon separates the fields and nothing escapes it
            return ';'.join(' '.join(re.sub(r'[;\r\n]', ' ', str(cell or '')).split()) for cell in row)

        lines = ['{fejezet;sorrend}', '0;1', '{%s}' % ';'.join(PREFACE), text(self._om_hu_preface()),
                 '{fejezet;sorrend}', '1;1', '{%s}' % ';'.join(COLUMNS[self.flow]),
                 *(text(row) for row in self._om_hu_rows())]
        filename = 'adat_%s_%02d_0_%02d-%s.csv' % (QUESTIONNAIRES[self.flow], self.year % 100, int(self.month), self.id)
        return filename, ('\r\n'.join(lines) + '\r\n').encode('cp1250', errors='replace')
