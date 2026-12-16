from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _pre_action_done_hook(self):
        # Only the screens ask for the dialog: a script or a scheduled action that validates a transfer has nobody
        # to answer it, the stock engine applies the policy there.
        if self.env.context.get('om_negative_dialog') and not self.env.context.get('om_negative_confirmed'):
            shortages = self._om_negative_shortages()
            if shortages:
                return self.env['om.stock.negative.check']._open(self, shortages)
        return super()._pre_action_done_hook()

    def _om_negative_lines(self):
        """ The move lines the validation of these transfers will process. """
        lines = self.env['stock.move.line']
        for picking in self:
            moves = picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
            if any(move.picked for move in moves if move.location_dest_usage != 'inventory'):
                lines |= moves.filtered('picked').move_line_ids.filtered('picked')
            else:
                lines |= moves.move_line_ids
        return lines

    def _om_negative_shortages(self):
        """ What is missing to validate these transfers together, exceptions left out. """
        shortages = self.env['om.stock.negative']._get_shortages(self._om_negative_lines())
        return [shortage for shortage in shortages if not shortage['exception']]
