from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.models import get_public_method


class ApprovalAsk(models.TransientModel):
    """ The click on a button needing an approval: the requester says why, with files, then the approval is
    asked for each record selected. """
    _name = 'approval.ask'
    _description = 'Ask for Approval'

    res_model = fields.Char(required=True)
    method = fields.Char(required=True)
    res_ids = fields.Json(required=True, help='The records to ask the approval for.')
    all_ids = fields.Json(help='All the records the button was clicked for.')
    waiting_ids = fields.Json(help='The requests already asked and waiting.')
    message = fields.Text(readonly=True)
    note_required = fields.Boolean(readonly=True)
    note = fields.Text(string='Why')
    attachment_ids = fields.Many2many('ir.attachment', 'approval_ask_attachment_rel', 'ask_id', 'attachment_id',
                                      string='Files')
    summary = fields.Text(compute='_compute_summary')

    @api.depends('res_model', 'res_ids', 'all_ids', 'waiting_ids')
    def _compute_summary(self):
        for wizard in self:
            lines = []
            if wizard.res_model in self.env and wizard.res_ids:
                names = self.env[wizard.res_model].browse(wizard.res_ids).exists().mapped('display_name')
                lines.append(self.env._('Approval asked for: %s', ', '.join(names)))
            requests = self.env['approval.request'].sudo().browse(wizard.waiting_ids or []).exists()
            if requests:
                # those of the button the user clicked, on records they read
                records = wizard._button_records()._filtered_access('read')
                requests = requests.filtered(lambda r: r.res_model == wizard.res_model and r.res_id in records.ids)
            for request in requests:
                lines.append(self.env._('%(record)s already waits for %(step)s (%(request)s).',
                                        record=request.document_name, step=request.approval_step,
                                        request=request.name))
            wizard.summary = '\n'.join(lines)

    def _button_records(self):
        """ :return: all the records the button was clicked for """
        self.ensure_one()
        if self.res_model not in self.env:
            return self.browse()
        ids = list(dict.fromkeys((self.all_ids or []) + (self.res_ids or [])))
        return self.env[self.res_model].browse(ids).exists()

    def action_ask(self):
        """ Ask the approvals; when they are all approved at once, run the button. What each record needs is
        looked up again: the button runs only when all of them may run, as on the click. """
        self.ensure_one()
        if self.note_required and not (self.note or '').strip():
            raise UserError(self.env._('Write why the approval is needed.'))
        Request = self.env['approval.request']
        records = self._button_records()
        records.check_access('read')
        get_public_method(records, self.method)
        flows = self.env['approval.rule']
        asked, waiting, approved = [], [], Request
        for record in records:
            flow = flows._get_flow(record, self.method)
            if not flow:
                continue
            request = Request._open_request(record, self.method)
            if request.state == 'approved':
                approved |= request
                continue
            if request:
                waiting.append((record, request))
                continue
            # each request keeps its own copy of the files
            files = self.attachment_ids if not asked else self.env['ir.attachment'].union(
                *[attachment.copy() for attachment in self.attachment_ids])
            asked.append((record, Request._request(record, flow, method=self.method,
                                                   button_name=flow.button_id.name, note=self.note,
                                                   attachments=files.sudo())))
        blocked = waiting + [(record, request) for record, request in asked if request.state != 'approved']
        if blocked:
            return Request._notify_blocked(blocked, {request for _record, request in asked})
        # approved at once, e.g. by a requester approving every step: the button runs now, for all the records
        Request._consume(approved | Request.browse([request.id for _record, request in asked]))
        try:
            result = getattr(records, self.method)()
        finally:
            Request._restore_lock()
        return result if isinstance(result, dict) else {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard in wizards:
            wizard.attachment_ids.sudo().write({'res_model': self._name, 'res_id': wizard.id})
        return wizards

    def write(self, vals):
        result = super().write(vals)
        if 'attachment_ids' in vals:
            self.attachment_ids.sudo().write({'res_model': self._name, 'res_id': self.id})
        return result
