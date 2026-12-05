import re
from collections import defaultdict

from odoo import api, models
from odoo.fields import Domain

# the categories of the Withholding Return of l10n_sa (tax grids 1(B)_W_G ... 8(T)_W_D)
CATEGORIES = [
    ('1', 'Rent'),
    ('2', 'Air tickets, air freight and maritime freight'),
    ('3', 'Technical and consulting services, international telecommunication'),
    ('4', 'Dividends'),
    ('5', 'Interest on loans, insurance and reinsurance premiums'),
    ('6', 'Royalties'),
    ('7', 'Any other payments'),
    ('8', 'Management fees'),
]
# rates of the General WHT Guideline of ZATCA (May 2026), the rates of the taxes of l10n_sa
STANDARD_RATES = {'1': 5.0, '2': 5.0, '3': 5.0, '4': 5.0, '5': 5.0, '6': 15.0, '7': 15.0, '8': 20.0}
# <category>(<B: base | T: tax>)_W_<G: grossed up, borne by the payer | D: deducted from the payment>
TAG_REGEX = re.compile(r'^([1-8])\((B|T)\)_W_(G|D)$')


class SaWhtMixin(models.AbstractModel):
    _name = 'om.l10n.sa.wht.mixin'
    _description = 'Saudi Withholding Tax Helpers'

    @api.model
    def _om_wht_tags(self):
        """{tag: (category, 'B' or 'T', 'G' or 'D')} of the withholding tax grids of Saudi Arabia."""
        tags = self.env['account.account.tag'].with_context(active_test=False, lang='en_US').search([
            ('applicability', '=', 'taxes'), ('country_id', '=', self.env.ref('base.sa').id),
            ('name', '=like', '%_W_%')])
        result = {}
        for tag in tags:
            match = TAG_REGEX.match(tag.name or '')
            if match:
                result[tag.id] = match.groups()
        return result

    @api.model
    def _om_wht_items(self, company, date_from, date_to):
        """Withholding of the posted journal items dated in the period: the cash basis entries of the grossed-up
        taxes (due when paid) and the withholding lines of the payments, as the Withholding Return of l10n_sa reads
        them (base = balance, tax = minus the balance).

        :return: [{'line', 'partner', 'category', 'grid', 'mode', 'value'}]
        """
        tags = self._om_wht_tags()
        if not tags:
            return []
        MoveLine = self.env['account.move.line']
        domain = Domain([
            ('company_id', 'child_of', company.id),
            ('parent_state', '=', 'posted'),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('tax_tag_ids', 'in', list(tags)),
        ]) & MoveLine._get_tax_exigible_domain()
        items = []
        for line in MoveLine.search(domain, order='date, move_id, id'):
            partner = line.partner_id.commercial_partner_id or line.move_id.commercial_partner_id
            for tag in line.tax_tag_ids:
                if tag.id not in tags:
                    continue
                category, grid, mode = tags[tag.id]
                items.append({
                    'line': line, 'partner': partner, 'category': category, 'grid': grid, 'mode': mode,
                    'value': line.balance if grid == 'B' else -line.balance,
                })
        return items

    @api.model
    def _om_wht_group(self, items, currency):
        """{(partner id, category): {'partner', 'category', 'base', 'tax', 'lines', 'date'}}"""
        groups = defaultdict(lambda: {'base': 0.0, 'tax': 0.0, 'lines': self.env['account.move.line'], 'date': False})
        for item in items:
            group = groups[(item['partner'].id, item['category'])]
            group.update(partner=item['partner'], category=item['category'])
            group['base' if item['grid'] == 'B' else 'tax'] += item['value']
            group['lines'] |= item['line']
            group['date'] = max(group['date'] or item['line'].date, item['line'].date)
        for group in groups.values():
            group['base'] = currency.round(group['base'])
            group['tax'] = currency.round(group['tax'])
        return dict(groups)
