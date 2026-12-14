from odoo import fields, models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _om_order_sign(self):
        """-1 for a refund (every line negative), as the point of sale signs its totals."""
        self.ensure_one()
        lines = self.lines
        return -1 if lines and all(line.qty < 0 for line in lines) else 1

    def _om_base_line(self, line, **values):
        """Base line of an order line for the tax computation, like the point of sale builds it."""
        self.ensure_one()
        vals = {
            'tax_ids': line.tax_ids_after_fiscal_position,
            'price_unit': line.price_unit,
            'quantity': line.qty,
            'discount': line.discount,
            'currency_id': self.currency_id,
            'product_id': line.product_id,
            'rate': 1.0,
        }
        vals.update(values)
        return self.env['account.tax']._prepare_base_line_for_taxes_computation(line, **vals)

    def _om_line_prices(self, line, **values):
        """Prices of one line, rounded on their own (get_all_prices of the line in the point of sale)."""
        AccountTax = self.env['account.tax']
        base_line = self._om_base_line(line, **values)
        AccountTax._add_tax_details_in_base_line(base_line, self.company_id)
        AccountTax._round_base_lines_tax_details([base_line], self.company_id)
        details = base_line['tax_details']
        delta = details['delta_total_excluded_currency']
        return {
            'included': details['total_included_currency'] + delta,
            'excluded': details['total_excluded_currency'] + delta,
        }

    def _om_tax_totals(self):
        """Tax totals of the order, computed like the point of sale does (taxTotals of the order)."""
        self.ensure_one()
        AccountTax = self.env['account.tax']
        config = self.config_id
        sign = self._om_order_sign()
        base_lines = [self._om_base_line(line, quantity=sign * line.qty) for line in self.lines]
        AccountTax._add_tax_details_in_base_lines(base_lines, self.company_id)
        AccountTax._round_base_lines_tax_details(base_lines, self.company_id)
        cash_rounding = (config.rounding_method
                         if config.cash_rounding and not config.only_round_cash_method else None)
        totals = AccountTax._get_tax_totals_summary(
            base_lines, config.currency_id, self.company_id, cash_rounding=cash_rounding)
        totals['order_sign'] = sign
        totals['order_total'] = (
            totals['total_amount_currency'] - (totals.get('cash_rounding_base_amount_currency') or 0.0))
        return totals

    def _om_receipt_preview_data(self):
        """Values of the order for the receipt preview of the designer: the browser builds the printed
        data of the order (export_for_printing of the point of sale) from them and renders the receipt
        components with it."""
        self.ensure_one()
        config = self.config_id
        company = self.company_id
        currency = self.currency_id

        lines = []
        for line in self.lines:
            product = line.product_id
            uom = line.product_uom_id or product.uom_id
            own = self._om_line_prices(line)
            unit = self._om_line_prices(line, quantity=1.0)
            unit_no_discount = self._om_line_prices(line, quantity=1.0, discount=0.0)
            no_discount = self._om_line_prices(line, discount=0.0)
            lines.append({
                'id': line.id,
                'full_product_name': line.full_product_name or product.display_name,
                'product_name': product.name or '',
                'default_code': product.default_code or False,
                'uom_name': uom.name or '',
                'uom_rounding': bool(uom.rounding),
                'tracking': product.tracking,
                'qty': line.qty,
                'discount': line.discount,
                'customer_note': line.customer_note or '',
                'combo_parent_id': line.combo_parent_id.id or False,
                'combo_line_ids': line.combo_line_ids.ids,
                'tax_labels': ' '.join(dict.fromkeys(
                    label for label in line.tax_ids_after_fiscal_position.tax_group_id.mapped('pos_receipt_label')
                    if label)),
                'lots': [lot.lot_name for lot in line.pack_lot_ids if lot.lot_name],
                'price_included': own['included'],
                'price_excluded': own['excluded'],
                'unit_included': unit['included'],
                'unit_excluded': unit['excluded'],
                'unit_no_discount_included': unit_no_discount['included'],
                'unit_no_discount_excluded': unit_no_discount['excluded'],
                'discount_amount': no_discount['included'] - own['included'],
            })

        partner = self.partner_id
        table = self.table_id if 'table_id' in self._fields else False
        return {
            'id': self.id,
            'state': self.state,
            'pos_reference': self.pos_reference or '',
            'tracking_number': self.tracking_number or False,
            'ticket_code': self.ticket_code or '',
            'access_token': self.access_token or '',
            'date_order': fields.Datetime.to_string(self.date_order),
            'shipping_date': fields.Date.to_string(self.shipping_date) if self.shipping_date else False,
            'general_note': self.general_note or '',
            'cashier': self.user_id.name or '',
            'customer_count': self.customer_count if 'customer_count' in self._fields else 0,
            'table_number': table.table_number if table else False,
            'currency_id': currency.id,
            'currency_rounding': currency.rounding,
            'currency_decimal_places': currency.decimal_places,
            'qty_digits': self.env['decimal.precision'].precision_get('Product Unit of Measure'),
            'tax_totals': self._om_tax_totals(),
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
                'is_change': payment.is_change,
                'ticket': payment.ticket or '',
                'card_no': payment.card_no or False,
                'card_brand': payment.card_brand or False,
            } for payment in self.payment_ids],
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
                'rounding_method': {
                    'rounding': config.rounding_method.rounding,
                    'rounding_method': config.rounding_method.rounding_method,
                } if config.rounding_method else False,
                'base_url': config.get_base_url(),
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
