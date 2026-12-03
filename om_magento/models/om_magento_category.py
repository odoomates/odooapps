from odoo import _, api, fields, models


class OmMagentoCategory(models.Model):
    """ A category of the Magento catalog, linked to an Odoo product category. """
    _name = 'om.magento.category'
    _description = 'Magento Category'
    _inherit = ['om.connector.binding.mixin']
    _order = 'store_id, complete_name'
    _connector_backend_field = 'store_id'
    _connector_record_field = 'category_id'

    name = fields.Char(readonly=True)
    complete_name = fields.Char(related='category_id.complete_name', store=True)
    store_id = fields.Many2one('om.magento.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    category_id = fields.Many2one('product.category', string='Product Category', required=True, ondelete='cascade')
    parent_external_id = fields.Char(string='Parent', readonly=True)

    _store_external_unique = models.Constraint('unique (store_id, external_id)',
                                               "A Magento category is linked once per store.")

    @api.model
    def _connector_job_mag_import_categories(self, job):
        return self._mag_import_categories(job.backend)

    @api.model
    def _mag_import_categories(self, store):
        """ The category tree of Magento as product categories: the root catalog (level 0) is left
        out, the root category of each website (level 1) is a top category of Odoo. """
        tree = store._mag_get('categories') or {}
        Category = self.env['product.category']
        count = 0

        def walk(node, parent):
            nonlocal count
            category = parent
            if (node.get('level') or 0) >= 1 and node.get('name'):
                binding = self._connector_find(store, node['id'])
                vals = {'name': node['name'], 'parent_id': parent.id or False}
                if binding:
                    category = binding.category_id
                    if category.name != vals['name'] or category.parent_id != parent:
                        category.write(vals)
                else:
                    category = Category.search([('name', '=', node['name']),
                                                ('parent_id', '=', parent.id or False)], limit=1) \
                        or Category.create(vals)
                self._connector_bind(store, node['id'], category, {
                    'name': node['name'], 'parent_external_id': str(node.get('parent_id') or '')})
                count += 1
            for child in node.get('children_data') or []:
                walk(child, category)

        walk(tree, Category)
        return _("%(count)s categories imported", count=count)

    @api.model
    def _mag_category(self, store, data):
        """ The Odoo category of the first category of the Magento product ``data``, if imported. """
        links = ((data.get('extension_attributes') or {}).get('category_links') or [])
        for link in links:
            binding = self._connector_find(store, link.get('category_id'))
            if binding:
                return binding.category_id
        return self.env['product.category']
