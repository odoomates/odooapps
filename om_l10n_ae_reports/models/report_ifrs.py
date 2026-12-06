from odoo import api, models

from .ifrs_ae import UaeLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), UaeLayout]

    @api.model
    def _ifrs_label_modules(self):
        return ['om_l10n_ae_reports', *super()._ifrs_label_modules()]

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is UaeLayout:
            labels['decimals'] = self.env._("With fils")
        return labels
