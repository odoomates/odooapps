from odoo import SUPERUSER_ID, api

from . import controllers
from . import models
from . import wizard

NEW_DATABASE_SETTINGS = {
    'om_ai_mcp.access_mode': 'rights',
    'om_ai_mcp.rights_level': 'read',
    'om_ai_mcp.max_answer_kb': '200',
}


def post_init_hook(cr, registry):
    """Settings of a new installation. A database that has the module already
    keeps what it allows: an update never runs this."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    params = env['ir.config_parameter'].sudo()
    for key, value in NEW_DATABASE_SETTINGS.items():
        if not params.get_param(key):
            params.set_param(key, value)
