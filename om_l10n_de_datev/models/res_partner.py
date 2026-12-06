from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_datev_customer_account = fields.Integer(
        string='DATEV Customer Account', company_dependent=True, copy=False,
        help="Personal account (Debitor) of this customer in DATEV. Left empty, the DATEV export gives the next free "
             "number of the customer range and keeps it.")
    om_datev_vendor_account = fields.Integer(
        string='DATEV Vendor Account', company_dependent=True, copy=False,
        help="Personal account (Kreditor) of this vendor in DATEV. Left empty, the DATEV export gives the next free "
             "number of the vendor range and keeps it.")

    @api.constrains('om_datev_customer_account', 'om_datev_vendor_account')
    def _check_om_datev_accounts(self):
        company = self.env.company
        for kind, field in (('customer', 'om_datev_customer_account'), ('vendor', 'om_datev_vendor_account')):
            low, high = company._om_datev_personal_range(kind)
            for partner in self.filtered(field):
                number = partner[field]
                if not low <= number <= high:
                    raise ValidationError(_(
                        "The DATEV %(kind)s account of %(partner)s must be between %(low)s and %(high)s.",
                        kind=_("customer") if kind == 'customer' else _("vendor"),
                        partner=partner.display_name, low=low, high=high))
                if self.with_context(active_test=False).search_count(
                        [(field, '=', number), ('id', '!=', partner.id)], limit=1):
                    raise ValidationError(_("The DATEV account %(number)s is already used by another partner.",
                                            number=number))
