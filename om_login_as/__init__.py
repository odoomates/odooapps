from odoo import SUPERUSER_ID, api

from . import controllers
from . import models


def post_init_hook(cr, registry):
    """ Installed on its own, the administrator may log in as users at once. Installed with the
    Access Manager (which uses it for its preview), nobody may until an administrator gives the
    right: its databases get no new feature they did not ask for. """
    env = api.Environment(cr, SUPERUSER_ID, {})
    if not env['ir.module.module'].search_count([
        ('name', '=', 'om_access_manager'), ('state', 'in', ('installed', 'to install', 'to upgrade')),
    ]):
        env.ref('base.user_admin').groups_id |= env.ref('om_login_as.group_login_as')
