from odoo import SUPERUSER_ID, api

from . import controllers
from . import models
from . import wizard


def _post_init_hook(cr, registry):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.users'].search([('share', '=', False)])._om_ai_ensure_chat()
