import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """ Access profiles are for internal users only: take the portal and public ones out. """
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    users = env['res.users'].search([('share', '=', True)])
    assigned = env['om.access.profile.assignment'].search([('user_id', 'in', users.ids)]).user_id
    users = users.filtered('access_profile_ids') | assigned
    if users:
        _logger.warning("Access profiles taken away from the portal or public users: %s",
                        ', '.join(users.mapped('login')))
        users._om_drop_profiles()
