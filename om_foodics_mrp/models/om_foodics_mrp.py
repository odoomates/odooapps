from odoo import Command, fields, models
from odoo.tools import float_round

# a Foodics ingredient inactive in every order type (dine in, pick up, delivery, drive thru) is not used
ORDER_TYPES = {1, 2, 3, 4}


class OmFoodicsRecipe(models.Model):
    """ The recipe of a Foodics product or modifier option, and the Odoo kit made for it. """
    _name = 'om.foodics.recipe'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Recipe'

    record_id = fields.Many2one('mrp.bom', string='Kit', ondelete='cascade', index=True)
    product_id = fields.Many2one(related='record_id.product_id')
    kind = fields.Selection([('product', 'Product'), ('option', 'Modifier Option')], required=True,
                            default='product', readonly=True)
    ingredient_count = fields.Integer(string='Ingredients', readonly=True)


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    import_recipes = fields.Boolean(
        string='Make Kits from the Recipes', default=True,
        help="The recipe of each Foodics product and modifier option becomes an Odoo kit: the sales of the point "
             "of sale consume its ingredients, and the Foodics consumption of the orders is not imported.")
    recipe_count = fields.Integer(compute='_compute_recipe_count')

    def _compute_recipe_count(self):
        counts = {backend.id: count for backend, count in self.env['om.foodics.recipe']._read_group(
            [('backend_id', 'in', self.ids)], ['backend_id'], ['__count'])}
        for backend in self:
            backend.recipe_count = counts.get(backend.id, 0)

    def action_open_recipes(self):
        return self._fdk_action('om.foodics.recipe', self.env._("Recipes"), 'list')

    def _fdk_report_models(self):
        return super()._fdk_report_models() + ['om.foodics.recipe']

    def _fdk_stock_kits(self):
        return self.import_recipes or super()._fdk_stock_kits()

    def _fdk_inventory_imported(self):
        res = super()._fdk_inventory_imported()
        if self.import_recipes:
            self._fdk_import_recipes()
        return res

    # ------------------------------------------------------------------
    # Recipes -> kits
    # ------------------------------------------------------------------

    def _fdk_import_recipes(self):
        """ A kit for each product and modifier option of the menu that has ingredients in Foodics. """
        self.ensure_one()
        client = self._fdk_client()
        for data in client.list('products', {'include': 'ingredients'}):
            self._fdk_recipe('product', data)
        for data in client.list('modifier_options', {'include': 'ingredients'}):
            self._fdk_recipe('option', data)

    def _fdk_recipe(self, kind, data):
        """ The kit of the Foodics product or modifier option ``data``: made, changed when its recipe
        changed, archived when it has no ingredient anymore. A bill of materials of the user is kept. """
        menu = self.env['om.foodics.product']._connector_find(self, data.get('id')).filtered(
            lambda b: b.kind == kind)
        product = menu.record_id
        Recipe = self.env['om.foodics.recipe'].with_context(active_test=False)
        key = f"{kind}:{data.get('id')}"
        recipe = Recipe._connector_find(self, key)
        if not product:
            return recipe.record_id
        lines = self._fdk_recipe_lines(product, data.get('ingredients') or [])
        bom = recipe.record_id
        if not lines:
            if bom.active:
                bom.sudo().active = False
            return bom
        if not bom:
            other = self.env['mrp.bom'].sudo().search([
                ('product_tmpl_id', '=', product.product_tmpl_id.id), '|', ('product_id', '=', product.id),
                ('product_id', '=', False), ('company_id', 'in', [False, self.company_id.id])], limit=1)
            if other:
                self._fdk_mismatch('other', self.env._(
                    "%(product)s has its own bill of materials in Odoo: the Foodics recipe is not used.",
                    product=product.display_name), product=product)
                return other
            bom = self._fdk_new_kit(product, lines)
        elif self._fdk_recipe_changed(bom, lines):
            bom = self._fdk_update_kit(bom, product, lines)
        elif not bom.active:
            bom.sudo().active = True
        Recipe._connector_bind(self, key, bom, {'name': product.display_name, 'kind': kind,
                                                'ingredient_count': len(lines)})
        return bom

    def _fdk_recipe_lines(self, product, ingredients):
        """ The components of a recipe: {(component, unit): quantity}. A quantity in the ingredient unit
        of Foodics is kept in it when Odoo knows that unit, else converted to the storage unit. """
        lines = {}
        for ingredient in ingredients:
            pivot = ingredient.get('pivot') or {}
            if ORDER_TYPES <= set(pivot.get('inactive_in_order_types') or []):
                continue
            component = self._fdk_inventory_item(ingredient)
            quantity = float(pivot.get('quantity') or 0.0)
            if not component or component == product or quantity <= 0:
                continue
            binding = self.env['om.foodics.inventory.item']._connector_find(self, ingredient['id'])
            unit = self._fdk_uom(binding.ingredient_unit)
            if not unit or not unit._has_common_reference(component.uom_id):
                unit = component.uom_id
                quantity = binding._fdk_quantity(quantity / (binding.factor or 1.0), component)
            key = (component, unit)
            lines[key] = lines.get(key, 0.0) + quantity
        return lines

    @staticmethod
    def _fdk_recipe_changed(bom, lines):
        current = {(line.product_id, line.uom_id): line.product_qty for line in bom.bom_line_ids}
        return set(current) != set(lines) or any(
            float_round(current[key] - quantity, precision_digits=6) for key, quantity in lines.items())

    def _fdk_kit_lines(self, lines):
        return [Command.create({'product_id': component.id, 'uom_id': unit.id, 'product_qty': quantity})
                for (component, unit), quantity in lines.items()]

    def _fdk_new_kit(self, product, lines):
        return self.env['mrp.bom'].sudo().create({
            'product_tmpl_id': product.product_tmpl_id.id, 'product_id': product.id, 'type': 'phantom',
            'product_qty': 1.0, 'uom_id': product.uom_id.id, 'company_id': self.company_id.id,
            'code': self.env._("Foodics"), 'bom_line_ids': self._fdk_kit_lines(lines)})

    def _fdk_update_kit(self, bom, product, lines):
        """ A recipe changed in Foodics: the lines of its kit are changed, or, once the kit was used by a
        sale, a new kit replaces it (the old one is archived, so that the returns of past sales stay right). """
        if self.env['stock.move'].sudo().search_count([('bom_line_id', 'in', bom.bom_line_ids.ids)], limit=1):
            bom.sudo().active = False
            return self._fdk_new_kit(product, lines)
        bom.sudo().write({'active': True, 'bom_line_ids': [Command.clear()] + self._fdk_kit_lines(lines)})
        return bom
