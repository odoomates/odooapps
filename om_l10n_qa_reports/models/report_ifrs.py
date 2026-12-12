from odoo import api, models

from .ifrs_qa import QatarLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), QatarLayout]

    @api.model
    def _ifrs_label_modules(self):
        modules = super()._ifrs_label_modules()
        # the Qatari wording of the labels first
        return ['om_l10n_qa_reports', *modules] if self._ifrs_layout() is QatarLayout else modules

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is QatarLayout:
            labels.update(decimals=self.env._("With dirhams"), units=self.env._("In riyals"))
        return labels
