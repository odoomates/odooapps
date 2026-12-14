from odoo import fields, models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _om_line_prices(self, line, quantity=None, discount=None):
        """Prices of one line for a quantity, like get_all_prices of the line in the point of sale."""
        self.ensure_one()
        discount = line.discount if discount is None else discount
        quantity = line.qty if quantity is None else quantity
        price = line.price_unit * (1.0 - discount / 100.0)
        result = line.tax_ids_after_fiscal_position.compute_all(
            price, self.currency_id, quantity, product=line.product_id, partner=self.partner_id)
        return {
            'included': result['total_included'],
            'excluded': result['total_excluded'],
            'taxes': [{'id': tax['id'], 'amount': tax['amount'], 'base': tax['base']} for tax in result['taxes']],
        }

    def _om_line_attributes(self, line):
        """Attributes printed under a line (no-variant values of the line, findAttribute in the point of sale)."""
        attributes = []
        values = line.attribute_value_ids.filtered(lambda value: value.ptav_active)
        customs = {custom.custom_product_template_attribute_value_id.id: custom.custom_value
                   for custom in line.custom_attribute_value_ids}
        for attribute_line in values.attribute_line_id:
            attribute_values = values.filtered(lambda value: value.attribute_line_id == attribute_line)
            attributes.append({
                'id': attribute_line.id,
                'name': attribute_line.attribute_id.name,
                'valuesForOrderLine': [{
                    'id': value.id,
                    'name': (customs.get(value.id) or value.name) if value.is_custom else value.name,
                    'price_extra': value.price_extra,
                } for value in attribute_values],
            })
        return attributes

    def _om_receipt_preview_data(self):
        """Values of the order for the receipt preview of the designer: the browser builds the printed
        data of the order (export_for_printing of the point of sale) from them and renders the receipt
        components with it."""
        self.ensure_one()
        config = self.config_id
        company = self.company_id
        currency = self.currency_id

        taxes = {}
        lines = []
        for line in self.lines:
            product = line.product_id
            uom = product.uom_id
            own = self._om_line_prices(line)
            unit = self._om_line_prices(line, quantity=1.0)
            unit_no_discount = self._om_line_prices(line, quantity=1.0, discount=0.0)
            for tax in line.tax_ids_after_fiscal_position.flatten_taxes_hierarchy():
                taxes[tax.id] = {'id': tax.id, 'name': tax.name, 'amount': tax.amount, 'amount_type': tax.amount_type}
            lines.append({
                'id': line.id,
                'full_product_name': line.full_product_name or product.display_name,
                'product_name': product.name or '',
                'default_code': product.default_code or False,
                'uom_name': uom.name or '',
                'uom_rounding': uom.rounding,
                'tracking': product.tracking,
                'qty': line.qty,
                'discount': line.discount,
                'customer_note': line.customer_note or '',
                'combo_parent_id': line.combo_parent_id.id or False,
                'combo_line_ids': line.combo_line_ids.ids,
                'lots': [lot.lot_name for lot in line.pack_lot_ids if lot.lot_name],
                'attributes': self._om_line_attributes(line),
                'price_included': own['included'],
                'price_excluded': own['excluded'],
                'tax_details': own['taxes'],
                'unit_included': unit['included'],
                'unit_excluded': unit['excluded'],
                'unit_no_discount_included': unit_no_discount['included'],
                'unit_no_discount_excluded': unit_no_discount['excluded'],
            })

        partner = self.partner_id
        table = self.table_id if 'table_id' in self._fields else False
        payments = self.payment_ids.filtered(lambda payment: not payment.is_change)
        rounding = config.rounding_method
        return {
            'id': self.id,
            'state': self.state,
            'pos_reference': self.pos_reference or '',
            'tracking_number': self.tracking_number or False,
            'ticket_code': self.ticket_code or '',
            'access_token': self.access_token or '',
            'date_order': fields.Datetime.to_string(self.date_order),
            'shipping_date': fields.Date.to_string(self.shipping_date) if self.shipping_date else False,
            'cashier': self.user_id.name or '',
            'customer_count': self.customer_count if 'customer_count' in self._fields else 0,
            'table_name': table.name if table else False,
            'amount_return': self.amount_return,
            'currency_id': currency.id,
            'currency_rounding': currency.rounding,
            'currency_decimal_places': currency.decimal_places,
            'qty_digits': self.env['decimal.precision'].precision_get('Product Unit of Measure'),
            'taxes': taxes,
            'partner': {
                'name': partner.name or '',
                'parent_name': partner.parent_name or False,
                'street': partner.street or False,
                'city': partner.city or False,
                'zip': partner.zip or False,
                'vat': partner.vat or False,
                'phone': partner.phone or False,
                'mobile': partner.mobile or False,
            } if partner else False,
            'lines': lines,
            'payments': [{
                'id': payment.id,
                'name': payment.payment_method_id.name,
                'amount': payment.amount,
                'ticket': payment.ticket or '',
                'card_type': payment.card_type or False,
                'is_cash_count': payment.payment_method_id.is_cash_count,
            } for payment in payments],
            'config': {
                'id': config.id,
                'name': config.name,
                'receipt_header': config.receipt_header or False,
                'receipt_footer': config.receipt_footer or False,
                'iface_tax_included': config.iface_tax_included,
                'module_pos_restaurant': bool(config.module_pos_restaurant),
                'set_tip_after_payment': (config.set_tip_after_payment
                                          if 'set_tip_after_payment' in config._fields else False),
                'cash_rounding': config.cash_rounding,
                'only_round_cash_method': config.only_round_cash_method,
                'rounding_method': {
                    'rounding': rounding.rounding,
                    'rounding_method': rounding.rounding_method,
                } if rounding else False,
                'base_url': config.get_base_url(),
            },
            'company': {
                'id': company.id,
                'name': company.name,
                'partner_name': company.partner_id.display_name,
                'street': company.street or False,
                'city': company.city or False,
                'state_code': company.state_id.code or False,
                'zip': company.zip or False,
                'vat': company.vat or False,
                'vat_label': company.country_id.vat_label or False,
                'phone': company.phone or False,
                'email': company.email or False,
                'website': company.website or False,
                'tax_calculation_rounding_method': company.tax_calculation_rounding_method,
                'point_of_sale_use_ticket_qr_code': company.point_of_sale_use_ticket_qr_code,
                'point_of_sale_ticket_unique_code': company.point_of_sale_ticket_unique_code,
            },
        }
