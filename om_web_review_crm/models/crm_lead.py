from odoo import models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    def action_om_review_assign_me(self):
        """ The current user becomes the salesperson of the leads. """
        self.write({'user_id': self.env.uid})
        return True
