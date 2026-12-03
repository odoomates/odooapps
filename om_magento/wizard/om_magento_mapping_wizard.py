import base64
import csv
import io

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..tools.client import quote_sku

HEADERS = ['magento_sku', 'odoo_reference', 'odoo_barcode']


class OmMagentoMappingWizard(models.TransientModel):
    """ Link Magento products to Odoo products from a CSV or Excel file: for catalogues whose SKUs
    are not the Internal References of Odoo. """
    _name = 'om.magento.mapping.wizard'
    _description = 'Map Magento Products to Odoo Products'

    store_id = fields.Many2one('om.magento.store', required=True, domain="[('state', '=', 'connected')]")
    file = fields.Binary(required=True)
    filename = fields.Char()
    template_file = fields.Binary(compute='_compute_template_file')
    template_filename = fields.Char(compute='_compute_template_file')

    def _compute_template_file(self):
        content = ','.join(HEADERS) + '\nMH01-XS-Black,MUG-1,\n'
        for wizard in self:
            wizard.template_file = base64.b64encode(content.encode())
            wizard.template_filename = 'magento_mapping.csv'

    def _rows(self):
        content = base64.b64decode(self.file)
        name = (self.filename or '').lower()
        if name.endswith(('.xlsx', '.xls')):
            try:
                import openpyxl
            except ImportError as e:
                raise UserError(_("Reading Excel files needs the Python library openpyxl.")) from e
            sheet = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
            rows = [[('' if c is None else str(c)).strip() for c in row] for row in sheet.iter_rows(values_only=True)]
        else:
            rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(content.decode('utf-8-sig')))]
        if not rows:
            raise UserError(_("The file is empty."))
        header = [h.lower() for h in rows[0]]
        if 'magento_sku' not in header or not ({'odoo_reference', 'odoo_barcode'} & set(header)):
            raise UserError(_("The file needs the columns %(columns)s.", columns=', '.join(HEADERS)))
        return [dict(zip(header, row)) for row in rows[1:] if any(row)]

    def action_map(self):
        self.ensure_one()
        store = self.store_id
        Product = self.env['product.product'].with_context(active_test=False)
        Template = self.env['om.magento.product.template']
        Variant = self.env['om.magento.product']
        errors, count = [], 0
        for number, row in enumerate(self._rows(), 2):
            ref, barcode = row.get('odoo_reference'), row.get('odoo_barcode')
            product = Product.search([('default_code', '=', ref)], limit=2) if ref else Product.browse()
            if not product and barcode:
                product = Product.search([('barcode', '=', barcode)], limit=2)
            if len(product) != 1:
                errors.append(_("Line %(line)s: no single Odoo product %(ref)s", line=number, ref=ref or barcode))
                continue
            sku = row.get('magento_sku') or ''
            data = store._mag_get(f'products/{quote_sku(sku)}') if sku else None
            if not data:
                errors.append(_("Line %(line)s: no Magento product %(sku)s", line=number, sku=sku))
                continue
            template_binding = Template._connector_bind(store, str(data['id']), product.product_tmpl_id, {
                'name': data.get('name'), 'sku': data['sku'], 'active': True,
                'mag_type': data.get('type_id') if data.get('type_id') in dict(Template._fields['mag_type'].selection)
                else False})
            Variant._mag_bind_variant(store, template_binding, Template._mag_variant_values(data), product)
            count += 1
        message = _("%(count)s product(s) linked.", count=count)
        if errors:
            message += '\n' + '\n'.join(errors)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'message': message, 'type': 'warning' if errors else 'success', 'sticky': bool(errors),
                       'next': {'type': 'ir.actions.act_window_close'}},
        }
