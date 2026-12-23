from . import controllers
from . import models
from . import wizard

NEW_DATABASE_SETTINGS = {
    'om_ai_mcp.access_mode': 'rights',
    'om_ai_mcp.rights_level': 'read',
    'om_ai_mcp.max_answer_kb': '200',
}


def post_init_hook(env):
    """Settings of a new installation. A database that has the module already
    keeps what it allows: an update never runs this."""
    params = env['ir.config_parameter'].sudo()
    for key, value in NEW_DATABASE_SETTINGS.items():
        if not params.get_param(key):
            params.set_param(key, value)
