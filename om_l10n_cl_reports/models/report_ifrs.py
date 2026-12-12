from odoo import api, models

from .ifrs_cl import ChileLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), ChileLayout]

    @api.model
    def _ifrs_label_modules(self):
        modules = super()._ifrs_label_modules()
        # the Chilean wording of the labels first
        return ['om_l10n_cl_reports', *modules] if self._ifrs_layout() is ChileLayout else modules

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is ChileLayout:
            labels.update(units=self.env._("In pesos"), thousands=self.env._("In thousands of pesos (M$)"),
                          millions=self.env._("In millions of pesos (MM$)"))
        return labels
