import re
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, release
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from . import faf_file


def _clean_trn(vat):
    """The TRN without the spaces, dashes and dots it is often typed with."""
    return re.sub(r'[\s.\-]', '', vat or '')


# tax code of a FAF line from the box of the VAT201 report its base tag belongs to (NOT CONFIRMED: the FTA list of
# FAF tax codes was not found; these are the codes used in the public FAF descriptions)
TAX_CODES = [
    ('uae_3', 'RC'), ('uae_10', 'RC'), ('uae_6', 'IM'), ('uae_2', 'TR'),
    ('uae_1a', 'SR'), ('uae_1b', 'SR'), ('uae_1c', 'SR'), ('uae_1d', 'SR'), ('uae_1e', 'SR'), ('uae_1f', 'SR'),
    ('uae_1g', 'SR'), ('uae_9', 'SR'), ('uae_4', 'ZR'), ('uae_5', 'EX'),
]
CODE_PRIORITY = ['IM', 'RC', 'TR', 'SR', 'ZR', 'EX']


class L10nAeFafWizard(models.TransientModel):
    _name = 'om.l10n.ae.faf.wizard'
    _description = 'UAE FTA Audit File'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    date_from = fields.Date(string='Start Date', required=True, default=lambda self: self._default_date_from())
    date_to = fields.Date(string='End Date', required=True, default=lambda self: self._default_date_to())
    faf_file = fields.Binary(string='File', readonly=True, attachment=False)
    faf_filename = fields.Char(readonly=True)

    @api.model
    def _default_date_from(self):
        return fields.Date.context_today(self).replace(month=1, day=1) - relativedelta(years=1)

    @api.model
    def _default_date_to(self):
        return fields.Date.context_today(self).replace(month=1, day=1) - relativedelta(days=1)

    def _tax_code_of_tags(self):
        Return = self.env['om.l10n.ae.vat.return']
        codes = {}
        for code, tax_code in TAX_CODES:
            for tag in Return._om_tags(code):
                codes.setdefault(tag.id, tax_code)
        return codes

    def _line_values(self, line, tag_codes):
        """(value AED, VAT AED, tax code, FCY values) of a product line, signed: credit notes negative."""
        company_currency = self.company_id.currency_id
        sign = 1 if line.journal_id.type == 'purchase' else -1
        value = sign * line.balance
        vat = 0.0
        if line.tax_ids:
            result = line.tax_ids.compute_all(abs(line.balance), currency=company_currency, quantity=1.0,
                                              product=line.product_id, partner=line.partner_id,
                                              handle_price_include=False)
            # a reverse charge tax books +100 % and -100 %: the VAT is the positive part
            vat = sum(tax['amount'] for tax in result['taxes'] if tax['amount'] > 0)
            vat = company_currency.round(vat if value >= 0 else -vat)
        tax_code = ''
        codes = [tag_codes[tag] for tag in line.tax_tag_ids.ids if tag in tag_codes]
        if codes:
            tax_code = min(codes, key=CODE_PRIORITY.index)
        elif line.tax_ids:
            tax_code = 'OS'
        fcy = {}
        if line.currency_id and line.currency_id != company_currency:
            rate = abs(line.amount_currency) / abs(line.balance) if line.balance else 0.0
            fcy = {'FCYCode': line.currency_id.name, 'FCY': sign * line.amount_currency,
                   'VATFCY': line.currency_id.round(vat * rate)}
        return value, vat, tax_code, fcy

    def _build_data(self):
        self.ensure_one()
        company = self.company_id
        MoveLine = self.env['account.move.line']
        period = [('company_id', 'child_of', company.id), ('parent_state', '=', 'posted'),
                  ('date', '>=', self.date_from), ('date', '<=', self.date_to)]
        tag_codes = self._tax_code_of_tags()
        listings = {'purchase': [], 'sale': []}
        products = MoveLine.search(period + [('display_type', '=', 'product'),
                                             ('journal_id.type', 'in', ('sale', 'purchase'))],
                                   order='date, move_id, sequence, id')
        for move, lines in products.grouped('move_id').items():
            partner = move.commercial_partner_id
            for number, line in enumerate(lines, start=1):
                value, vat, tax_code, fcy = self._line_values(line, tag_codes)
                common = {
                    'InvoiceDate': move.invoice_date or move.date,
                    'InvoiceNo': move.ref if line.journal_id.type == 'purchase' and move.ref else move.name,
                    'PermitNo': move.ref if tax_code == 'IM' else '',
                    'TransactionID': move.name, 'LineNo': number, 'ProductDescription': line.name or '',
                    'VATValueAED': vat, 'TaxCode': tax_code, 'FCYCode': fcy.get('FCYCode', ''),
                }
                if line.journal_id.type == 'purchase':
                    listings['purchase'].append({
                        **common, 'SupplierName': partner.name or '', 'SupplierTRN': _clean_trn(partner.vat),
                        'PurchaseValueAED': value, 'PurchaseFCY': fcy.get('FCY', ''), 'VATFCY': fcy.get('VATFCY', ''),
                    })
                else:
                    listings['sale'].append({
                        **common, 'CustomerName': partner.name or '', 'CustomerTRN': _clean_trn(partner.vat),
                        'Country': partner.country_id.code or '', 'SupplyValueAED': value,
                        'SupplyFCY': fcy.get('FCY', ''), 'VATFCY': fcy.get('VATFCY', ''),
                    })

        # general ledger: every posted item, by account, with the running balance from the opening balance
        opening = defaultdict(float)
        for account, balance in MoveLine._read_group(
                [('company_id', 'child_of', company.id), ('parent_state', '=', 'posted'),
                 ('date', '<', self.date_from), ('account_id.include_initial_balance', '=', True)],
                ['account_id'], ['balance:sum']):
            opening[account.id] = balance
        ledger = []
        items = MoveLine.search(period, order='date, move_id, id').sorted(
            lambda item: (item.account_id.code or '', item.date, item.move_id.id, item.id))
        running = dict(opening)
        for item in items:
            running[item.account_id.id] = running.get(item.account_id.id, 0.0) + item.balance
            move = item.move_id
            ledger.append({
                'TransactionDate': item.date, 'AccountID': item.account_id.code or '',
                'AccountName': item.account_id.name or '', 'TransactionDescription': item.name or move.ref or '',
                'Name': move.commercial_partner_id.name or '', 'TransactionID': move.name,
                'SourceDocumentID': move.ref or move.invoice_origin or '', 'SourceType': move.journal_id.name,
                'Debit': item.debit, 'Credit': item.credit, 'Balance': running[item.account_id.id],
            })
        return {
            'company': {
                'CompanyName': company.name, 'TRN': _clean_trn(company.vat), 'PeriodStart': self.date_from,
                'PeriodEnd': self.date_to, 'FAFCreationDate': fields.Date.context_today(self),
                'ProductVersion': 'Odoo %s' % release.major_version, 'FAFVersion': faf_file.FAF_VERSION,
            },
            'purchases': listings['purchase'],
            'supplies': listings['sale'],
            'ledger': ledger,
            'currency': company.currency_id.name,
        }

    def action_generate(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(self.env._("The start date is after the end date."))
        if not self.env.user.has_group('account.group_account_readonly'):
            raise UserError(self.env._("Only accounting users can create the FTA Audit File."))
        filename = 'FAF_%s_%s_%s.csv' % (_clean_trn(self.company_id.vat) or self.company_id.id,
                                         self.date_from.strftime('%Y%m%d'), self.date_to.strftime('%Y%m%d'))
        content = faf_file.build_csv(self._build_data())
        self.write({'faf_file': BinaryBytes(content, filename), 'faf_filename': filename})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("FTA Audit File"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
