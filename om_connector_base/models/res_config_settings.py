from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_connector_received_keep_days = fields.Integer(
        string='Keep the Data Received (days)', config_parameter='om_connector_base.received_keep_days',
        default=30,
        help="The connector jobs keep the data received from the shops this many days, to read it or process it "
             "again; then it is removed (the jobs stay).")
