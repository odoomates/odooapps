from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    om_intrastat_code_id = fields.Many2one(
        'om.intrastat.code', string='Commodity Code',
        help="Combined Nomenclature code (CN8) of the products of this category that have no code of their own "
             "(a parent category gives its code to its children).")

    def _om_intrastat_code(self):
        """ The commodity code of the category, or of its nearest parent that has one. """
        category = self[:1]
        while category:
            if category.om_intrastat_code_id:
                return category.om_intrastat_code_id
            category = category.parent_id
        return self.env['om.intrastat.code']


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    om_intrastat_code_id = fields.Many2one(
        'om.intrastat.code', string='Commodity Code', index='btree_not_null',
        help="Combined Nomenclature code (CN8) declared in Intrastat for this product. Empty: the code of its "
             "category.")
    om_intrastat_origin_country_id = fields.Many2one(
        'res.country', string='Country of Origin',
        help="Country where the goods were made (wholly obtained or last substantially transformed).")
    om_intrastat_net_weight = fields.Float(
        string='Net Mass (kg)', digits='Stock Weight',
        help="Net mass of one unit in kilograms, without packaging. Empty: the Weight of the product is used.")
    om_intrastat_supplementary_factor = fields.Float(
        string='Supplementary Units per Unit', digits='Product Unit',
        help="How many supplementary units of the commodity code (pieces, litres...) one unit of this product "
             "counts. Empty: one per unit.")


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _om_intrastat_code(self):
        """ Commodity code of the product, else of its category. """
        self.ensure_one()
        return self.om_intrastat_code_id or self.categ_id._om_intrastat_code()

    def _om_intrastat_unit_net_mass(self):
        """ Net mass in kg of one unit of the product (in its unit of measure). """
        self.ensure_one()
        if self.om_intrastat_net_weight:
            return self.om_intrastat_net_weight
        if not self.weight:
            return 0.0
        weight_uom = self.product_tmpl_id._get_weight_uom_id_from_ir_config_parameter()
        kilogram = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if kilogram and weight_uom and weight_uom != kilogram:
            return weight_uom._compute_quantity(self.weight, kilogram, round=False)
        return self.weight

    def _om_intrastat_supplementary_factor(self):
        """ Supplementary units of the commodity code counted by one unit of the product. """
        self.ensure_one()
        return self.om_intrastat_supplementary_factor or 1.0
