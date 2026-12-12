from odoo import api, models

from .ifrs_ke import KenyaLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), KenyaLayout]

    @api.model
    def _ifrs_label_modules(self):
        modules = super()._ifrs_label_modules()
        # the Kenyan wording of the labels first
        return ['om_l10n_ke_reports', *modules] if self._ifrs_layout() is KenyaLayout else modules

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is KenyaLayout:
            labels.update(decimals=self.env._("In shillings and cents"), units=self.env._("In shillings"))
        return labels

    @api.model
    def _ifrs_unit_label(self, options):
        if self._ifrs_layout() is KenyaLayout and (options.get('amount_unit') or 'decimals') == 'units':
            return self.env._("Amounts in %(currency)s, rounded to the shilling", currency=self._om_currency().name)
        return super()._ifrs_unit_label(options)
