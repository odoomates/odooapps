from odoo import Command, api, models

from .rates import TAX_GROUP, rate_of_year, template_ids

# the context key that keeps the withholding taxes of the lines as they are
KEEP = 'om_cl_honorarios_keep_tax'
BILL_TYPES = ('in_invoice', 'in_refund', 'in_receipt')


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def _om_cl_honorarios_taxes(self, company):
        """The second category withholding taxes of ``company`` (archived ones included): the taxes of the tax group
        of the Chilean localization."""
        group = self.env['account.chart.template'].with_company(company).ref(TAX_GROUP, raise_if_not_found=False)
        if not group:
            return self.env['account.tax']
        return self.env['account.tax'].with_context(active_test=False).search([
            ('tax_group_id', '=', group.id), ('type_tax_use', '=', 'purchase'),
        ])

    @api.model
    def _om_cl_honorarios_tax_of_year(self, company, year, family=None):
        """The withholding tax of ``company`` for the calendar year ``year`` (Ley 21.133), or an empty recordset."""
        rate = rate_of_year(year)
        if rate is None:
            return self.env['account.tax']
        chart = self.env['account.chart.template'].with_company(company)
        family = self._om_cl_honorarios_taxes(company) if family is None else family
        for template_id in template_ids(year):
            tax = chart.ref(template_id, raise_if_not_found=False)
            if tax and tax in family:
                return tax
        # a tax of the family at the rate of the year, the active ones first
        found = family.filtered(lambda tax: tax.amount_type == 'percent' and abs(tax.amount + rate) < 0.001)
        return found.sorted(lambda tax: (not tax.active, tax.sequence, tax.id))[:1]

    def _om_cl_honorarios_switches(self):
        """{line: taxes} of the draft Chilean vendor bills of ``self`` whose withholding tax is not the one of the
        year of the bill date (for a credit note of a bill, the year of the bill)."""
        switches = {}
        for move in self:
            if (move.state != 'draft' or move.move_type not in BILL_TYPES or not move.invoice_date
                    or move.company_id.account_fiscal_country_id.code != 'CL'):
                continue
            family = self._om_cl_honorarios_taxes(move.company_id)
            if not family:
                continue
            # a credit note of a bill reverses the withholding of the bill: the year of the bill
            day = move.invoice_date
            if move.move_type == 'in_refund' and move.reversed_entry_id.invoice_date:
                day = move.reversed_entry_id.invoice_date
            target = self._om_cl_honorarios_tax_of_year(move.company_id, day.year, family)
            if not target:
                continue
            for line in move.invoice_line_ids:
                withholding = line.tax_ids & family
                if withholding and withholding != target:
                    switches[line] = (line.tax_ids - withholding) | target
        return switches

    def _om_cl_sync_honorarios(self):
        """Put the withholding tax of the year of the bill date on the lines of the draft vendor bills; the posted
        bills are never changed."""
        if self.env.context.get(KEEP):
            return
        by_move = {}
        for line, taxes in self._om_cl_honorarios_switches().items():
            by_move.setdefault(line.move_id, []).append(Command.update(line.id, {'tax_ids': [Command.set(taxes.ids)]}))
        for move, commands in by_move.items():
            move.with_context(**{KEEP: True}).write({'invoice_line_ids': commands})

    @api.onchange('invoice_date')
    def _onchange_om_cl_honorarios_date(self):
        for line, taxes in self._om_cl_honorarios_switches().items():
            line.tax_ids = taxes

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        moves._om_cl_sync_honorarios()
        return moves

    def write(self, vals):
        result = super().write(vals)
        if {'invoice_date', 'invoice_line_ids', 'line_ids'} & set(vals):
            self._om_cl_sync_honorarios()
        return result

    def _post(self, soft=True):
        self._om_cl_sync_honorarios()
        return super()._post(soft)
