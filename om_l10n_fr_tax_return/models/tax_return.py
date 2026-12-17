from odoo import api, fields, models
from odoo.exceptions import UserError


class OmTaxReturn(models.Model):
    _inherit = 'om.tax.return'

    fr_credit_error = fields.Char(compute='_compute_fr_credit_error')
    fr_fix_aa = fields.Boolean(compute='_compute_fr_credit_error')
    fr_fix_refund = fields.Boolean(compute='_compute_fr_credit_error')

    def _om_manage_carryovers(self):
        self.ensure_one()
        report = self.env.ref(
            'l10n_fr_account.tax_report', raise_if_not_found=False)
        return bool(
            report
            and self.report_id == report
            and self.company_id.account_fiscal_country_id.code == 'FR'
        ) or super()._om_manage_carryovers()

    def _fr_credit_lines(self):
        self.ensure_one()
        report = self.env.ref('l10n_fr_account.tax_report', raise_if_not_found=False)
        if not report or self.report_id != report or self.company_id.account_fiscal_country_id.code != 'FR':
            return {}
        return {line.report_line_id.code: line for line in self.line_ids
                if line.report_line_id.code in ('box_25', 'box_26_external', 'box_AA')}

    def _fr_credit_values(self):
        lines = self._fr_credit_lines()
        if len(lines) != 3:
            return None
        return tuple(lines[code].base for code in ('box_25', 'box_26_external', 'box_AA'))

    def _fr_credit_issue(self):
        values = self._fr_credit_values()
        if values is None:
            return False
        credit, refund, aa = values
        currency = self.currency_id
        if any(currency.compare_amounts(v, 0) < 0 for v in values):
            return self.env._('CA3: credit allocations cannot be negative.')
        if currency.compare_amounts(refund + aa, credit) > 0:
            return self.env._(
                'CA3: boxes 26 and AA exceed the available credit by %(excess)s EUR. '
                'Maximum AA: %(aa)s EUR; maximum refund: %(refund)s EUR.',
                              excess=currency.round(refund + aa - credit),
                              aa=max(0, currency.round(credit - refund)),
                              refund=max(0, currency.round(credit - aa)))
        return False

    @api.depends('report_id', 'company_id', 'line_ids.base', 'line_ids.is_input', 'line_ids.report_line_id')
    def _compute_fr_credit_error(self):
        for record in self:
            record.fr_credit_error = record._fr_credit_issue()
            lines = record._fr_credit_lines()
            values = record._fr_credit_values()
            record.fr_fix_aa = record.fr_fix_refund = False
            if values is not None and record.fr_credit_error:
                credit, refund, aa = values
                record.fr_fix_aa = lines['box_AA'].is_input and refund >= 0 and refund <= credit
                record.fr_fix_refund = lines['box_26_external'].is_input and aa >= 0 and aa <= credit

    def _fr_fix_credit(self, code):
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(self.env._('Reset the return to draft first.'))
        values = self._fr_credit_values()
        lines = self._fr_credit_lines()
        if values is None or not self._fr_credit_issue() or not lines[code].is_input:
            raise UserError(self.env._('This allocation cannot be corrected automatically.'))
        credit, refund, aa = values
        other = refund if code == 'box_AA' else aa
        if other < 0 or other > credit:
            raise UserError(self.env._('Correct the other allocation first.'))
        current = aa if code == 'box_AA' else refund
        line = lines[code]
        currency = self.currency_id
        target = currency.round(max(0, min(current, credit - other)))

        adjustments = self.adjustment_ids.filtered(
            lambda adjustment: adjustment.line_id == line
        )
        computed = currency.round(
            line.books_base + sum(adjustments.mapped('base'))
        )
        delta = currency.round(target - computed)

        if not currency.is_zero(delta):
            if len(adjustments) == 1:
                adjustments.write({
                    'base': currency.round(adjustments.base + delta),
                })
            else:
                self.env[self._om_adjustment_model].create({
                    'return_id': self.id,
                    'line_id': line.id,
                    'reason': 'other',
                    'base': delta,
                })

        if line.is_manual:
            line.action_reset_to_computed()

        self._om_refresh()
        self._om_run_checks()
        return True

    def action_fr_fix_aa(self):
        return self._fr_fix_credit('box_AA')

    def action_fr_fix_refund(self):
        return self._fr_fix_credit('box_26_external')

    def _om_check_values(self):
        checks = super()._om_check_values()
        issue = self._fr_credit_issue()
        if issue:
            checks.append({'severity': 'error', 'code': 'fr_credit_allocation', 'message': issue,
                           'move_id': False, 'partner_id': False})
        return checks

    def _fr_require_credit_consistency(self):
        for record in self:
            issue = record._fr_credit_issue()
            if issue:
                raise UserError(issue)

    def action_file(self):
        self._fr_require_credit_consistency()
        return super().action_file()

    def action_close_taxes(self):
        self._fr_require_credit_consistency()
        return super().action_close_taxes()
