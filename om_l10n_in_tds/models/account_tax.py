from odoo import api, fields, models


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_tds_section_id = fields.Many2one(
        'om.l10n.in.tds.section', string='TDS / TCS Section', index='btree_not_null',
        compute='_compute_om_tds_section_id', store=True, readonly=False,
        help="Section of the Income-tax Act this tax deducts or collects under. Found from the tax grid of the "
             "tax; drives the thresholds, the lower deduction certificates and the quarterly statements.")

    @api.depends('l10n_in_tax_type', 'invoice_repartition_line_ids.tag_ids', 'refund_repartition_line_ids.tag_ids')
    def _compute_om_tds_section_id(self):
        Section = self.env['om.l10n.in.tds.section']
        for tax in self:
            if tax.l10n_in_tax_type in ('tds', 'tcs'):
                tax.om_tds_section_id = tax.om_tds_section_id or Section._match_tax(tax)
            else:
                tax.om_tds_section_id = False

    @api.model
    def _om_tds_link_sections(self):
        """ Link the Indian TDS/TCS taxes of every company to their section (install, new sections). """
        taxes = self.with_context(active_test=False).search([
            ('l10n_in_tax_type', 'in', ('tds', 'tcs')), ('om_tds_section_id', '=', False)])
        Section = self.env['om.l10n.in.tds.section']
        for tax in taxes:
            section = Section._match_tax(tax)
            if section:
                tax.om_tds_section_id = section

    def _prepare_base_line_for_taxes_computation(self, record, **kwargs):
        # EXTENDS 'account': a vendor bill line whose TDS was set by the rules (threshold, certificate, missing
        # PAN) gives its own withholding amount instead of the tax rate, for the bill and the payment wizard.
        base_line = super()._prepare_base_line_for_taxes_computation(record, **kwargs)
        manual = None
        if isinstance(record, models.BaseModel) and record._name == 'account.move.line':
            manual = record._om_tds_manual_tax_amounts(base_line)
        elif isinstance(record, dict):
            manual = record.get('_om_tds_manual')
        if manual:
            base_line['_om_tds_manual'] = manual
            base_line['manual_tax_amounts'] = {**(base_line.get('manual_tax_amounts') or {}), **manual}
        return base_line
