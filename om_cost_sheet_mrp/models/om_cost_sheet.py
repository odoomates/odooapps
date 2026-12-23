from odoo import fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import float_round


class OmCostSheet(models.Model):
    _inherit = 'om.cost.sheet'

    bom_id = fields.Many2one(
        'mrp.bom', string="Bill of Materials", check_company=True, copy=True, index='btree_not_null',
        domain="[('type', '=', 'normal'), '|', ('product_id', '=', product_id), '&', ('product_id', '=', False), "
               "('product_tmpl_id.product_variant_ids', '=', product_id)]",
        help="Its components and operations fill the cost sheet.")
    bom_detail = fields.Boolean(
        string="Detail Sub-assemblies",
        help="Lists the components and operations of the sub-assemblies, in place of their product cost.")

    def write(self, vals):
        if {'bom_id', 'bom_detail'} & vals.keys():
            self._check_open()
        return super().write(vals)

    def action_load_bom(self):
        self.ensure_one()
        self._check_open()
        if not self.product_id:
            raise UserError(self.env._("Set the product first."))
        if not self.bom_id:
            self.bom_id = self.env['mrp.bom']._bom_find(
                self.product_id, company_id=self.company_id.id, bom_type='normal')[self.product_id]
        if not self.bom_id:
            raise UserError(self.env._("%s has no bill of materials.", self.product_id.display_name))
        sheet = self.with_company(self.company_id)
        # what one unit of the cost sheet takes of the bill of materials
        factor = self.product_uom_id._compute_quantity(1.0, self.bom_id.uom_id, round=False) / self.bom_id.product_qty
        lines = sheet._bom_lines(self.bom_id, self.product_id, factor, self.bom_id)
        overheads = []
        share = sum(self.bom_id.byproduct_ids.filtered(
            lambda byproduct: not byproduct._skip_byproduct_line(self.product_id)).mapped('cost_share'))
        if share:
            overheads.append({
                'name': self.env._("Cost of the by-products"), 'method': 'percent', 'base': 'bom', 'rate': -share,
                'sequence': 0, 'from_bom': True})
        self.write({
            'line_ids': [
                *(Command.delete(line.id) for line in self.line_ids if line.from_bom),
                *(Command.create({'sequence': position, 'from_bom': True, **vals})
                  for position, vals in enumerate(lines))],
            'overhead_ids': [
                *(Command.delete(line.id) for line in self.overhead_ids if line.from_bom),
                *(Command.create(vals) for vals in overheads)],
        })

    def _bom_lines(self, bom, product, factor, parents):
        """ :param factor: how many times `bom` is made for one unit of the cost sheet
            :param parents: the bills of materials this one is in, itself included
            :return: the values of the cost lines of `bom` """
        values = []
        for line in bom.bom_line_ids:
            if line._skip_bom_line(product):
                continue
            quantity = line.product_qty * factor
            child = self._get_detailed_bom(line, parents)
            if child:
                child_factor = line.uom_id._compute_quantity(quantity, child.uom_id, round=False) / child.product_qty
                values += self._bom_lines(child, line.product_id, child_factor, parents | child)
            else:
                values.append({
                    'product_id': line.product_id.id,
                    'product_uom_id': line.uom_id.id,
                    'quantity': quantity,
                    'cost_type': 'material' if line.product_id.type != 'service' else 'other',
                })
        for operation in bom.operation_ids:
            if not operation._skip_operation_line(product):
                values += self._operation_lines(operation, product, factor)
        if bom.type == 'normal' and bom.extra_cost:
            values.append({
                'name': self.env._("Extra cost: %s", product.display_name),
                'cost_type': 'other',
                'quantity': bom.product_qty * factor,
                'product_uom_id': bom.uom_id.id,
                'cost_unit': bom.extra_cost,
            })
        return values

    def _get_detailed_bom(self, line, parents):
        """ :return: the bill of materials listed in place of `line`: always for a kit, on request for a
            sub-assembly. One with by-products keeps its product cost, a part of which is theirs. """
        child = line.child_bom_id
        if not child or child in parents or child.type not in ('phantom', 'normal'):
            return self.env['mrp.bom']
        if child.type == 'normal' and (not self.bom_detail or any(child.byproduct_ids.mapped('cost_share'))):
            return self.env['mrp.bom']
        return child

    def _operation_lines(self, operation, product, factor):
        """ The setup and the cleanup once per job, and the time of a cycle for each cycle started """
        bom, workcenter = operation.bom_id, operation.workcenter_id
        capacity, setup, cleanup = workcenter._get_capacity(product, bom.uom_id, bom.product_qty or 1)
        common = {
            'cost_type': 'machine',
            'workcenter_id': workcenter.id,
            'product_uom_id': self.env.ref('uom.product_uom_hour').id,
            'cost_unit': workcenter.costs_hour,
        }
        values = []
        if setup + cleanup:
            values.append({
                **common, 'name': self.env._("%s: setup and cleanup", operation.name), 'basis': 'job',
                'quantity': (setup + cleanup) / 60})
        if operation.time_cycle:
            values.append({
                **common, 'name': operation.name, 'basis': 'batch',
                'batch_size': capacity / (bom.product_qty * factor),
                'quantity': operation.time_cycle * 100 / (workcenter.time_efficiency or 100) / 60})
        return values

    def action_create_bom(self):
        """ A bill of materials for the quantity of the cost sheet: the materials with their wastage, the lines with
        a work center as operations, and the other direct costs as its extra cost. """
        self.ensure_one()
        if not self.product_id:
            raise UserError(self.env._("Set the product first."))
        materials = self.line_ids.filtered(lambda line: line.product_id and line.product_id.type != 'service')
        missing = self.line_ids.filtered(lambda line: line.cost_type == 'material') - materials
        if missing:
            raise UserError(self.env._(
                "Set the product of these materials first: %s", ', '.join(missing.mapped('name'))))
        timed = (self.line_ids - materials).filtered(lambda line: line.workcenter_id and line._to_hours(
            1.0, line.product_uom_id))
        others = self.line_ids - materials - timed
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.product_id.product_tmpl_id.id,
            'product_id': self.product_id.id if len(self.product_id.product_tmpl_id.product_variant_ids) > 1 else False,
            'product_qty': self.quantity,
            'uom_id': self.product_uom_id.id,
            'company_id': self.company_id.id,
            'code': self.name,
            'extra_cost': sum(others.mapped('subtotal')) / self.quantity,
            'bom_line_ids': [Command.create({
                'product_id': line.product_id.id,
                'product_qty': line.total_quantity,
                'uom_id': line.product_uom_id.id,
            }) for line in materials if line.total_quantity],
        })
        self._create_operations(bom, timed)
        self.message_post(body=self.env._("Bill of materials created: %s", bom._get_html_link()))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.bom',
            'view_mode': 'form',
            'res_id': bom.id,
        }

    def _create_operations(self, bom, lines):
        """ One operation for the lines of a work center that follow each other: Odoo adds the setup and the cleanup
        of the work center by itself, and counts the time per cycle """
        groups = []
        for line in lines:
            if groups and groups[-1][0].workcenter_id == line.workcenter_id and 'job' in (
                    groups[-1][-1].basis, line.basis):
                groups[-1] += line
            else:
                groups.append(line)
        for group in groups:
            workcenter = group.workcenter_id
            capacity, setup, cleanup = workcenter._get_capacity(self.product_id, bom.uom_id, bom.product_qty)
            cycles = float_round(bom.product_qty / capacity, precision_digits=0, rounding_method='UP') or 1
            minutes = sum(line._hours_at(self.quantity) for line in group) * 60 - setup - cleanup
            named = group.filtered(lambda line: line.basis != 'job') or group
            self.env['mrp.routing.workcenter'].create({
                'name': named[0].name,
                'bom_id': bom.id,
                'workcenter_id': workcenter.id,
                'time_mode': 'manual',
                'time_cycle_manual': max(minutes, 0) / cycles * (workcenter.time_efficiency or 100) / 100,
            })
