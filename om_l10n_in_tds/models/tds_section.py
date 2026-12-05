from datetime import date

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# The Income-tax Act 2025 replaces the Income-tax Act 1961 for amounts paid or credited from this date.
NEW_ACT_START = date(2026, 4, 1)


def act_for_date(day):
    return '2025' if day and day >= NEW_ACT_START else '1961'


def fiscal_year_bounds(day):
    """ Indian financial (tax) year of a date: 1 April to 31 March. """
    start_year = day.year if day.month >= 4 else day.year - 1
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


class OmL10nInTdsSection(models.Model):
    _name = 'om.l10n.in.tds.section'
    _description = 'TDS / TCS Section'
    _order = 'act desc, sequence, id'

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    name = fields.Char(string='Nature of Payment', required=True, translate=True)
    code = fields.Char(string='Section', required=True)
    act = fields.Selection([
        ('1961', 'Income-tax Act 1961'),
        ('2025', 'Income-tax Act 2025'),
    ], required=True, default='2025',
        help="The Income-tax Act 2025 applies to amounts paid or credited from 1 April 2026.")
    kind = fields.Selection([('tds', 'TDS'), ('tcs', 'TCS')], required=True, default='tds')
    tag_name = fields.Char(
        string='Tax Grid', required=True,
        help="Name of the tax grid (tag) set on the tax lines of the taxes of this section, as in the TDS/TCS tax "
             "reports of the Indian localization.")
    tax_rate = fields.Float(
        string='Rate Filter', digits=(16, 4),
        help="When several sections share one tax grid, a tax goes to the section of its rate.")
    form = fields.Selection([
        ('26Q', '26Q / 140 - residents'),
        ('27Q', '27Q / 144 - non-residents'),
        ('27EQ', '27EQ / 143 - TCS'),
        ('24Q', '24Q / 138 - salary (not covered)'),
        ('challan', 'Challan-cum-statement (not in quarterly returns)'),
    ], string='Quarterly Statement', required=True, default='26Q')
    return_code = fields.Char(
        string='Code in the Statement',
        help="Section or collection code of the e-TDS/TCS statement (Annexure 2 of the Protean file format).")
    return_code_to_check = fields.Boolean(
        string='Code to Check',
        help="The statement splits this section into several codes: check the code against the nature of your "
             "payments.")
    deductee_kind = fields.Selection([
        ('individual', 'Individual or HUF'),
        ('other', 'Other than individual or HUF'),
    ], help="When the other Act splits the section by deductee, the one matching the deductee's PAN is used.")
    equivalent_id = fields.Many2one(
        'om.l10n.in.tds.section', string='Equivalent in the Other Act', index='btree_not_null',
        help="Used to report an amount under the section of the Act in force on its date.")
    threshold_ids = fields.One2many('om.l10n.in.tds.threshold', 'section_id', string='Thresholds')
    excess_only = fields.Boolean(
        string='Only Above the Aggregate Limit',
        help="Tax applies only to the part of the year's aggregate above the limit (purchase of goods).")
    turnover_limit = fields.Monetary(
        currency_field='currency_id',
        help="The section applies only when the company's turnover of the previous year is above this amount.")
    no_pan_min_rate = fields.Float(
        string='Minimum Rate without PAN', digits=(16, 4), default=20.0,
        help="Without a valid PAN, tax is deducted at twice the rate or this rate, whichever is higher.")
    no_pan_fixed_rate = fields.Float(
        string='Fixed Rate without PAN', digits=(16, 4),
        help="When set, this rate applies without a valid PAN instead of the rule above.")
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.ref('base.INR'))
    tax_ids = fields.One2many('account.tax', 'om_tds_section_id', string='Taxes')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for section in self:
            section.display_name = '%s - %s' % (section.code, section.name) if section.code else section.name

    @api.constrains('equivalent_id', 'act')
    def _check_equivalent(self):
        for section in self:
            if section.equivalent_id and section.equivalent_id.act == section.act:
                raise ValidationError(self.env._("The equivalent of a section must belong to the other Act."))

    # ------------------------------------------------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------------------------------------------------

    def _family(self):
        """ This section and its equivalents in the other Act: amounts of one year count together whichever Act
        the tax of a bill refers to. """
        self.ensure_one()
        return self | self.equivalent_id | self.search([('equivalent_id', '=', self.id)])

    def _for_date(self, day, pan_type=False, rate=0.0):
        """ The section of the Act in force on a date: this one or its equivalent. """
        self.ensure_one()
        act = act_for_date(day)
        if self.act == act:
            return self
        candidates = (self.equivalent_id | self.with_context(active_test=False).search(
            [('equivalent_id', '=', self.id)])).filtered(lambda s: s.act == act)
        if len(candidates) > 1 and pan_type:
            kind = 'individual' if pan_type in ('p', 'h') else 'other'
            candidates = candidates.filtered(lambda s: s.deductee_kind in (kind, False)) or candidates
        if len(candidates) > 1 and rate:
            candidates = candidates.filtered(lambda s: not s.tax_rate or s.tax_rate == rate) or candidates
        return candidates[:1] or self

    def _threshold(self, day):
        self.ensure_one()
        return self.threshold_ids.filtered(
            lambda t: t.date_from <= day and (not t.date_to or t.date_to >= day)).sorted('date_from')[-1:]

    def _no_pan_rate(self, rate):
        self.ensure_one()
        if self.no_pan_fixed_rate:
            return max(self.no_pan_fixed_rate, rate)
        return max(rate * 2.0, self.no_pan_min_rate, rate)

    @api.model
    def _match_tax(self, tax):
        """ Section of a tax, found by the tax grid of its tax repartition lines. """
        names = {
            (tag.name or '').lstrip('+-').strip()
            for tag in (tax.invoice_repartition_line_ids | tax.refund_repartition_line_ids).tag_ids
        }
        names.discard('')
        if not names:
            return self._match_tax_name(tax)
        sections = self.with_context(active_test=False).search([('tag_name', 'in', list(names))])
        if len(sections) > 1:
            sections = sections.filtered(lambda s: s.tax_rate == abs(tax.amount)) or sections
        return sections[:1]

    def _match_tax_name(self, tax):
        """ Section of a tax without tax grid (TDS deducted by customers), found by the section in its name. """
        name = ' %s ' % ' '.join((tax.with_context(lang='en_US').name or '').upper().split())
        kind_sections = self.with_context(active_test=False).search([
            ('kind', '=', tax.l10n_in_tax_type), ('tag_name', '!=', False)])
        found = kind_sections.filtered(lambda s: ' %s ' % ' '.join(s.tag_name.upper().split()) in name)
        if not found:
            return self.browse()
        longest = max(len(s.tag_name) for s in found)
        found = found.filtered(lambda s: len(s.tag_name) == longest)
        return (found.filtered(lambda s: s.tax_rate == abs(tax.amount)) or found)[:1]


class OmL10nInTdsThreshold(models.Model):
    _name = 'om.l10n.in.tds.threshold'
    _description = 'TDS / TCS Threshold'
    _order = 'section_id, date_from desc'

    section_id = fields.Many2one('om.l10n.in.tds.section', required=True, ondelete='cascade', index=True)
    date_from = fields.Date(required=True, help="First day the limits apply (start of a financial year).")
    date_to = fields.Date(help="Last day the limits apply; empty when still in force.")
    single_limit = fields.Monetary(
        string='Single Transaction Limit', currency_field='currency_id',
        help="Tax applies when one amount paid or credited is above this limit.")
    aggregate_limit = fields.Monetary(
        string='Yearly Aggregate Limit', currency_field='currency_id',
        help="Tax applies when the amounts paid or credited to the same deductee (PAN) in the financial year "
             "are above this limit.")
    monthly_limit = fields.Monetary(
        string='Monthly Limit', currency_field='currency_id',
        help="Tax applies when the amounts of one month to the same deductee are above this limit (rent).")
    currency_id = fields.Many2one(related='section_id.currency_id')

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for threshold in self:
            if threshold.date_to and threshold.date_to < threshold.date_from:
                raise ValidationError(self.env._("A threshold cannot end before it starts."))
