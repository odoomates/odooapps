from odoo import fields, models


class OmConnectorJobAttempt(models.Model):
    """ One run of a job: when, how long, and how it ended. Trying a job again adds lines; the
    error of the job itself is the one of its last run. """
    _name = 'om.connector.job.attempt'
    _description = 'Connector Job Attempt'
    _order = 'date_start desc, id desc'

    job_id = fields.Many2one('om.connector.job', required=True, ondelete='cascade', index=True, readonly=True)
    company_id = fields.Many2one(related='job_id.company_id', store=True, index=True)
    date_start = fields.Datetime(string='Started On', required=True, readonly=True)
    duration = fields.Float(string='Duration (s)', digits=(16, 3), readonly=True)
    result = fields.Selection([
        ('done', 'Done'),
        ('retry', 'To Try Again'),
        ('failed', 'Failed'),
    ], required=True, readonly=True)
    error = fields.Text(readonly=True)
    traceback = fields.Text(readonly=True, groups='om_connector_base.group_om_connector_manager')
    stored_data = fields.Boolean(string='On Stored Data', readonly=True,
                                 help="The run processed the data received before, not the latest of the shop.")
