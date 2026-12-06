from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _get_computed_taxes(self):
        """On the vendor bills of a CIS contractor, the CIS labour of a subcontractor with the net or unmatched
        status gets the CIS deduction of its rate, taken when the bill is paid."""
        taxes = super()._get_computed_taxes()
        move = self.move_id
        if not (move.is_purchase_document(include_receipts=False) and self.product_id.om_cis_labour
                and move.company_id.om_cis_contractor and move.partner_id):
            return taxes
        cis_tax = move.company_id._om_cis_tax(move.partner_id._om_cis_rate(), 'purchase')
        cis_taxes = move.company_id._om_cis_taxes()
        taxes = taxes - cis_taxes
        return taxes | cis_tax if cis_tax else taxes
