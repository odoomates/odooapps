from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    maintenance_location_id = fields.Many2one(
        'stock.location', check_company=True,
        help="Spare parts used on maintenance requests go to this location.")

    def _get_maintenance_location(self):
        """ Own usage location of the parts, created the first time parts are used. """
        self.ensure_one()
        company = self.sudo()
        if not company.maintenance_location_id:
            # made once, also when two requests use their first part at the same time
            company.lock_for_update(allow_referencing=True)
            company.maintenance_location_id = self.env['stock.location'].sudo().create({
                'name': self.env._("Maintenance"),
                'usage': 'inventory',
                'company_id': company.id,
            })
        return company.maintenance_location_id
