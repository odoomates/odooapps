from odoo import fields, models
from odoo.tools import SQL


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    om_mps_revision = fields.Integer('Material Plan Revision', default=0, readonly=True, copy=False)

    def _om_mps_lock(self):
        """ Let one transaction at a time change the plan of these warehouses.

        The second one waits, and then starts again with what the first one saved: the server repeats a
        transaction that changes a row changed in the meantime.
        """
        for warehouse_id in sorted(self.ids):
            self.env.cr.execute(SQL(
                "UPDATE stock_warehouse SET om_mps_revision = COALESCE(om_mps_revision, 0) + 1 WHERE id = %s",
                warehouse_id))
        self.invalidate_recordset(['om_mps_revision'])
