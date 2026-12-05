from odoo import api, fields, models
from odoo.exceptions import UserError

# Which box a reason belongs to follows secondary guides on the VAT 201 form, NOT CONFIRMED against the FTA
# user guide of the return.
ADJUSTMENT_REASONS = [
    ('bad_debt', 'Bad debt relief'),
    ('unpaid_bills', 'Input tax of bills unpaid after six months'),
    ('apportionment', 'Input tax apportionment'),
    ('capital_assets', 'Capital assets scheme'),
    ('error', 'Correction of an error (up to AED 10,000)'),
    ('customs', 'Customs correction of imported goods'),
    ('other', 'Other'),
]


class AccountReportExternalValue(models.Model):
    _inherit = 'account.report.external.value'

    om_ae_reason = fields.Selection(
        ADJUSTMENT_REASONS, string='UAE VAT Adjustment Reason',
        help="Why the box of the UAE VAT 201 return is adjusted.")

    def _om_ae_check_filed(self):
        """An adjustment of the UAE VAT 201 return cannot change once the return of its period is filed."""
        report = self.env.ref('l10n_ae.tax_report', raise_if_not_found=False)
        if not report:
            return
        Return = self.env['om.l10n.ae.vat.return'].sudo()
        for value in self.filtered(lambda v: v.target_report_expression_id.report_line_id.report_id == report):
            filed = Return.search_count([
                ('company_id', '=', value.company_id.id), ('state', '=', 'filed'),
                ('date_from', '<=', value.date), ('date_to', '>=', value.date)], limit=1)
            if filed:
                raise UserError(self.env._(
                    "The VAT 201 return of %(date)s is filed: its adjustments cannot change. Reset the return to "
                    "draft first.", date=value.date))

    @api.model_create_multi
    def create(self, vals_list):
        values = super().create(vals_list)
        values._om_ae_check_filed()
        return values

    def write(self, vals):
        self._om_ae_check_filed()
        result = super().write(vals)
        self._om_ae_check_filed()
        return result

    def unlink(self):
        self._om_ae_check_filed()
        return super().unlink()
