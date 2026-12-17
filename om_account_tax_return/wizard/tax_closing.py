from odoo import models
from odoo.exceptions import UserError


class AccountTaxClosingWizard(models.TransientModel):
    _inherit = 'account.tax.closing.wizard'

    def action_close(self):
        self.ensure_one()
        return_id = self.env.context.get('om_tax_return_id')
        record = self.env['om.tax.return'].browse(return_id).exists() if return_id else self.env['om.tax.return']
        if record and (record.company_id != self.company_id or record.date_from != self.date_from
                       or record.date_to != self.date_to):
            raise UserError(self.env._('The closing period differs from the tax return.'))
        result = super().action_close()
        if record and isinstance(result, dict) and result.get('res_model') == 'account.move' and result.get('res_id'):
            move = self.env['account.move'].browse(result['res_id'])
            if move.om_tax_return_id and move.om_tax_return_id != record:
                raise UserError(self.env._('This closing entry already belongs to another return.'))
            move.om_tax_return_id = record
        return result
