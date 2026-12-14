"""Starting templates of the receipt designer: each one is a set of layout options.

The ready layouts created at installation use the same values (one layout per template).
Brand names, slogans and colours of real shops are never used: the receipt prints the company's own
logo and name, and the taglines are neutral examples to replace.
"""
from markupsafe import Markup

TEMPLATES = [
    ('classic', 'Classic'),
    ('modern', 'Modern'),
    ('compact', 'Compact (58 mm)'),
    ('detailed', 'Detailed'),
    ('boutique', 'Minimal Boutique'),
    ('cafe', 'Cafe / Bold'),
    ('restaurant', 'Restaurant'),
    ('grocery', 'Supermarket / Grocery'),
    ('tax_invoice', 'Tax Invoice'),
    ('bilingual', 'Bilingual'),
    ('gift', 'Gift Receipt'),
    # colour designs
    ('classic_purple', 'Classic Purple'),
    ('gold_night', 'Gold Night'),
    ('blue_wave', 'Blue Wave'),
    ('bistro_brown', 'Bistro Brown'),
    ('retail_stripes', 'Retail Stripes'),
    ('fashion', 'Fashion'),
    ('supermarket_green', 'Supermarket Green'),
    ('minimal_ticket', 'Minimal Ticket'),
    ('business_navy', 'Business Navy'),
    ('elegant_leaves', 'Elegant Leaves'),
    # black and white (thermal) designs
    ('bw_bag', 'B/W Shopping Bag'),
    ('bw_diner', 'B/W Diner'),
    ('bw_lotus', 'B/W Lotus'),
    ('bw_tech', 'B/W Tech Corner'),
    ('bw_coffee', 'B/W Coffee'),
    ('bw_fashion', 'B/W Fashion'),
    ('bw_market', 'B/W Market'),
    ('bw_bistro', 'B/W Bistro'),
    ('bw_cart', 'B/W Cart'),
    ('bw_star', 'B/W Star'),
    # country styles
    ('usa_minimal', 'USA Minimal'),
    ('uae_bilingual', 'UAE Bilingual'),
    ('germany_detailed', 'Germany Detailed'),
    ('uk_retail', 'UK Retail'),
    ('japan_compact', 'Japan Compact'),
    ('france_elegant', 'France Elegant'),
    ('india_gst', 'India GST'),
    ('canada_friendly', 'Canada Friendly'),
    ('australia_fresh', 'Australia Fresh'),
    ('middle_east_traditional', 'Middle East Traditional'),
]

# Arabic words of the UAE layout, typed in the layout (they win over the translations)
ARABIC_WORDS = {
    'receipt_no': 'رقم الفاتورة', 'date': 'التاريخ', 'cashier': 'الكاشير', 'item': 'الصنف', 'qty': 'الكمية',
    'price': 'السعر', 'amount': 'الإجمالي', 'subtotal': 'المجموع الفرعي', 'tax': 'الضريبة',
    'total': 'المجموع الكلي', 'card': 'بطاقة', 'change': 'الباقي', 'tendered': 'المدفوع',
}


def _p(text):
    return Markup('<p>%s</p>') % text


def _design(**values):
    """Common values of the designed receipts: name as title, label info block, lines table, designed totals."""
    base = {
        'company_position': 'hidden',
        'brand_style': 'name',
        'info_style': 'labels',
        'lines_style': 'table',
        'totals_style': 'designed',
        'show_customer': False,
        'show_item_count': False,
        'tax_display': 'standard',
        'show_payments': False,
        'show_change': False,
        'qr_size': 'small',
        'logo_size': 'small',
    }
    base.update(values)
    return base


