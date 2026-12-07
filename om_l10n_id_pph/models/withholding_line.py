from odoo import fields, models
from odoo.fields import Command


class AccountWithholdingLine(models.AbstractModel):
    _inherit = 'account.withholding.line'

    def _prepare_withholding_lines_commands(self, base_lines, company):
        """Indonesia: the PPh withheld from a payment follows the facility of the income recipient valid on the
        payment date: nothing withheld under an exemption (SKB) or when the government bears the tax (DTP), the
        final rate of PP 23 / PP 55 or the tax treaty rate of the SKD otherwise."""
        commands = super()._prepare_withholding_lines_commands(base_lines, company)
        if company.account_fiscal_country_id.code != 'ID':
            return commands
        partners = {base_line.get('partner_id') for base_line in base_lines if base_line.get('partner_id')}
        if len(partners) != 1:
            return commands
        partner = partners.pop()
        date = self.env.context.get('om_id_pph_date') or fields.Date.context_today(self)
        Facility = self.env['om.l10n.id.pph.facility'].sudo()
        Tax = self.env['account.tax']
        for command in commands:
            if command[0] not in (Command.CREATE, Command.UPDATE) or not isinstance(command[2], dict):
                continue
            values = command[2]
            tax_id = values.get('tax_id') or (command[0] == Command.UPDATE and self.browse(command[1]).tax_id.id)
            tax = Tax.browse(tax_id)
            if not tax.om_id_kop_id:
                continue
            facility = Facility._om_find(partner, company, tax.om_id_kop_id, date)
            if not facility:
                continue
            rate = facility.rate if facility.effect == 'rate' else 0.0
            for suffix in ('', '_currency'):
                base = values.get('source_base_amount%s' % suffix)
                if base is not None:
                    values['source_tax_amount%s' % suffix] = abs(base) * rate / 100.0
        return commands
