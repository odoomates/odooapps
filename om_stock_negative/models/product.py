from odoo import api, fields, models

from .om_stock_negative import POLICIES


class ProductCategory(models.Model):
    _inherit = 'product.category'

    om_negative_policy = fields.Selection(
        POLICIES, 'Negative Stock', company_dependent=True,
        help="Empty: the policy of the parent category, else of the location, the warehouse or the company.")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    om_negative_policy = fields.Selection(
        POLICIES, 'Negative Stock', company_dependent=True,
        help="What to do with an operation that takes more than the stock on hand.\n"
             "Empty: the policy of the product category, else of the location, the warehouse or the company.")
    om_negative_tolerance = fields.Float(
        'Negative Stock Tolerance', digits='Product Unit of Measure',
        help="The stock may go this far below zero without a warning, e.g. for liquids or rounding.")
    om_negative_policy_info = fields.Char('Policy Applied', compute='_compute_om_negative_policy_info')

    @api.depends_context('company')
    @api.depends('om_negative_policy', 'categ_id')
    def _compute_om_negative_policy_info(self):
        company = self.env.company
        labels = dict(self._fields['om_negative_policy']._description_selection(self.env))
        specific = None
        for template in self:
            policy, source = self.env['om.stock.negative']._get_policy(template, self.env['stock.location'], company)
            if source == template:
                template.om_negative_policy_info = self.env._("%s, set on the product", labels[policy])
            elif source._name == 'product.category':
                template.om_negative_policy_info = self.env._(
                    "%(policy)s, from the category %(category)s",
                    policy=labels[policy], category=source.display_name)
            else:
                if specific is None:
                    specific = self._get_om_negative_places(company, labels)
                info = self.env._("%(policy)s, from the company %(company)s",
                                  policy=labels[policy], company=company.display_name)
                if specific:
                    info = self.env._("%(info)s. Except: %(places)s", info=info, places=', '.join(specific))
                template.om_negative_policy_info = info

    @api.model
    def _get_om_negative_places(self, company, labels):
        """ The warehouses and locations with their own policy, which come before the one of the company. """
        places = [
            *self.env['stock.location'].sudo().search([
                ('om_negative_policy', '!=', False), ('company_id', 'in', [company.id, False])]),
            *self.env['stock.warehouse'].sudo().search([
                ('om_negative_policy', '!=', False), ('company_id', '=', company.id)]),
        ]
        return [f'{place.display_name} ({labels[place.om_negative_policy]})' for place in places]