def _template_presets(env):
    return {
        'classic': {},
        'modern': {
            'separator': True,
            'logo_size': 'small',
            'company_position': 'header',
            'show_email': False,
            'show_customer_phone': True,
            'qty_position': 'after',
            'line_indent': True,
            'tax_display': 'total',
            'show_savings': True,
            'show_footer_website': True,
            'qr_mode': 'invoice',
            'qr_caption': env._("Scan to get your invoice"),
            'thank_you_text': env._("Thank you for shopping with us!"),
        },
        'compact': {
            'paper_width': '58',
            'font_family': 'mono',
            'font_size': 'small',
            'separator': True,
            'show_logo': False,
            'company_position': 'header',
            'show_email': False,
            'show_website': False,
            'show_unit_price': False,
            'show_subtotal': False,
            'tax_display': 'total',
            'thank_you_text': env._("Thank you!"),
        },
        'detailed': {
            'separator': True,
            'company_position': 'header',
            'show_company_name': True,
            'show_customer_phone': True,
            'show_customer_address': True,
            'show_internal_ref': True,
            'line_indent': True,
            'tax_display': 'table',
            'show_savings': True,
            'show_footer_website': True,
            'qr_mode': 'invoice',
            'qr_caption': env._("Scan to get your invoice"),
            'show_barcode': True,
            'thank_you_text': env._("Thank you for your visit!"),
            'return_policy': _p(env._("Items can be returned within 30 days with this receipt.")),
        },
        'boutique': {
            'logo_size': 'large',
            'company_position': 'header',
            'show_shop_name': False,
            'show_phone': False,
            'show_email': False,
            'show_vat': False,
            'show_cashier': False,
            'show_unit_price': False,
            'tax_display': 'hidden',
            'show_footer_website': True,
            'social_links': 'instagram.com/yourshop',
            'thank_you_text': env._("Thank you!"),
            'return_policy': _p(env._("Exchanges within 14 days with this receipt.")),
        },
        'cafe': {
            'logo_size': 'large',
            'company_position': 'header',
            'show_email': False,
            'show_vat': False,
            'big_order_number': True,
            'big_total': True,
            'show_unit_price': False,
            'tax_display': 'total',
            'separator': True,
            'qr_mode': 'portal',
            'qr_size': 'large',
            'qr_caption': env._("Tell us how we did"),
            'thank_you_text': env._("Enjoy!"),
        },
        'restaurant': {
            'company_position': 'header',
            'show_email': False,
            'big_order_number': True,
            'qty_position': 'before',
            'line_indent': True,
            'show_unit_price': False,
            'tax_display': 'total',
            'separator': True,
            'big_total': True,
            'thank_you_text': env._("Thank you, see you soon!"),
        },
        'grocery': {
            'font_size': 'small',
            'company_position': 'header',
            'show_email': False,
            'unit_price_format': 'qty_x_price',
            'show_internal_ref': False,
            'show_savings': True,
            'tax_display': 'total',
            'separator': True,
            'show_barcode': True,
            'thank_you_text': env._("Thank you for shopping with us!"),
        },
        'tax_invoice': {
            'title_text': env._("TAX INVOICE"),
            'company_position': 'header',
            'show_company_name': True,
            'show_customer_address': True,
            'tax_display': 'table',
            'separator': True,
            'qr_mode': 'invoice',
            'qr_caption': env._("Scan to get your invoice"),
        },
        'bilingual': {
            'company_position': 'header',
            'show_email': False,
            'separator': True,
            'tax_display': 'total',
            'text_direction': 'auto',
            'thank_you_text': env._("Thank you for your visit!"),
            'thank_you_text_2': 'شكرا لزيارتكم',
            'footer_text': _p(env._("Prices include VAT.")),
            'footer_text_2': _p('الأسعار شاملة ضريبة القيمة المضافة'),
        },
        'gift': {
            'title_text': env._("GIFT RECEIPT"),
            'hide_prices': True,
            'company_position': 'header',
            'show_email': False,
            'show_cashier': False,
            'show_barcode': True,
            'thank_you_text': env._("Enjoy your gift!"),
            'return_policy': _p(env._("This item can be exchanged within 30 days with this gift receipt.")),
        },

        # colour designs: colours for the screen, email and office printers; "Black and White" for thermal printers
        'classic_purple': _design(
            accent_color='#5B3FA8', tagline=env._("Smart Business. Better Together."), total_style='band',
            decoration='wave', qr_mode='invoice', qr_layout='side', qr_caption=env._("Thank you for your purchase!")),
        'gold_night': _design(
            accent_color='#C9A13B', tagline=env._("Smart Business. Better Together."), decoration='dark_header',
            total_style='band', thank_you_style='script', thank_you_text=env._("Thank you!"),
            thank_you_subline=env._("Visit again soon"), footer_icon='star'),
        'blue_wave': _design(
            accent_color='#1F5FAF', show_logo=False, header_icon='bag',
            tagline=env._("Smart Business. Better Together."),
            total_style='band', decoration='swoosh', qr_mode='portal', qr_caption=env._("Scan for rewards"),
            thank_you_style='script', thank_you_text=env._("Thank you!"), ornament='lines',
            thank_you_position='bottom'),
        'bistro_brown': _design(
            accent_color='#5A3A22', show_logo=False, header_icon='cutlery', header_icon_style='circle',
            tagline=env._("Café & Restaurant"), info_style='restaurant', total_style='band', decoration='swoosh',
            thank_you_style='script', thank_you_text=env._("Enjoy your meal!"), ornament='sprigs'),
        'retail_stripes': _design(
            accent_color='#222222', show_logo=False, header_icon='cart', tagline=env._("Retail Store"),
            decoration='stripes', total_style='bold', show_barcode=True,
            thank_you_text=env._("Thank you for shopping with us!"), footer_icon='smile'),
        'fashion': _design(
            accent_color='#111111', show_logo=False, header_icon='hanger', tagline=env._("Fashion Store"),
            total_style='band', decoration='wave', thank_you_style='script',
            thank_you_text=env._("Thanks for being stylish!"), footer_icon='heart'),
        'supermarket_green': _design(
            accent_color='#3E9B2F', show_logo=False, header_icon='cart', tagline=env._("Supermarket"),
            total_style='band', decoration='foliage', qr_mode='portal', qr_layout='side',
            qr_caption=env._("Save more with your account")),
        'minimal_ticket': _design(
            accent_color='#111111', tagline=env._("Smart Business. Better Together."), info_style='oneline',
            lines_style='minimal', total_style='bold', decoration='zigzag', thank_you_style='script',
            thank_you_text=env._("Thank you!"), thank_you_subline=env._("Come back soon"), ornament='lines',
            footer_icon='heart'),
        'business_navy': _design(
            accent_color='#14305E', show_logo=False, header_icon='diamond', tagline=env._("Business Solutions"),
            total_style='band', decoration='swoosh', qr_mode='portal', qr_caption=env._("Scan for offers")),
        'elegant_leaves': _design(
            accent_color='#6B4A2E', show_logo=False, header_icon='leaf', brand_font='serif',
            tagline=env._("Thank you for your business!"), total_style='bold', decoration='zigzag',
            thank_you_style='script', thank_you_text=env._("Thank you!"), ornament='sprigs', footer_icon='heart'),

        # black and white designs, made for thermal printers
        'bw_bag': _design(
            bw_mode=True, show_logo=False, header_icon='bag', tagline=env._("Everyday essentials"), total_style='bold',
            qr_mode='portal', thank_you_position='top', thank_you_text=env._("Thank you for shopping with us!"),
            ornament='lines'),
        'bw_diner': _design(
            bw_mode=True, show_logo=False, header_icon='cutlery', header_icon_style='circle',
            tagline=env._("Fresh food, served daily"), info_style='restaurant', total_style='bold',
            thank_you_text=env._("Enjoy your meal!"), footer_icon='heart'),
        'bw_lotus': _design(
            bw_mode=True, show_logo=False, header_icon='lotus', brand_font='serif', tagline=env._("Live well"),
            total_style='bold', thank_you_style='script', thank_you_text=env._("Thank you!"),
            thank_you_subline=env._("Visit again soon!")),
        'bw_tech': _design(
            bw_mode=True, show_logo=False, brand_size='xl', tagline=env._("Smart tech, fair prices"),
            decoration='corner',
            total_style='bold', show_barcode=True, thank_you_text=env._("Thanks for choosing us!")),
        'bw_coffee': _design(
            bw_mode=True, show_logo=False, header_icon='cup', tagline=env._("Coffee · People · Moments"),
            info_style='restaurant', total_style='bold', thank_you_style='script',
            thank_you_text=env._("Have a great day!"), footer_icon='leaf'),
        'bw_fashion': _design(
            bw_mode=True, show_logo=False, header_icon='hanger', brand_font='spaced', tagline=env._("Wear your style"),
            total_style='bold', show_barcode=True, thank_you_text=env._("Thank you for being stylish with us!")),
        'bw_market': _design(
            bw_mode=True, show_logo=False, header_icon='monogram', tagline=env._("More for you"), total_style='bold',
            decoration='corner', qr_mode='portal', qr_caption=env._("Scan for rewards!")),
        'bw_bistro': _design(
            bw_mode=True, show_logo=False, header_icon='cloche', brand_font='spaced', tagline=env._("Bistro"),
            info_style='restaurant', total_style='bold', thank_you_style='script', thank_you_text=env._("Thank you!"),
            thank_you_subline=env._("Come again soon."), ornament='lines'),
        'bw_cart': _design(
            bw_mode=True, show_logo=False, header_icon='cart', tagline=env._("Save more every day"), total_style='bold',
            show_barcode=True, thank_you_text=env._("Shop more. Save more!")),
        'bw_star': _design(
            bw_mode=True, show_logo=False, header_icon='star', tagline=env._("Your everyday store"),
            decoration='swoosh',
            total_style='bold', thank_you_style='script', thank_you_text=env._("Thank you!")),

        # country styles
        'usa_minimal': _design(
            tagline=env._("Think simple."), total_style='bold', show_payments=True, payment_style='card',
            qr_mode='invoice', thank_you_text=env._("Thank you for shopping with us!"),
            thank_you_subline=env._("Have a great day!")),
        'uae_bilingual': _design(
            accent_color='#1B4F9C', second_lang='ar_001', label_words=ARABIC_WORDS, tagline=env._("Better every day"),
            tagline_2='أفضل كل يوم', total_style='bold', show_payments=True, payment_style='card',
            qr_mode='invoice', thank_you_text=env._("Thank you!"), thank_you_text_2='شكراً لتسوقكم معنا'),
        'germany_detailed': _design(
            accent_color='#C8102E', receipt_lang='fixed', receipt_lang_code='de_DE', tagline='Frisch und regional',
            info_style='labels_till', total_style='bold', show_payments=True, payment_style='card',
            show_barcode=True, thank_you_text='Vielen Dank für Ihren Einkauf!', ornament='none'),
        'uk_retail': _design(
            accent_color='#00539F', accent_color_2='#E4002B', tagline=env._("Quality every day"),
            info_style='store_line', total_style='band', show_payments=True, payment_style='card',
            thank_you_style='script', thank_you_text=env._("Thank you"), thank_you_subline=env._("See you soon!"),
            decoration='flag_swoosh'),
        'japan_compact': _design(
            receipt_lang='fixed', receipt_lang_code='ja_JP', second_lang='en_US', info_style='number_date',
            brand_style='name', show_unit_price=False, tax_display='included', total_style='bold',
            show_payments=True, show_change=True, payment_style='tendered', show_barcode=True,
            thank_you_text='またのご来店を お待ちしております', ornament='blossom', accent_color_2='#E89AB0'),
        'france_elegant': _design(
            accent_color='#B0001E', receipt_lang='fixed', receipt_lang_code='fr_FR', brand_font='serif',
            tagline='Le goût du quotidien', total_style='bold', show_payments=True, payment_style='card',
            thank_you_style='script', thank_you_text='Merci beaucoup !', thank_you_subline='À bientôt !',
            ornament='tower'),
        'india_gst': _design(
            accent_color='#0B4EA2', accent_color_2='#E3A857', tagline=env._("Smart shopping"), total_style='bold',
            show_payments=True, payment_style='card', qr_mode='invoice',
            thank_you_text=env._("Thank you for shopping with us!"), decoration='domes'),
        'canada_friendly': _design(
            accent_color='#D52B1E', accent_color_2='#F2A39B', tagline=env._("Your neighbourhood store"),
            total_style='bold', show_payments=True, payment_style='card', thank_you_style='script',
            thank_you_text=env._("Thank you!"), thank_you_subline=env._("Have a great day!"), ornament='maple',
            decoration='flag_swoosh'),
        'australia_fresh': _design(
            accent_color='#1E8A3C', tagline=env._("Fresh food, every day"), info_style='store_line', total_style='bold',
            show_payments=True, payment_style='card', thank_you_text=env._("Thanks for shopping with us!"),
            decoration='foliage'),
        'middle_east_traditional': _design(
            accent_color='#8A5A2B', accent_color_2='#C8A165', receipt_lang='fixed', receipt_lang_code='ar_001',
            second_lang='en_US', text_direction='auto', show_logo=False, header_icon='cloche',
            tagline='Traditional Restaurant', total_style='double', frame='arabesque', decoration='domes',
            thank_you_text='شكراً لزيارتكم'),
    }

