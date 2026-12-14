from babel.dates import format_datetime as babel_format_datetime

from odoo import fields, models
from odoo.tools.misc import babel_locale_parse

from .code128 import code128_svg_data_uri
from .om_pos_receipt_layout import PAPER_WIDTH_PX

NO_OPTIONS = object()


def _om_tax_word(omr, name):
    """Second-language word of a tax line. The tax group name is data, often already holding the
    word "Tax" in one of the two languages: the word of the other language is printed beside it,
    never the same word twice. Mirror of omTaxWord in the POS."""
    l2 = (omr.get('l2') or {}).get('tax')
    if not l2:
        return ''
    lower = (name or '').lower()
    if l2.lower() not in lower:
        return l2
    l1 = (omr.get('l1') or {}).get('tax')
    return l1 if l1 and l1.lower() not in lower else ''


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _om_receipt_layout_options(self, basic_receipt=False):
        """Options of the receipt layout for this order; the preview passes its own in the context.
        The basic receipt (gift receipt without prices) uses the gift layout of the point of sale when set."""
        self.ensure_one()
        options = self.env.context.get('om_receipt_options', NO_OPTIONS)
        if options is NO_OPTIONS:
            config = self.config_id.sudo()
            layout = basic_receipt and config.om_gift_receipt_layout_id or config.om_receipt_layout_id
            options = layout._om_receipt_options() if layout else False
        return options

    def order_receipt_generate_data(self, basic_receipt=False):
        data = super().order_receipt_generate_data(basic_receipt)
        options = self._om_receipt_layout_options(basic_receipt)
        if options and options.get('stock_receipt'):
            data['om_no_powered_by'] = True
        elif options:
            data['om_receipt'] = self._om_receipt_apply_layout(data, options)
        return data

    def order_receipt_generate_image(self, basic_receipt=False, width=500, height=0):
        options = self._om_receipt_layout_options(basic_receipt)
        if options and width == 500 and options.get('paper_width', '80') != '80':
            width = PAPER_WIDTH_PX[options['paper_width']]
        return super().order_receipt_generate_image(basic_receipt, width, height)

    def _om_receipt_qr_value(self, options):
        mode = options['qr_mode']
        base_url = self.get_base_url()
        if mode == 'invoice' and self.state != 'draft':
            return f"{base_url}/pos/ticket?order_uuid={self.uuid}"
        if mode == 'portal':
            return f"{base_url}/my"
        if mode in ('url', 'text'):
            return options['qr_value'] or False
        return False

    def _om_receipt_apply_layout(self, data, options):
        """Mirror of omApplyReceiptLayout in the POS (generate_printer_data_patch.js)."""
        self.ensure_one()
        omr = dict(options)
        if options['hide_prices']:
            data['conditions']['basic_receipt'] = True
        direction = options['text_direction']
        if direction == 'auto':
            direction = 'rtl' if options.get('rtl_lang1') else 'ltr'
        omr['rtl'] = direction == 'rtl'
        extra = data['extra_data']
        prices = extra['prices']
        if not options['show_cashier']:
            extra['cashier_name'] = ''
        if not options['show_table'] and extra.get('table_name'):
            extra['table_name'] = False
        if not options['show_order_note']:
            data['order']['general_customer_note'] = False
        if not options['show_rounding']:
            prices['rounding_amount'] = False
        if not options['show_change']:
            extra['change_amount'] = False

        order_lines = {line.id: line for line in self.lines}
        for line_data in data['lines']:
            if not options['show_line_note']:
                line_data['customer_note'] = False
            if not options['show_line_discount']:
                line_data['discount'] = 0
            product = line_data['product_data']
            name = product['display_name']
            line = order_lines.get(line_data['id'])
            if options['line_indent'] and line:
                attributes = ', '.join(line.attribute_value_ids.mapped('name'))
                if attributes and name.endswith(f" ({attributes})"):
                    name = name[:-len(f" ({attributes})")]
                    line_data['om_attributes'] = attributes
            if options['show_internal_ref'] and product.get('default_code'):
                name = f"[{product['default_code']}] {name}"
            product['display_name'] = name

        discount = sum(line._get_discount_amount() for line in self.lines.filtered(lambda line: line.discount > 0))
        omr['savings'] = (self._order_receipt_format_currency(abs(discount))
                          if options['show_savings'] and discount else False)
        qr_value = self._om_receipt_qr_value(options)
        omr['qr_image'] = self._order_receipt_generate_qr_code(qr_value) if qr_value else False
        conditions = data['conditions']
        omr['qr_invoice'] = bool(
            options['invoice_qr'] == 'merge' and omr['qr_image'] and conditions['use_self_invoicing']
            and data['order']['state'] != 'draft' and not conditions['basic_receipt'])
        if omr['qr_invoice']:
            omr['qr_image'] = data['image'].get('invoice_qr_code') or self._order_receipt_generate_qr_code(
                extra['self_invoicing_url'])
        omr['barcode_image'] = code128_svg_data_uri(self.pos_reference) if options['show_barcode'] else False
        omr['company_name'] = self.company_id.name
        for tax in prices.get('taxes') or []:
            tax['om_word'] = _om_tax_word(omr, tax.get('name'))
        self._om_receipt_apply_design(data, omr)
        return omr

    def _om_receipt_apply_design(self, data, omr):
        """Values of the designed blocks. Mirror of omApplyReceiptDesign in the POS."""
        extra = data['extra_data']
        if not omr['show_item_count']:
            extra['total_item_count'] = False
        # order info
        reference = self.pos_reference or ''
        parts = reference.split('-')
        omr['ref_no'] = reference
        omr['store_no'] = str(self.config_id.id)
        omr['till_no'] = parts[1] if len(parts) > 2 else ''
        omr['trans_no'] = parts[-1]
        omr['tracking_no'] = data['order'].get('tracking_number') or ''
        omr['table_name'] = extra.get('table_name') or False
        omr['guests'] = data['order'].get('customer_count') or False
        if omr['info_style'] != 'standard' and extra.get('table_name'):
            extra['table_name'] = False  # printed by the info block
        tz = self._order_receipt_tz()
        local_date = fields.Datetime.context_timestamp(self.with_context(tz=tz), self.date_order)
        omr['date_weekday'] = babel_format_datetime(
            local_date, "yyyy/MM/dd(EEE) HH:mm", locale=babel_locale_parse(omr['lang1'] or 'en_US'))
        # lines
        symbol = self.currency_id.symbol or ''
        strip = omr['amount_symbol'] == 'totals'
        lang = self.env['res.lang']._get_data(code=self.env.lang or 'en_US')
        decimal_point = lang.get('decimal_point') or '.'
        for line_data in data['lines']:
            qty = line_data['qty']
            qty_text = ('%.3f' % qty).rstrip('0').rstrip('.') if isinstance(qty, float) else str(qty)
            qty_text = qty_text.replace('.', decimal_point)
            uom = line_data.get('product_uom_name') or ''
            show_uom = bool(uom) and uom != omr['unit_uom']
            price = line_data['unit_price']
            total = line_data['price_subtotal_incl']
            if strip:
                price = price.replace(symbol, '').strip()
                total = total.replace(symbol, '').strip()
            line_data['om_qty'] = f"{qty_text} {uom}" if show_uom else qty_text
            line_data['om_price'] = f"{price}/{uom}" if show_uom else price
            line_data['om_total'] = total
        # payments
        paid = 0.0
        for payment in data['payments']:
            card = payment.get('card_no') or ''
            payment['om_card'] = f"**** {card[-4:]}" if omr['payment_style'] == 'card' and card else False
            payment['om_card_label'] = payment.get('card_brand') or omr['l1']['card']
        for payment in self.payment_ids.filtered(lambda p: not p.is_change):
            paid += payment.amount
        omr['tendered'] = self._order_receipt_format_currency(paid)
