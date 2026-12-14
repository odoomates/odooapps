from odoo import fields, models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _om_tax_details(self, **line_values):
        """Base lines of the order with their tax details, computed like the point of sale does
        (accounting helpers of the order in the browser), optionally with other line values."""
        self.ensure_one()
        AccountTax = self.env['account.tax']
        base_lines = []
        for line in self.lines:
            values = {
                'tax_ids': line.tax_ids_after_fiscal_position,
                'price_unit': line.price_unit,
                'quantity': line.qty,
                'discount': line.discount,
                'currency_id': self.config_id.currency_id,
                'product_id': line.product_id,
                'rate': 1.0,
                'is_refund': line.qty * line.price_unit < 0,
            }
            values.update(line_values)
            base_lines.append(AccountTax._prepare_base_line_for_taxes_computation(line, **values))
        AccountTax._add_tax_details_in_base_lines(base_lines, self.company_id)
        AccountTax._round_base_lines_tax_details(base_lines, self.company_id)
        return base_lines

    def _om_receipt_preview_data(self):
        """Values of the order for the receipt preview of the designer: the browser builds an order with
        the same values as the order of the point of sale and renders the receipt components with it."""
        self.ensure_one()
        config = self.config_id
        company = self.company_id
        currency = self.currency_id
        AccountTax = self.env['account.tax']
        base_lines = self._om_tax_details()
        cash_rounding = config.rounding_method if config.cash_rounding and config.rounding_method else None
        totals = AccountTax._get_tax_totals_summary(base_lines, currency, company, cash_rounding=cash_rounding)
        totals['order_sign'] = -1 if self.is_refund else 1
        totals['total_amount_no_rounding'] = (
            totals['total_amount_currency'] - (totals.get('cash_rounding_base_amount_currency') or 0.0))
        no_discount = {line['record'].id: line['tax_details'] for line in self._om_tax_details(discount=0.0)}
        unit = {line['record'].id: line['tax_details'] for line in self._om_tax_details(quantity=1.0)}
        unit_no_discount = {
            line['record'].id: line['tax_details'] for line in self._om_tax_details(quantity=1.0, discount=0.0)}
        product_unit = self.env['decimal.precision'].precision_get('Product Unit')

        lines = []
        for base_line in base_lines:
            line = base_line['record']
            details = base_line['tax_details']
            product = line.product_id
            name = product.name or ''
            full_name = line.full_product_name or product.display_name
            attributes = ''
            if full_name.startswith(f"{name} (") and full_name.endswith(')'):
                attributes = full_name[len(name) + 2:-1]
            uom = line.product_uom_id or product.uom_id
            lines.append({
                'id': line.id,
                'uuid': line.uuid,
                'full_product_name': full_name,
                'product_name': name,
                'attribute_string': attributes,
                'default_code': product.default_code or False,
                'uom_name': uom.name or '',
                'uom_rounding': bool(uom.rounding),
                'tracking': product.tracking,
                'qty': line.qty,
                'qty_digits': product_unit,
                'discount': line.discount,
                'customer_note': line.customer_note or False,
                'note': line.note or False,
                'combo_parent_id': line.combo_parent_id.id or False,
                'combo_line_ids': line.combo_line_ids.ids,
                'tax_labels': ' '.join(dict.fromkeys(
                    label for label in line.tax_ids_after_fiscal_position.tax_group_id.mapped('pos_receipt_label')
                    if label)),
                'lots': [lot.lot_name for lot in line.pack_lot_ids if lot.lot_name],
                'total_included': details['total_included'],
                'total_excluded': details['total_excluded'],
                'no_discount_total_included': no_discount[line.id]['total_included'],
                'no_discount_total_excluded': no_discount[line.id]['total_excluded'],
                'unit_total_included': unit[line.id]['total_included'],
                'unit_total_excluded': unit[line.id]['total_excluded'],
                'unit_no_discount_total_included': unit_no_discount[line.id]['total_included'],
                'unit_no_discount_total_excluded': unit_no_discount[line.id]['total_excluded'],
                'discount_amount': currency.round(
                    no_discount[line.id]['total_included'] - details['total_included']),
            })

        partner = self.partner_id
        table = self.table_id if 'table_id' in self._fields else False
        europe = self.env.ref('base.europe', raise_if_not_found=False)
        return {
            'id': self.id,
            'uuid': self.uuid,
            'state': self.state,
            'pos_reference': self.pos_reference or '',
            'tracking_number': self.tracking_number or False,
            'ticket_code': self.ticket_code or '',
            'access_token': self.access_token or '',
            'date_order': fields.Datetime.to_string(self.date_order),
            'shipping_date': fields.Date.to_string(self.shipping_date) if self.shipping_date else False,
            'general_customer_note': self.general_customer_note or False,
            'internal_note': self.internal_note or False,
            'cashier': self.user_id.name or '',
            'customer_count': self.customer_count if 'customer_count' in self._fields else 0,
            'table_number': table.table_number if table else False,
            'preset': {'name': self.preset_id.name} if self.preset_id else False,
            'preset_time': fields.Datetime.to_string(self.preset_time) if self.preset_time else False,
            'currency_id': currency.id,
            'currency_rounding': currency.rounding,
            'tax_totals': totals,
            'partner': {
                'name': partner.name or '',
                'parent_name': partner.parent_name or False,
                'pos_contact_address': partner.pos_contact_address or '',
                'vat': partner.vat or False,
                'phone': partner.phone or False,
                'street': partner.street or False,
                'street2': partner.street2 or False,
                'city': partner.city or False,
                'zip': partner.zip or False,
            } if partner else False,
            'lines': lines,
            'payments': [{
                'id': payment.id,
                'name': payment.payment_method_id.name,
                'amount': payment.amount,
                'is_change': payment.is_change,
                'is_cash_count': payment.payment_method_id.is_cash_count,
                'ticket': payment.ticket or False,
                'card_no': payment.card_no or False,
                'card_brand': payment.card_brand or False,
            } for payment in self.payment_ids],
            'config': {
                'id': config.id,
                'name': config.name,
                'receipt_header': config.receipt_header or False,
                'receipt_footer': config.receipt_footer or False,
                'iface_tax_included': config.iface_tax_included,
                'module_pos_restaurant': config.module_pos_restaurant,
                'set_tip_after_payment': config.set_tip_after_payment if 'set_tip_after_payment' in config._fields
                else False,
                'cash_rounding': config.cash_rounding,
                'only_round_cash_method': config.only_round_cash_method,
                'rounding_method': {
                    'rounding': config.rounding_method.rounding,
                    'rounding_method': config.rounding_method.rounding_method,
                } if config.rounding_method else False,
                '_base_url': config.get_base_url(),
                '_IS_VAT': bool(europe and company.country_id in europe.country_ids),
            },
            'company': {
                'id': company.id,
                'name': company.name,
                'street': company.street or False,
                'city': company.city or False,
                'state_code': company.state_id.code or False,
                'zip': company.zip or False,
                'vat': company.vat or False,
                'vat_label': company.country_id.vat_label or False,
                'phone': company.phone or False,
                'email': company.email or False,
                'website': company.website or False,
                'point_of_sale_use_ticket_qr_code': company.point_of_sale_use_ticket_qr_code,
                'point_of_sale_ticket_portal_url_display_mode': company.point_of_sale_ticket_portal_url_display_mode,
            },
        }
