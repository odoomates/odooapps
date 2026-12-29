from random import randint

from odoo import fields, models


class OmHelpdeskTag(models.Model):
    _name = 'om.helpdesk.tag'
    _description = 'Helpdesk Tag'
    _order = 'name'

    def _get_default_color(self):
        return randint(1, 11)

    name = fields.Char(required=True, translate=True)
    color = fields.Integer(default=lambda self: self._get_default_color())
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('name_uniq', 'unique (name)', 'A tag with this name already exists.'),
    ]
