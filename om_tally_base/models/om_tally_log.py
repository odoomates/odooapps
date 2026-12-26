from odoo import fields, models


class OmTallyLog(models.Model):
    _name = 'om.tally.log'
    _description = 'Tally Import Log'
    _inherit = 'om.account.connector.log.mixin'

    import_id = fields.Many2one('om.tally.import', required=True, ondelete='cascade', index=True)


class OmTallyProblem(models.Model):
    """ What the analysis found that the user should look at before importing. """
    _name = 'om.tally.problem'
    _description = 'Tally Data Problem'
    _inherit = 'om.account.connector.problem.mixin'

    import_id = fields.Many2one('om.tally.import', required=True, ondelete='cascade', index=True)
