from . import models


def _om_keep_existing_look(env):
    """Points of sale that exist before the install keep the Odoo standard screens.

    New points of sale get the default look (Touch & Scan).
    """
    env.cr.execute("UPDATE pos_config SET om_ui_style = 'stock'")
    env['pos.config'].invalidate_model(['om_ui_style'])
