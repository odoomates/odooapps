import io
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# records staged at once when reading in the background
READ_CHUNK = 500


class OmAccountConnectorImportMixin(models.AbstractModel):
    """ One company of another system brought into one Odoo company: its log, and the reading of the source in the
    background, step by step, resumed where it stopped.

    The model of the source sets the names below, adds log_ids, problem_ids and mapping_ids, and reads one step of
    the queue in _connector_read_step. """
    _name = 'om.account.connector.import.mixin'
    _description = 'Accounting Connector Import'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    # the name of the source, in the messages
    _connector_source = ''
    _connector_log_model = ''
    # the external ID of the cron that calls _connector_cron_read
    _connector_read_cron = ''
    # the exceptions that stop a reading and are shown to the user, on top of UserError
    _connector_read_errors = ()

    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', string='Odoo Company', required=True,
                                 default=lambda self: self.env.company, tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    state = fields.Selection([
        ('draft', 'Connect'),
        ('analyzed', 'Analyze'),
    ], default='draft', required=True, tracking=True, copy=False)

    # reading in the background
    read_background = fields.Boolean(string='Read in the Background',
                                     help="Read the source in a background job, step by step: for big companies. You "
                                          "can close the browser meanwhile.")
    read_state = fields.Selection([
        ('idle', 'Not Started'),
        ('queued', 'Waiting'),
        ('running', 'Reading'),
        ('done', 'Done'),
        ('error', 'Error'),
    ], string='Background Reading', default='idle', required=True, readonly=True, copy=False)
    read_queue = fields.Json(readonly=True, copy=False)
    read_offset = fields.Integer(readonly=True, copy=False,
                                 help="The records of the current file already read: the job resumes after them.")
    read_total = fields.Integer(readonly=True, copy=False)
    read_step_ratio = fields.Float(readonly=True, copy=False, help="How far the current step is, from 0 to 1.")
    read_progress = fields.Float(string='Reading Progress', compute='_compute_read_progress')
    read_message = fields.Char(string='Reading Status', readonly=True, copy=False)
    last_read = fields.Datetime(readonly=True, copy=False)

    @api.depends('read_total', 'read_queue', 'read_state', 'read_step_ratio')
    def _compute_read_progress(self):
        for record in self:
            if record.read_state == 'done':
                record.read_progress = 100.0
            elif record.read_total:
                done = record.read_total - len(record.read_queue or []) + (record.read_step_ratio or 0.0)
                record.read_progress = 100.0 * done / record.read_total
            else:
                record.read_progress = 0.0

    # ------------------------------------------------------------------------------------------------------------
    # helpers

    def _connector_log(self, message, level='info', step=None):
        self.ensure_one()
        self.env[self._connector_log_model].sudo().create({
            'import_id': self.id, 'message': message, 'level': level, 'step': step,
        })
        if level == 'error':
            _logger.warning("%s import %s: %s", self._connector_source, self.id, message)

    def _connector_open(self, model, name, domain=None, context=None):
        """ The list of the records of this import. """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': model, 'view_mode': 'list,form',
            'domain': [('import_id', '=', self.id)] + (domain or []),
            'context': dict({'default_import_id': self.id}, **(context or {})),
        }

    def _connector_attachment_stream(self, attachment):
        """ A binary stream of an attachment, read piece by piece from the file store. """
        raw = attachment.raw
        if hasattr(raw, 'open'):
            return raw.open()
        return io.BytesIO(bytes(raw or b''))

    # ------------------------------------------------------------------------------------------------------------
    # reading in the background

    def _connector_check_not_reading(self):
        self.ensure_one()
        if self.read_state in ('queued', 'running'):
            raise UserError(self.env._("%s is being read in the background already.", self._connector_source))

    def _connector_start_reading(self, queue):
        """ Read the steps of the queue in the background; a step is a dictionary with at least its name. """
        self.ensure_one()
        self.write({'read_queue': queue, 'read_total': len(queue), 'read_offset': 0, 'read_state': 'queued',
                    'read_message': self.env._("Waiting for the background job.")})
        self._connector_log(self.env._("Reading in the background: %s steps.", len(queue)), step='read')
        self.env.ref(self._connector_read_cron)._trigger()

    def _connector_read_step(self, step):
        """ To override: read one step; False when the time of the job ran out (the step resumes from
        read_offset). """
        raise NotImplementedError

    def _connector_read_records(self, records, stage, attachment, stream):
        """ Stage the records of a file by chunks, each one committed. False when the time of the job ran out: the
        next run skips the records read before. """
        self.ensure_one()
        skip, chunk, read = self.read_offset, [], 0
        for record in records:
            read += 1
            if read <= skip:
                continue
            chunk.append(record)
            if len(chunk) >= READ_CHUNK:
                stage(chunk)
                ratio = min(stream.tell() / attachment.file_size, 0.99) if attachment.file_size else 0.0
                self.write({'read_offset': read, 'read_step_ratio': ratio, 'read_message': self.env._(
                    "%(file)s: %(count)s records read", file=attachment.name, count=read)})
                chunk = []
                if self.env['ir.cron']._commit_progress(0) <= 0:
                    return False
        if chunk:
            stage(chunk)
        return True

    @api.model
    def _connector_cron_read(self):
        Cron = self.env['ir.cron']
        for record in self.search([('read_state', 'in', ('queued', 'running'))]):
            record.read_state = 'running'
            while record.read_queue:
                step = record.read_queue[0]
                try:
                    # each chunk is committed: an error undoes the current chunk only
                    finished = record._connector_read_step(step)
                except (*self._connector_read_errors, UserError) as error:
                    self.env.cr.rollback()
                    self.env.invalidate_all()
                    record.write({'read_state': 'error', 'read_message': str(error)})
                    record._connector_log(self.env._("Reading %(step)s failed: %(error)s", step=step.get('name'),
                                                     error=error), 'error', 'read')
                    Cron._commit_progress(0)
                    break
                if not finished:
                    return
                record.write({'read_queue': record.read_queue[1:], 'read_offset': 0, 'read_step_ratio': 0.0,
                              'read_message': self.env._("%s read.", step.get('name'))})
                if Cron._commit_progress(1, remaining=len(record.read_queue or [])) <= 0:
                    return
            if record.read_state == 'running' and not record.read_queue:
                record._connector_finish_read()
                record.write({'read_state': 'done', 'read_message': self.env._("Everything was read.")})
                Cron._commit_progress(0)

    def _connector_finish_read(self):
        self.action_analyze()
        self._connector_after_read()

    def _connector_after_read(self):
        """ Hook: a reading of the source finished. """
        return True

    def _connector_reset_reading(self):
        """ The values of an import whose data was cleared. """
        return {'state': 'draft', 'read_state': 'idle', 'read_queue': False, 'read_offset': 0, 'read_total': 0,
                'read_message': False}

    def action_analyze(self):
        """ To extend: link the records read, look for problems. """
        self.filtered(lambda record: record.state == 'draft').state = 'analyzed'
        return True

    def action_resume_reading(self):
        for record in self.filtered(lambda r: r.read_state == 'error' and r.read_queue):
            record.write({'read_state': 'queued', 'read_message': self.env._("Waiting for the background job.")})
        self.env.ref(self._connector_read_cron)._trigger()
        return True

    def action_back_to_connect(self):
        self.write({'state': 'draft'})
        return True
