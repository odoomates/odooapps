from odoo import fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    om_receipt_layout_id = fields.Many2one(
        'om.pos.receipt.layout', string='Receipt Layout', ondelete='set null', check_company=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Design of the printed and emailed receipt. Empty: the standard Odoo receipt.")
    om_gift_receipt_layout_id = fields.Many2one(
        'om.pos.receipt.layout', string='Gift Receipt Layout', ondelete='set null', check_company=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Layout of the basic receipt (gift receipt without prices). Empty: the receipt layout.")

    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)
        if read_records:
            config_sudo = config.sudo()
            read_records[0]['_om_receipt'] = self._om_receipt_pos_options(config_sudo.om_receipt_layout_id)
            read_records[0]['_om_gift_receipt'] = self._om_receipt_pos_options(config_sudo.om_gift_receipt_layout_id)
        return read_records

    def _om_receipt_pos_options(self, layout):
        options = layout._om_receipt_options() if layout else False
        if options:
            # html values reach the POS as plain strings and are marked as safe there
            options = {key: str(value) if hasattr(value, '__html__') else value for key, value in options.items()}
        return options
