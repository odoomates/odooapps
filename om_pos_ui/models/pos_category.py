from odoo import api, fields, models

CATEGORY_ICONS = [
    ('all', 'All'),
    ('food', 'Food & Beverage'),
    ('coffee', 'Coffee'),
    ('drinks', 'Drinks'),
    ('juice', 'Juice'),
    ('beer', 'Beer'),
    ('wine', 'Wine'),
    ('bakery', 'Bakery'),
    ('dessert', 'Desserts'),
    ('icecream', 'Ice Cream'),
    ('pizza', 'Pizza'),
    ('burger', 'Burger'),
    ('salad', 'Salad'),
    ('snacks', 'Snacks'),
    ('produce', 'Fresh Produce'),
    ('meat', 'Meat'),
    ('fish', 'Fish'),
    ('household', 'Household'),
    ('electronics', 'Electronics'),
    ('phone', 'Phones'),
    ('clothes', 'Clothes'),
    ('shoes', 'Shoes'),
    ('beauty', 'Beauty'),
    ('health', 'Health'),
    ('baby', 'Baby'),
    ('toys', 'Toys'),
    ('books', 'Books'),
    ('office', 'Office'),
    ('furniture', 'Furniture'),
    ('tools', 'Tools'),
    ('garden', 'Garden'),
    ('pets', 'Pets'),
    ('sports', 'Sports'),
    ('gifts', 'Gifts'),
    ('tag', 'Tag'),
    ('others', 'Others'),
]


class PosCategory(models.Model):
    _inherit = 'pos.category'

    om_icon = fields.Selection(
        CATEGORY_ICONS, string='POS Icon',
        help='Line icon of the category in the POS looks of Odoo Mates POS UI. '
             'Without an icon, the image of the category is shown, else a generic icon.')

    om_has_image = fields.Boolean(
        compute='_compute_om_has_image',
        help='The POS loads the categories without their image: this tells whether there is one.')

    @api.depends('image_128')
    def _compute_om_has_image(self):
        for category in self:
            category.om_has_image = bool(category.image_128)
