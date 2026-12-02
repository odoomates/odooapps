from odoo import api, fields, models


class OmConnectorFiscalRule(models.Model):
    """ The fiscal position of the orders of the shops by the country they ship from (the country of
    the warehouse of the order) and the country they ship to: for a shop with warehouses in several
    countries, e.g. the One-Stop Shop of the European Union. Used by the connections that have
    Fiscal Position by Origin; the first rule that matches wins. """
    _name = 'om.connector.fiscal.rule'
    _description = 'Fiscal Position by Origin'
    _order = 'sequence, id'
    _check_company_auto = True

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    origin_country_id = fields.Many2one(
        'res.country', string='Ships From', required=True,
        help="The country of the warehouse of the order (its address), else of the company.")
    country_ids = fields.Many2many('res.country', string='Ships To',
                                   help="The countries of the delivery address. Empty: all, but the group below.")
    country_group_id = fields.Many2one('res.country.group', string='Ships To (Group)',
                                       help="Or a group of countries, e.g. Europe.")
    fiscal_position_id = fields.Many2one('account.fiscal.position', required=True, check_company=True)

    def _matches(self, origin, destination):
        self.ensure_one()
        if self.origin_country_id != origin:
            return False
        if not self.country_ids and not self.country_group_id:
            return True
        return bool(destination) and (destination in self.country_ids
                                      or destination in self.country_group_id.country_ids)

    @api.model
    def _find(self, company, warehouse, delivery):
        """ The fiscal position of the first rule of ``company`` that matches an order shipped from
        ``warehouse`` to the address ``delivery``, or an empty recordset. """
        origin = warehouse.partner_id.country_id or company.country_id
        destination = delivery.country_id
        rule = self.search([('company_id', '=', company.id)]).filtered(lambda r: r._matches(origin, destination))[:1]
        return rule.fiscal_position_id


class OmConnectorBackendMixin(models.AbstractModel):
    _inherit = 'om.connector.backend.mixin'

    fiscal_position_by_origin = fields.Boolean(
        string='Fiscal Position by Origin',
        help="The orders get the fiscal position of the first rule of Fiscal Positions by Origin that matches "
             "the country of their warehouse and of their delivery address (e.g. One-Stop Shop). Off: as Odoo "
             "chooses it from the customer.")

    def _connector_origin_fiscal_position(self, warehouse, delivery):
        """ The fiscal position of an order shipped from ``warehouse`` to ``delivery`` by the rules of
        origin, when the connection uses them; else an empty recordset. """
        self.ensure_one()
        if not self.fiscal_position_by_origin:
            return self.env['account.fiscal.position']
        return self.env['om.connector.fiscal.rule'].sudo()._find(self.company_id, warehouse, delivery)
