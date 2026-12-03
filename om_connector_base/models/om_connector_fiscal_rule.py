from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class OmConnectorFiscalRule(models.Model):
    """ The fiscal position of the orders of the shops by the country they ship from (the country of
    the warehouse of the order) and the country they ship to: for a shop with warehouses in several
    countries, e.g. the One-Stop Shop of the European Union. Used by the connections that have
    Fiscal Position by Origin.

    A rule may also ask for a customer with or without a VAT number (B2B or B2C), delivery states and a
    range of zip codes, as the fiscal positions of Odoo do. Among the rules that match, those with one of
    these conditions come first, then the first rule in their order wins. A fiscal position set on the
    customer (or its delivery address) is kept, unless the rule says to override it. """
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
    vat_required = fields.Selection(
        [('any', 'Any Customer'), ('vat', 'With a VAT Number (B2B)'), ('no_vat', 'Without a VAT Number (B2C)')],
        string='Customer', required=True, default='any',
        help="The customer of the order (its company) has a VAT number or not, e.g. a business buyer of the "
             "European Union is invoiced with the intra-community position, a consumer with the VAT of its "
             "country.")
    state_ids = fields.Many2many('res.country.state', string='Ships To (States)',
                                 help="The states of the delivery address. Empty: all.")
    zip_from = fields.Char(string='Zip From', help="With Zip To: the zip codes of the delivery address in this range.")
    zip_to = fields.Char(string='Zip To')
    override_partner = fields.Boolean(
        string="Override the Customer's Position",
        help="Applies the rule also to the customers who have a fiscal position of their own (on the customer or "
             "its delivery address). Off: their own fiscal position is kept.")
    fiscal_position_id = fields.Many2one('account.fiscal.position', required=True, check_company=True)

    @api.constrains('zip_from', 'zip_to')
    def _check_zip(self):
        for rule in self:
            if bool(rule.zip_from) != bool(rule.zip_to) or (rule.zip_from and rule.zip_from > rule.zip_to):
                raise ValidationError(_("Give both zip codes of the range, the first one not above the second."))

    @api.model
    def _zip_values(self, zip_from, zip_to):
        """ Zip codes made of digits compare as numbers: padded with zeros to the same length. """
        if zip_from and zip_to:
            length = max(len(zip_from), len(zip_to))
            if zip_from.isdigit():
                zip_from = zip_from.rjust(length, '0')
            if zip_to.isdigit():
                zip_to = zip_to.rjust(length, '0')
        return zip_from, zip_to

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('zip_from') and vals.get('zip_to'):
                vals['zip_from'], vals['zip_to'] = self._zip_values(vals['zip_from'].strip(), vals['zip_to'].strip())
        return super().create(vals_list)

    def write(self, vals):
        if not (vals.get('zip_from') or vals.get('zip_to')):
            return super().write(vals)
        for rule in self:
            zips = dict(zip(('zip_from', 'zip_to'), self._zip_values(
                (vals.get('zip_from') or rule.zip_from or '').strip(), (vals.get('zip_to') or rule.zip_to or '').strip())))
            super(OmConnectorFiscalRule, rule).write({**vals, **zips})
        return True

    def _matches(self, origin, destination, delivery=None, partner=None):
        self.ensure_one()
        if self.origin_country_id != origin:
            return False
        if (self.country_ids or self.country_group_id) and not (
                bool(destination) and (destination in self.country_ids
                                       or destination in self.country_group_id.country_ids)):
            return False
        if self.vat_required != 'any':
            has_vat = bool(partner) and self.env['account.fiscal.position']._get_vat_valid(
                partner.commercial_partner_id, company=self.company_id)
            if has_vat != (self.vat_required == 'vat'):
                return False
        if self.state_ids and not (delivery and delivery.state_id in self.state_ids):
            return False
        if self.zip_from and self.zip_to:
            code = ((delivery.zip if delivery else '') or '').strip()
            if code.isdigit() and self.zip_from.isdigit():
                code = code.rjust(len(self.zip_from), '0')
            if not code or not self.zip_from <= code <= self.zip_to:
                return False
        return True

    def _specific(self):
        """ A rule with a condition on the customer, the states or the zip codes comes before the others. """
        self.ensure_one()
        return self.vat_required != 'any' or bool(self.state_ids) or bool(self.zip_from and self.zip_to)

    @api.model
    def _find(self, company, warehouse, delivery, partner=None):
        """ The fiscal position of the first rule of ``company`` that matches an order of ``partner``
        (the customer, its invoice address) shipped from ``warehouse`` to the address ``delivery``, or an
        empty recordset. When the customer or the delivery address has a fiscal position of its own, only
        the rules that override it apply. """
        origin = warehouse.partner_id.country_id or company.country_id
        destination = delivery.country_id
        own = any(p.with_company(company).property_account_position_id for p in (delivery, partner) if p)
        rules = self.search([('company_id', '=', company.id)]).filtered(
            lambda r: (r.override_partner or not own) and r._matches(origin, destination, delivery, partner))
        rule = rules.sorted(lambda r: not r._specific())[:1]
        return rule.fiscal_position_id


class OmConnectorBackendMixin(models.AbstractModel):
    _inherit = 'om.connector.backend.mixin'

    fiscal_position_by_origin = fields.Boolean(
        string='Fiscal Position by Origin',
        help="The orders get the fiscal position of the first rule of Fiscal Positions by Origin that matches "
             "the country of their warehouse and their delivery address (e.g. One-Stop Shop), and the customer "
             "(with or without a VAT number). A customer with a fiscal position of its own keeps it, unless the "
             "rule overrides it. Off: as Odoo chooses it from the customer.")

    def _connector_origin_fiscal_position(self, warehouse, delivery, partner=None):
        """ The fiscal position of an order of ``partner`` (its invoice address) shipped from ``warehouse``
        to ``delivery`` by the rules of origin, when the connection uses them; else an empty recordset. """
        self.ensure_one()
        if not self.fiscal_position_by_origin:
            return self.env['account.fiscal.position']
        return self.env['om.connector.fiscal.rule'].sudo()._find(self.company_id, warehouse, delivery, partner)
