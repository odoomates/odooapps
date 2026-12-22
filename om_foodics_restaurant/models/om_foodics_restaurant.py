import re

from odoo import Command, fields, models

# Foodics order types: 1 dine in, 2 pick up, 3 delivery, 4 drive thru
PRESETS = {
    1: 'pos_restaurant.pos_takein_preset',
    2: 'pos_restaurant.pos_takeout_preset',
    3: 'pos_restaurant.pos_delivery_preset',
    4: 'pos_restaurant.pos_takeout_preset',
}


class OmFoodicsSection(models.Model):
    """ A section of a Foodics branch and its Odoo restaurant floor. """
    _name = 'om.foodics.section'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Section'

    record_id = fields.Many2one('restaurant.floor', string='Floor', ondelete='cascade', index=True)
    branch_id = fields.Many2one('om.foodics.branch', ondelete='cascade', readonly=True, index=True)


class OmFoodicsTable(models.Model):
    """ A table of a Foodics section and its Odoo restaurant table. """
    _name = 'om.foodics.table'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Table'

    record_id = fields.Many2one('restaurant.table', string='Table', ondelete='cascade', index=True)
    section_id = fields.Many2one('om.foodics.section', ondelete='cascade', readonly=True,
                                 index=True)


class OmFoodicsBranch(models.Model):
    _inherit = 'om.foodics.branch'

    sections = fields.Json(string='Sections and Tables', readonly=True,
                           help="The sections and tables of the branch, as Foodics gives them.")
    section_ids = fields.One2many('om.foodics.section', 'branch_id')


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    def _fdk_branch_params(self):
        params = dict(super()._fdk_branch_params())
        params['include'] = ','.join(filter(None, [params.get('include'), 'sections', 'sections.tables']))
        return params

    def _fdk_branch_imported(self, binding, data):
        res = super()._fdk_branch_imported(binding, data)
        binding.sections = [
            {'id': s['id'], 'name': s.get('name'), 'deleted': bool(s.get('deleted_at')),
             'tables': [{'id': t['id'], 'name': t.get('name'), 'seats': t.get('seats'),
                         'deleted': bool(t.get('deleted_at'))} for t in s.get('tables') or []]}
            for s in data.get('sections') or []] or False
        if binding.record_id and binding.record_id.module_pos_restaurant \
                and not binding.record_id.has_active_session:
            floors = self._fdk_floors(binding)
            missing = floors - binding.record_id.floor_ids
            if missing:
                binding.record_id.sudo().floor_ids = [Command.link(floor.id) for floor in missing]
        return res

    def _fdk_branch_config_vals(self, branch, warehouse):
        vals = super()._fdk_branch_config_vals(branch, warehouse)
        vals['module_pos_restaurant'] = True
        floors = self._fdk_floors(branch)
        if floors:
            vals['floor_ids'] = [Command.set(floors.ids)]
        return vals

    def _fdk_floors(self, branch):
        """ The floors of the sections of ``branch``, with their tables: found or created. """
        Section = self.env['om.foodics.section']
        floors = self.env['restaurant.floor']
        for sequence, section in enumerate(branch.sections or [], start=1):
            binding = Section._connector_find(self, section['id'])
            floor = binding.record_id
            if section.get('deleted') and not floor:
                continue
            name = section.get('name') or self.env._("Section %(number)s", number=sequence)
            if not floor:
                floor = self.env['restaurant.floor'].sudo().create({'name': name, 'sequence': sequence})
            elif floor.name != name:
                floor.sudo().name = name
            Section._connector_bind(self, section['id'], floor, {'name': name, 'branch_id': branch.id})
            self._fdk_tables(Section._connector_find(self, section['id']), section.get('tables') or [])
            if not section.get('deleted'):
                floors |= floor
        return floors

    def _fdk_tables(self, section, tables):
        Table = self.env['om.foodics.table']
        floor = section.record_id
        used = set(floor.with_context(active_test=False).table_ids.mapped('table_number'))
        for index, data in enumerate(tables):
            table = Table._fdk_record(self, data['id'])
            if table or data.get('deleted'):
                if table and data.get('seats'):
                    table.sudo().seats = int(data['seats'])
                continue
            number = self._fdk_table_number(data.get('name'), used)
            used.add(number)
            table = self.env['restaurant.table'].sudo().create({
                'floor_id': floor.id, 'table_number': number, 'seats': int(data.get('seats') or 2),
                'floor_plan_layout': {'left': 20 + (index % 8) * 110, 'top': 20 + (index // 8) * 110,
                                      'width': 90, 'height': 90, 'shape': 'square'}})
            Table._connector_bind(self, data['id'], table, {'name': data.get('name'), 'section_id': section.id})

    @staticmethod
    def _fdk_table_number(name, used):
        """ The number of a table: the digits of its Foodics name (T12 -> 12), else the next free one. """
        digits = re.findall(r'\d+', name or '')
        number = int(digits[-1]) if digits else 0
        if not number or number in used:
            number = max(used | {0}) + 1
        return number

    def _fdk_order_vals(self, data, vals, branch):
        vals = super()._fdk_order_vals(data, vals, branch)
        table = self.env['om.foodics.table']._fdk_record(self, (data.get('table') or {}).get('id'))
        if table:
            vals['table_id'] = table.id
        if data.get('guests'):
            vals['customer_count'] = int(data['guests'])
        preset = self._fdk_order_preset(data.get('type'))
        if preset:
            vals['preset_id'] = preset.id
        return vals

    def _fdk_order_preset(self, order_type):
        """ The preset of the point of sale for the Foodics order type: dine in, takeout or delivery
        (none when that preset was removed in Odoo). """
        xmlid = PRESETS.get(order_type)
        return self.env.ref(xmlid, raise_if_not_found=False) if xmlid else self.env['pos.preset']
