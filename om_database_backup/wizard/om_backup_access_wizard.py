import time

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.backup_common import check_protected, master_password_required, sign_token


class OmBackupAccessWizard(models.TransientModel):
    """Asks for a password (the master password, or the user's own password when the setting
    allows it) before an action that hands out a backup or changes where the backups go."""
    _name = 'om.backup.access.wizard'
    _description = 'Backups: confirm with a password'

    action = fields.Selection([
        ('download', 'Download a backup'),
        ('google_connect', 'Connect Google Drive'),
        ('clear_host_key', 'Forget the SFTP host key'),
        ('cloud_connect', 'Connect the storage account'),
        ('restore_test', 'Run the restore test'),
        ('agent_token', 'Make a token for the pull agent'),
    ], required=True)
    history_id = fields.Many2one('om.backup.history', ondelete='cascade')
    destination_id = fields.Many2one('om.backup.destination', ondelete='cascade')
    config_id = fields.Many2one('om.backup.config', ondelete='cascade')
    agent_id = fields.Many2one('om.backup.agent', ondelete='cascade')
    password = fields.Char(compute='_compute_password', inverse='_inverse_password',
                           store=False)
    confirmed = fields.Boolean(readonly=True)
    explanation = fields.Text(compute='_compute_explanation')

    def _compute_explanation(self):
        texts = {
            'download': self.env._(
                "The backup holds the whole database (all users, passwords hashes, documents)."),
            'google_connect': self.env._(
                "Connecting a Google account decides where the backups go. You are then sent to Google to "
                "sign in."),
            'clear_host_key': self.env._(
                "Only forget the stored host key when the SFTP server was really reinstalled: the next connection "
                "test stores the new one."),
            'cloud_connect': self.env._(
                "Connecting an account decides where the backups go. You are then sent to the provider to sign in."),
            'restore_test': self.env._(
                "The latest backups are restored into scratch databases on this server, opened, then dropped. It "
                "takes about as long as a restore and needs disk space for one more copy."),
            'agent_token': self.env._(
                "The token lets the agent download every backup of its configurations. It is shown once; a "
                "previous token stops working."),
        }
        if master_password_required(self.env):
            mode = self.env._("Confirm with the master password of the server.")
        else:
            mode = self.env._("Confirm with your own password.")
        for wizard in self:
            wizard.explanation = '%s %s' % (texts.get(wizard.action, ''), mode)

    def _compute_password(self):
        self.password = False

    def _inverse_password(self):
        pass

    @api.model_create_multi
    def create(self, vals_list):
        # the password is checked here and never written to the database
        for vals in vals_list:
            password = vals.pop('password', None)
            vals.pop('confirmed', None)
            if password:
                check_protected(self.env, password)
                vals['confirmed'] = True
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        password = vals.pop('password', None)
        vals.pop('confirmed', None)
        if password:
            check_protected(self.env, password)
            vals['confirmed'] = True
        return super().write(vals)

    @api.model
    def _action(self, action, **defaults):
        context = {'default_action': action}
        context.update(('default_' + key, value) for key, value in defaults.items())
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'view_mode': 'form', 'target': 'new',
            'name': dict(self._fields['action']._description_selection(self.env)).get(action),
            'context': context,
        }

    def action_confirm(self):
        self.ensure_one()
        if not self.confirmed or self.create_uid != self.env.user or (
                fields.Datetime.now() - self.create_date).total_seconds() > 600:
            raise UserError(self.env._("Enter the password."))
        if self.action == 'download':
            history = self.history_id
            history._check_available()
            token = sign_token('download', {'h': history.id, 'u': self.env.uid, 'db': self.env.cr.dbname,
                                            'exp': int(time.time()) + 300})
            return {'type': 'ir.actions.act_url', 'target': 'self',
                    'url': '/om_database_backup/download/%s?token=%s' % (history.id, token)}
        if self.action == 'restore_test':
            self.config_id._request_restore_test()
            self.config_id.message_post(body=self.env._("Restore test started by %s.", self.env.user.name))
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'info', 'title': self.env._("Restore test started"),
                           'message': self.env._("It runs in the background; the history shows the result on each "
                                                 "backup tested."),
                           'next': {'type': 'ir.actions.act_window_close'}},
            }
        if self.action == 'agent_token':
            agent = self.agent_id
            if not agent:
                raise UserError(self.env._("No agent."))
            return agent._show_token(agent._make_token())
        destination = self.destination_id
        if not destination:
            raise UserError(self.env._("No destination."))
        if self.action == 'cloud_connect':
            return {'type': 'ir.actions.act_url', 'target': 'self', 'url': destination._cloud_authorize_url()}
        if self.action == 'google_connect':
            return {'type': 'ir.actions.act_url', 'target': 'self', 'url': destination._google_authorize_url()}
        destination._om_backup_system_write({'sftp_host_key': False, 'sftp_host_key_type': False})
        destination.config_id.message_post(body=self.env._(
            "SFTP host key of %(name)s forgotten by %(user)s.", name=destination.name, user=self.env.user.name))
        return {'type': 'ir.actions.act_window_close'}
