from . import models

from odoo import api, SUPERUSER_ID


def _om_keep_existing_look(cr, registry):
    """Points of sale that exist before the install keep the Odoo standard screens.

    New points of sale get the default look (Touch & Scan).
    """
    cr.execute("UPDATE pos_config SET om_ui_style = 'stock'")
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['pos.config'].invalidate_cache(['om_ui_style'])
