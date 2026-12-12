from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_cl_sii_reception_date = fields.Date(
        string='Chile SII Reception Date', copy=False, tracking=True,
        help="Chile: the date the SII received the document (Fecha Recepción of the purchase register): the 8 days "
             "to accept or claim an invoice count from it. Filled from the RCV when the document is matched.")
    om_cl_rcv_line_ids = fields.One2many('om.l10n.cl.rcv.line', 'move_id', string='Chile RCV Lines')

    def _om_cl_rcv_purchase_type(self):
        """The purchase type of the document in the purchase register of the SII (registered, latest period), or
        False. Read by the F29 module when it is installed."""
        self.ensure_one()
        lines = self.om_cl_rcv_line_ids.filtered(lambda line: line.kind == 'purchase' and line.purchase_type
                                                 and line.sii_state == 'registered')
        return lines.sorted(lambda line: (line.period, line.id))[-1:].purchase_type or False
