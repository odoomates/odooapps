from odoo import models


class MrpBomLine(models.Model):
    _name = 'mrp.bom.line'
    _inherit = ['mrp.bom.line', 'om.mrp.bom.content.mixin']


class MrpBomByproduct(models.Model):
    _name = 'mrp.bom.byproduct'
    _inherit = ['mrp.bom.byproduct', 'om.mrp.bom.content.mixin']


class MrpRoutingWorkcenter(models.Model):
    _name = 'mrp.routing.workcenter'
    _inherit = ['mrp.routing.workcenter', 'om.mrp.bom.content.mixin']
