from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.report_ca3 import _Ca3Evaluator


class AccountTaxClosingWizard(models.TransientModel):
    _inherit = 'account.tax.closing.wizard'

    fr_refund_account_id = fields.Many2one('account.account', string='VAT Refund', check_company=True)
    fr_similar_tax_account_id = fields.Many2one('account.account', string='Similar Taxes Payable', check_company=True)
    fr_excise_payable_account_id = fields.Many2one(
        'account.account', string='Energy Excise Payable', check_company=True
    )
    fr_excise_refund_account_id = fields.Many2one('account.account', string='Energy Excise Refund', check_company=True)

    @api.model
    def default_get(self, fields):
        values = super().default_get(fields)
        company = self.env['res.company'].browse(values.get('company_id')) or self.env.company
        proposed = company._om_prefill_values() if company.account_fiscal_country_id.code == "FR" else {}
        for name in self._fr_destination_fields():
            if name in fields and name not in values:
                values[name] = (company[name] or proposed.get(name) or self.env["account.account"]).id
        return values

    def _fr_destination_fields(self):
        return (
            'fr_refund_account_id',
            'fr_similar_tax_account_id',
            'fr_excise_payable_account_id',
            'fr_excise_refund_account_id',
        )

    def action_close(self):
        result = super().action_close()
        if self.step != 'lock' and self._om_uses_fiscal_rounding():
            self.company_id.sudo().write({name: self[name].id for name in self._fr_destination_fields()})
        return result

    @api.depends(
        'company_id.account_fiscal_country_id',
        'company_id.fr_fiscal_closing_enabled',
        'company_id.parent_id',
        'company_id.child_ids',
    )
    def _compute_fiscal_rounding(self):
        return super()._compute_fiscal_rounding()

    def _om_uses_fiscal_rounding(self):
        self.ensure_one()
        return (
            self.company_id.account_fiscal_country_id.code == 'FR'
            and self.company_id.fr_fiscal_closing_enabled
            and not self.company_id.parent_id
            and not self.company_id.child_ids
        ) or super()._om_uses_fiscal_rounding()

    def _fr_ca3_net(self, evaluator):
        def box(code):
            return evaluator._term(evaluator.report.id, code, 'balance') or 0.0

        return (
            box('box_26_external')
            + box('box_27')
            - box('box_28')
            - box('box_29')
            - box('box_Z5')
            + box('box_Y5')
        )

    def _fr_check_rounding_difference(self, net, declared, books, unrounded):
        currency = self.company_id.currency_id
        accounting_difference = currency.round(net - unrounded)
        return_difference = currency.round(declared - books)

        # Allow a small residual from accounting tax rounding,
        # but never treat a material return adjustment as rounding.
        if (
            currency.compare_amounts(abs(accounting_difference), 0.50) > 0
            or not currency.is_zero(return_difference)
        ):
            raise UserError(self.env._(
                'The CA3 closing cannot be created because the difference '
                'between accounting and the tax return is not explained by rounding.\n\n'
                'Accounting balance: %(accounting).2f EUR\n'
                'CA3 balance: %(declared).2f EUR\n'
                'Difference: %(difference).2f EUR\n\n'
                'Review the tax grids, accounting entries and tax return adjustments.',
                accounting=net,
                declared=declared,
                difference=currency.round(net - declared),
            ))

    def _om_tax_destination_lines(self, net, carried):
        self.ensure_one()
        if not self._om_uses_fiscal_rounding():
            return super()._om_tax_destination_lines(net, carried)
        report = self.env.ref('l10n_fr_account.tax_report')
        self.env.flush_all()
        options = {
            'date_from': self.date_from, 'date_to': self.date_to,
            'target_move': 'posted', 'used_context': {'company_id': self.company_id.id},
        }
        env = self.with_company(self.company_id).env
        evaluator = _Ca3Evaluator(env, report, options, carried_credit=carried)

        books = self._fr_ca3_net(evaluator)
        unrounded_evaluator = _Ca3Evaluator(
            env, report, options, carried_credit=carried,
            fiscal_rounding=False,
        )
        unrounded = self._fr_ca3_net(unrounded_evaluator)

        # Use the adjusted figures of the associated tax return.
        return_id = self.env.context.get('om_tax_return_id')
        if return_id and 'om.tax.return' in env:
            tax_return = env['om.tax.return'].browse(return_id).exists()
            if not tax_return or (
                tax_return.company_id != self.company_id
                or tax_return.report_id != report
                or tax_return.date_from != self.date_from
                or tax_return.date_to != self.date_to
            ):
                raise UserError(self.env._(
                    'The closing period differs from the tax return.'))

            evaluator = _Ca3Evaluator(
                env, report, options, carried_credit=carried,
            )
            evaluator.apply_tax_return(
                tax_return, use_stored=True,
            )

        def box(code):
            return evaluator._term(report.id, code, 'balance') or 0.0

        currency = self.company_id.currency_id
        if currency.compare_amounts(box('box_22'), carried):
            raise UserError(self.env._(
                'The CA3 carryover differs from the accounting credit. Review the previous return first.'
            ))
        credit, refund, aa = (box(code) for code in ('box_25', 'box_26_external', 'box_AA'))
        if (any(currency.compare_amounts(value, 0) < 0 for value in (credit, refund, aa))
                or currency.compare_amounts(refund + aa, credit) > 0):
            raise UserError(self.env._('CA3: boxes 26 and AA must be non-negative and their sum cannot exceed box 25.'))
        if any(not currency.is_zero(box(code)) for code in ('box_AA', 'box_AB', 'box_Y6')):
            raise UserError(self.env._('VAT group allocations are not supported by this closing.'))
        if currency.compare_amounts(box('box_32'), box('box_28') + box('box_29') + box('box_Z5')):
            raise UserError(self.env._('Review the CA3 total payable before closing.'))
        labels = {
            '26': self.env._('VAT refund requested'),
            '27': self.env._('VAT credit carried forward'),
            '28': self.env._('VAT payable'),
            '29': self.env._('Similar taxes payable'),
            'Z5': self.env._('Energy excise payable'),
            'Y5': self.env._('Energy excise refund'),
        }
        destinations = []
        for code, amount, account in (
            ('26', refund, self.fr_refund_account_id),
            ('27', box('box_27'), self.receivable_account_id),
            ('28', -box('box_28'), self.payable_account_id),
            ('29', -box('box_29'), self.fr_similar_tax_account_id),
            ('Z5', -box('box_Z5'), self.fr_excise_payable_account_id),
            ('Y5', box('box_Y5'), self.fr_excise_refund_account_id),
        ):
            if currency.is_zero(amount):
                continue
            if not account:
                raise UserError(self.env._('Choose the destination account for CA3 box %s.', code))
            if code != '27' and account == self.receivable_account_id:
                raise UserError(self.env._(
                    'Use a separate account from the VAT credit carried forward for CA3 box %s.', code
                ))
            destinations.append({'name': labels[code],
                                 'account_id': account.id, 'balance': currency.round(amount)})
        declared = currency.round(sum(line['balance'] for line in destinations))
        self._fr_check_rounding_difference(net, declared, books, unrounded)
        return destinations

    def _om_rounded_tax_balance(self, net, carried):
        if not self._om_uses_fiscal_rounding():
            return super()._om_rounded_tax_balance(net, carried)
        return self.company_id.currency_id.round(sum(
            line['balance'] for line in self._om_tax_destination_lines(net, carried)))
