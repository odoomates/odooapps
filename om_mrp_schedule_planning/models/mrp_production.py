from odoo import models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def schedule_move(self, start, expected=None):
        """ The work orders are unplanned and planned again: their slots only follow at the end. """
        res = super(MrpProduction, self.with_context(om_planning_workorder_no_sync=True)).schedule_move(
            start, expected=expected)
        self.workorder_ids._planning_sync_slots()
        return res

    def schedule_replan_backward(self, expected=None):
        res = super(MrpProduction, self.with_context(om_planning_workorder_no_sync=True)).schedule_replan_backward(
            expected=expected)
        self.workorder_ids._planning_sync_slots()
        return res
