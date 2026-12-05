from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools import format_amount

from .tds_section import fiscal_year_bounds


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_tds_check = fields.Html(
        string='TDS Check', compute='_compute_om_tds_check', sanitize=False,
        help="Thresholds, running totals, certificates and PAN status of the TDS of this bill.")
    om_tds_check_needed = fields.Boolean(compute='_compute_om_tds_check')

    @api.depends('line_ids.tax_ids', 'line_ids.price_unit', 'line_ids.quantity', 'line_ids.discount',
                 'line_ids.om_tds_applied', 'line_ids.om_tds_amount_currency', 'line_ids.om_tds_base_currency')
    def _compute_withholding_total_amount(self):
        # EXTENDS 'l10n_account_withholding_tax': the TDS set by the rules counts too.
        return super()._compute_withholding_total_amount()

    # ------------------------------------------------------------------------------------------------------------
    # Rules
    # ------------------------------------------------------------------------------------------------------------

    def _om_tds_lines(self):
        """ Vendor bill lines with a withholding TDS tax of a section. Refunds keep the rate of the tax; they
        reduce the totals of the year. """
        self.ensure_one()
        if self.move_type != 'in_invoice' or self.country_code != 'IN':
            return self.env['account.move.line']
        return self.invoice_line_ids.filtered(lambda line: line.display_type == 'product' and any(
            tax.is_withholding_tax and tax.om_tds_section_id.kind == 'tds' for tax in line.tax_ids))

    @api.model
    def _om_tds_line_tax(self, line):
        return line.tax_ids.filtered(lambda t: t.is_withholding_tax and t.om_tds_section_id.kind == 'tds')[:1]

    def _om_tds_deductee(self):
        self.ensure_one()
        partner = self.commercial_partner_id
        pan = partner.l10n_in_pan_entity_id
        partners = pan.partner_ids.commercial_partner_id | partner if pan else partner
        return partner, pan, partners

    def _om_tds_history_domain(self, partners, family, date_from, date_to):
        self.ensure_one()
        return [
            ('company_id', 'child_of', self.company_id.root_id.id),
            ('parent_state', '=', 'posted'),
            ('display_type', '=', 'product'),
            ('move_id', '!=', self._origin.id or 0),
            ('move_id.move_type', 'in', ('in_invoice', 'in_refund')),
            ('move_id.commercial_partner_id', 'in', partners.ids),
            ('tax_ids', 'in', family.with_context(active_test=False).tax_ids.ids),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
        ]

    def _om_tds_evaluate(self):
        """ Compute the TDS of each TDS line of the bill from the thresholds, certificates and PAN of the deductee.

        :return: {line: values} with the om_tds_* values to write and a note explaining the result.
        """
        self.ensure_one()
        result = {}
        lines = self._om_tds_lines()
        if not lines:
            return result
        company = self.company_id
        day = self.date or self.invoice_date or fields.Date.context_today(self)
        fy_start, fy_end = fiscal_year_bounds(day)
        month_start = day.replace(day=1)
        partner, pan, partners = self._om_tds_deductee()
        MoveLine = self.env['account.move.line']
        Certificate = self.env['om.l10n.in.tds.certificate']
        running = {}  # amounts of earlier lines of this bill, per section family
        for line in lines:
            tax = self._om_tds_line_tax(line)
            section = tax.om_tds_section_id
            family = section._family()
            key = tuple(sorted(family.ids))
            done = running.setdefault(key, {'base': 0.0, 'month': 0.0, 'cert': {}, 'undeducted': 0.0})
            rate = abs(tax.amount)
            amount = line.balance  # company currency
            notes = []
            history = MoveLine.search(self._om_tds_history_domain(partners, family, fy_start, fy_end))
            previous = sum(history.mapped('balance')) + done['base']
            month_total = sum(history.filtered(lambda h: h.date >= month_start).mapped('balance')) + done['month']
            threshold = section._threshold(day)
            values = {
                'om_tds_applied': True, 'om_tds_tax_id': tax.id, 'om_tds_source_subtotal': line.price_subtotal,
                'om_tds_extra_base': 0.0, 'om_tds_reason': False, 'om_tds_certificate_id': False,
                'om_tds_certificate_base': 0.0,
            }
            base = amount
            effective_rate = rate
            required = True
            deduction = pan.tds_deduction if pan else 'normal'
            fmt = lambda value: format_amount(self.env, value, company.currency_id)  # noqa: E731

            if section.turnover_limit and company.om_tds_previous_turnover \
                    and company.om_tds_previous_turnover <= section.turnover_limit:
                required = False
                notes.append(self.env._("Not applicable: the turnover of the previous year is not above %s.",
                                        fmt(section.turnover_limit)))
            elif deduction == 'no':
                required = False
                notes.append(self.env._("No deduction is set on the PAN of %s.", partner.display_name))
            elif pan and pan.om_tds_transporter and section._family().filtered(
                    lambda s: s.code.startswith(('194C', '393(1) Sl.6(i)'))):
                required = False
                values['om_tds_reason'] = 'T'
                notes.append(self.env._("Transporter with a declaration: no deduction."))
            elif pan and pan.om_tds_declaration_until and pan.om_tds_declaration_until >= day:
                required = False
                values['om_tds_reason'] = 'B'
                notes.append(self.env._("Declaration of no deduction valid until %s.", pan.om_tds_declaration_until))
            elif threshold:
                total = previous + amount
                notes.append(self.env._("Year total for this PAN and section: %(total)s (earlier %(before)s).",
                                        total=fmt(total), before=fmt(previous)))
                if section.excess_only and threshold.aggregate_limit:
                    limit = threshold.aggregate_limit
                    taxable = max(0.0, total - limit) - max(0.0, previous - limit)
                    if taxable <= 0.0 and amount > 0.0:
                        required = False
                        values['om_tds_reason'] = 'Y'
                        notes.append(self.env._("Below the yearly limit of %s.", fmt(limit)))
                    elif amount > 0.0:
                        values['om_tds_extra_base'] = taxable - amount
                        base = taxable
                        if taxable < amount:
                            notes.append(self.env._("Tax on the part above %s only.", fmt(limit)))
                else:
                    crossed = []
                    if threshold.single_limit and abs(amount) > threshold.single_limit:
                        crossed.append('single')
                    if threshold.aggregate_limit and total > threshold.aggregate_limit:
                        crossed.append('aggregate')
                    if threshold.monthly_limit and month_total + amount > threshold.monthly_limit:
                        crossed.append('monthly')
                    if not crossed and amount > 0.0:
                        required = False
                        values['om_tds_reason'] = 'Y'
                        limits = [fmt(limit) for limit in (threshold.single_limit, threshold.aggregate_limit,
                                                           threshold.monthly_limit) if limit]
                        notes.append(self.env._("Below the threshold (%s).", ' / '.join(limits)))
                    elif 'aggregate' in crossed and amount > 0.0:
                        # The year's earlier amounts left without TDS while below the limit are taxed now.
                        undeducted = sum(history.filtered(lambda h: h.om_tds_reason == 'Y').mapped('balance')) \
                            - sum(max(extra, 0.0) for extra in history.mapped('om_tds_extra_base')) \
                            + done['undeducted']
                        if undeducted > 0.0:
                            values['om_tds_extra_base'] = undeducted
                            base = amount + undeducted
                            notes.append(self.env._(
                                "Yearly limit of %(limit)s crossed: TDS also on %(earlier)s of earlier bills.",
                                limit=fmt(threshold.aggregate_limit), earlier=fmt(undeducted)))

            if not required:
                effective_rate = 0.0
                tds = 0.0
            elif not pan or pan.om_pan_status == 'inoperative' or deduction == 'higher':
                effective_rate = section._no_pan_rate(rate)
                tds = base * effective_rate / 100.0
                values['om_tds_reason'] = 'C'
                notes.append(self.env._("PAN missing or inoperative: higher rate of %s %%.", effective_rate))
            else:
                certificate = Certificate._om_find(company, pan, family, day)
                tds = base * rate / 100.0
                if certificate:
                    consumed = certificate._om_consumed(exclude_move=self._origin) \
                        + done['cert'].get(certificate.id, 0.0)
                    remaining = certificate.amount_limit - consumed if certificate.amount_limit else base
                    covered = max(0.0, min(base, remaining))
                    if covered > 0.0:
                        tds = covered * certificate.rate / 100.0 + (base - covered) * rate / 100.0
                        effective_rate = tds / base * 100.0 if base else 0.0
                        values.update({
                            'om_tds_reason': 'A', 'om_tds_certificate_id': certificate.id,
                            'om_tds_certificate_base': covered,
                        })
                        done['cert'][certificate.id] = done['cert'].get(certificate.id, 0.0) + covered
                        notes.append(self.env._("Certificate %(number)s at %(rate)s %% on %(amount)s.",
                                                number=certificate.name, rate=certificate.rate, amount=fmt(covered)))
                    else:
                        notes.append(self.env._("Certificate %s fully used: normal rate.", certificate.name))
                elif deduction == 'lower':
                    notes.append(self.env._("Lower deduction is set on the PAN but no valid certificate was found."))

            tds = company.currency_id.round(tds)
            line_rate = abs(line.amount_currency / line.balance) if line.balance else 1.0
            currency = line.currency_id or company.currency_id
            values.update({
                'om_tds_base': abs(base), 'om_tds_amount': abs(tds), 'om_tds_rate': effective_rate,
                'om_tds_base_currency': currency.round(abs(base) * line_rate),
                'om_tds_amount_currency': currency.round(abs(tds) * line_rate),
                'om_tds_note': ' '.join(notes)[:255],
            })
            result[line] = values
            done['base'] += amount
            done['month'] += amount
            if values['om_tds_reason'] == 'Y':
                done['undeducted'] += amount
            done['undeducted'] -= max(values['om_tds_extra_base'], 0.0)
        return result

    def action_om_tds_apply_rules(self):
        """ Set the TDS of the bill lines from the rules (button, and on posting in automatic mode). """
        for move in self:
            for line, values in move._om_tds_evaluate().items():
                line.write(values)
        return True

    def action_om_tds_reset_rules(self):
        for move in self:
            move.invoice_line_ids.filtered('om_tds_applied')._om_tds_reset()
        return True

    def _post(self, soft=True):
        todo = self.filtered(lambda m: m.company_id.om_tds_rules_mode == 'auto' and m._om_tds_lines())
        if len(todo) <= 1:
            todo.action_om_tds_apply_rules()
            return super()._post(soft=soft)
        # Several bills at once: one after the other, so each one counts in the year totals of the next.
        posted = self.env['account.move']
        for move in todo.sorted(lambda m: (m.date, m.id)):
            move.action_om_tds_apply_rules()
            posted |= super(AccountMove, move)._post(soft=soft)
        return posted | super(AccountMove, self - todo)._post(soft=soft)

    @api.depends('move_type', 'partner_id', 'invoice_date', 'date', 'state', 'invoice_line_ids.tax_ids',
                 'invoice_line_ids.price_subtotal', 'invoice_line_ids.om_tds_applied',
                 'invoice_line_ids.om_tds_amount')
    def _compute_om_tds_check(self):
        for move in self:
            move.om_tds_check = False
            move.om_tds_check_needed = False
            if move.state != 'draft' and not move.invoice_line_ids.filtered('om_tds_applied'):
                continue
            lines = move._om_tds_lines()
            if not lines:
                continue
            evaluated = move._om_tds_evaluate() if move.state == 'draft' else {}
            rows = []
            needed = False
            for line in lines:
                values = evaluated.get(line)
                applied = line.om_tds_applied and not (line.currency_id or line.company_currency_id).compare_amounts(
                    line.om_tds_source_subtotal, line.price_subtotal)
                if values:
                    differs = not applied or line.company_currency_id.compare_amounts(
                        line.om_tds_amount, values['om_tds_amount']) or line.om_tds_reason != values['om_tds_reason']
                    needed = needed or differs
                    note, amount, rate = values['om_tds_note'], values['om_tds_amount'], values['om_tds_rate']
                else:
                    differs = False
                    note, amount, rate = line.om_tds_note, line.om_tds_amount, line.om_tds_rate
                rows.append(Markup(
                    '<tr><td>%s</td><td>%s</td><td class="text-end">%s</td><td class="text-end">%s</td>'
                    '<td>%s</td></tr>') % (
                    line.name or '', self._om_tds_line_tax(line).om_tds_section_id.code or '',
                    '%.4f %%' % rate, format_amount(self.env, amount, line.company_currency_id),
                    Markup('<b>%s</b>') % note if differs else note or ''))
            move.om_tds_check_needed = needed
            move.om_tds_check = Markup(
                '<table class="table table-sm mb-0"><thead><tr><th>%s</th><th>%s</th><th class="text-end">%s</th>'
                '<th class="text-end">%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>') % (
                self.env._("Line"), self.env._("Section"), self.env._("Rate"), self.env._("TDS"),
                self.env._("Check"), Markup('').join(rows))
