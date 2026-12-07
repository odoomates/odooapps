from odoo import api, models

from .ifrs_id import IndonesiaLayout


class OmIfrsReport(models.AbstractModel):
    _inherit = 'om.ifrs.report'

    @api.model
    def _ifrs_layouts(self):
        return [*super()._ifrs_layouts(), IndonesiaLayout]

    @api.model
    def _ifrs_label_modules(self):
        modules = super()._ifrs_label_modules()
        # the Indonesian wording of the labels first
        return ['om_l10n_id_reports', *modules] if self._ifrs_layout() is IndonesiaLayout else modules

    @api.model
    def _ifrs_unit_labels(self):
        labels = super()._ifrs_unit_labels()
        if self._ifrs_layout() is IndonesiaLayout:
            labels.update(decimals=self.env._("In rupiah and sen"), units=self.env._("In rupiah"))
        return labels

    @api.model
    def _ifrs_unit_label(self, options):
        if self._ifrs_layout() is IndonesiaLayout and (options.get('amount_unit') or 'decimals') == 'units':
            return self.env._("Amounts in %(currency)s, rounded to the rupiah", currency=self._om_currency().name)
        return super()._ifrs_unit_label(options)
