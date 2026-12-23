from odoo import models


class IrUiView(models.Model):
    # Nothing is added here. This module may be loaded before the ones that put
    # required columns on the views, such as website. Extending the model makes
    # Odoo relax those columns while the views of this module are created, and
    # fill and require them again once every module is loaded.
    _inherit = 'ir.ui.view'
