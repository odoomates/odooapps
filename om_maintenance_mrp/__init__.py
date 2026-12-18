from odoo import fields

from . import models


def uninstall_hook(env):
    """ Give the time of the work centers back: nothing would release it any more. """
    env['maintenance.request'].search([
        ('workcenter_leave_id.date_to', '>', fields.Datetime.now()),
    ]).workcenter_leave_id.unlink()
