from odoo import api, models

from .ifrs_gcc import GccLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), GccLayout]

    @api.model
    def _ifrs_label_modules(self):
        return ['om_l10n_gcc', *super()._ifrs_label_modules()]
