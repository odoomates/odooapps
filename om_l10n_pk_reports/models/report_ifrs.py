from odoo import api, models

from .ifrs_pk import PakistanLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), PakistanLayout]

    @api.model
    def _ifrs_label_modules(self):
        modules = super()._ifrs_label_modules()
        # the Pakistani wording of the labels first
        return ['om_l10n_pk_reports', *modules] if self._ifrs_layout() is PakistanLayout else modules

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is PakistanLayout:
            labels.update(decimals=self.env._("In rupees and paisa"), units=self.env._("In rupees"))
        return labels

    @api.model
    def _ifrs_unit_label(self, options):
        if self._ifrs_layout() is PakistanLayout and (options.get('amount_unit') or 'decimals') == 'units':
            return self.env._("Amounts in %(currency)s, rounded to the rupee", currency=self._om_currency().name)
        return super()._ifrs_unit_label(options)
