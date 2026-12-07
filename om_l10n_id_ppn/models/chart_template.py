from odoo import models

from odoo.addons.account.models.chart_template import template

from .account_tax import TEMPLATE_BOXES


class AccountChartTemplate(models.AbstractModel):
    """The box of the SPT Masa PPN of each tax of the Indonesian chart of accounts. Installing the module sets it on
    the companies already on the chart 'id'."""
    _inherit = 'account.chart.template'

    @template('id', 'account.tax')
    def _get_id_ppn_account_tax(self):
        return {xmlid: {'om_id_ppn_box': box} for xmlid, box in TEMPLATE_BOXES.items()}
