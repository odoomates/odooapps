from odoo import api, models


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _get_view_fields(self, view_type, models):
        if view_type == 'timeline':
            # sections of the search group by can use any field of the model
            models[self._name] = list(self._fields.keys())
            return models
        return super()._get_view_fields(view_type, models)