# Tags of the design gallery
TEMPLATE_TAGS = {
    'classic': ['Retail'], 'modern': ['Retail'], 'compact': ['Retail'], 'detailed': ['Retail'],
    'boutique': ['Fashion'], 'cafe': ['Cafe'], 'restaurant': ['Restaurant'], 'grocery': ['Grocery'],
    'tax_invoice': ['Tax invoice'], 'bilingual': ['Bilingual'], 'gift': ['Retail'],
    'classic_purple': ['Retail'], 'gold_night': ['Retail', 'Cafe'], 'blue_wave': ['Retail'],
    'bistro_brown': ['Restaurant'], 'retail_stripes': ['Retail'], 'fashion': ['Fashion'],
    'supermarket_green': ['Grocery'], 'minimal_ticket': ['Retail', 'Cafe'], 'business_navy': ['Retail'],
    'elegant_leaves': ['Retail', 'Fashion'],
    'bw_bag': ['Retail'], 'bw_diner': ['Restaurant'], 'bw_lotus': ['Retail'], 'bw_tech': ['Retail'],
    'bw_coffee': ['Cafe'], 'bw_fashion': ['Fashion'], 'bw_market': ['Grocery'], 'bw_bistro': ['Restaurant'],
    'bw_cart': ['Grocery'], 'bw_star': ['Retail'],
    'usa_minimal': ['Retail'], 'uae_bilingual': ['Retail', 'Bilingual'], 'germany_detailed': ['Grocery'],
    'uk_retail': ['Retail'], 'japan_compact': ['Retail', 'Bilingual'], 'france_elegant': ['Retail'],
    'india_gst': ['Retail', 'Tax invoice'], 'canada_friendly': ['Grocery'], 'australia_fresh': ['Grocery'],
    'middle_east_traditional': ['Restaurant', 'Bilingual'],
}
TEMPLATE_COUNTRY = {
    'usa_minimal': 'USA', 'uae_bilingual': 'UAE', 'germany_detailed': 'Germany', 'uk_retail': 'UK',
    'japan_compact': 'Japan', 'france_elegant': 'France', 'india_gst': 'India', 'canada_friendly': 'Canada',
    'australia_fresh': 'Australia', 'middle_east_traditional': 'Middle East',
}


# Company and customer details of the designs. The standard receipt prints the company name and
# contact in its header and no customer (Classic); the designs print the shop name and address
# with the contact in their company block, and the customer.
DESIGN_DETAILS = {
    'company_position': 'footer',
    'show_company_name': False,
    'show_shop_name': True,
    'show_address': True,
    'show_customer': True,
    'show_customer_address': True,
}


def template_presets(env):
    """Values of each design. A design with its own QR code carries the invoice request of
    self-invoicing in that QR code (no second QR code); "Powered by" is off in every layout."""
    presets = _template_presets(env)
    for key, values in presets.items():
        if key != 'classic':
            for name, value in DESIGN_DETAILS.items():
                values.setdefault(name, value)
        values.setdefault('invoice_qr', 'merge' if values.get('qr_mode', 'off') != 'off' else 'stock')
        values.setdefault('show_powered_by', False)
    return presets
