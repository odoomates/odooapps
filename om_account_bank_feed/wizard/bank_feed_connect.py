import ipaddress
from urllib.parse import urlsplit

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.bank_feed_account import _default_sync_start_date


def is_public_https(url):
    """ :return: whether ``url`` is an https address the internet can reach: not http, not localhost, not a
    private or local IP address """
    parts = urlsplit(url or '')
    host = (parts.hostname or '').lower()
    if parts.scheme != 'https' or not host or host == 'localhost' or host.endswith(('.localhost', '.local')):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return '.' in host
    return address.is_global


class BankFeedConnectWizard(models.TransientModel):
    """ Connect a bank, one task a page: the provider, the steps of the provider (its account, its keys), the
    first date to fetch and the consent at the bank, then, back from the bank, the accounts linked to the
    journals. """
    _name = 'bank.feed.connect.wizard'
    _description = 'Connect a Bank Feed'

    step = fields.Selection(selection='_get_step_selection', default='start', required=True)
    journal_id = fields.Many2one(
        'account.journal', string='Journal',
        domain="[('type', 'in', ('bank', 'credit')), ('company_id', '=', company_id)]",
        help="The bank or card journal receiving the transactions. Leave it empty to link the accounts of the bank "
             "to their journals after the consent.")
    company_id = fields.Many2one(
        'res.company', string='Company', compute='_compute_company_id', store=True, readonly=False, required=True,
        default=lambda self: self.env.company)
    mode = fields.Selection([
        ('new', 'Connect a new bank'),
        ('existing', 'Use an account of a connected bank'),
    ], string='Connection', required=True, default='new')
    provider = fields.Selection(selection='_get_provider_selection', string='Provider')
    name = fields.Char(string='Name', compute='_compute_name', store=True, readonly=False)
    sync_start_date = fields.Date(
        string='Sync From', required=True, default=_default_sync_start_date,
        help="The first sync imports the transactions from this date.")
    feed_account_id = fields.Many2one(
        'bank.feed.account', string='Bank Account',
        domain="[('company_id', '=', company_id), ('journal_id', '=', False), "
               "('connection_id.state', 'in', ('connected', 'expiring'))]")
    has_providers = fields.Boolean(compute='_compute_has_providers')
    has_free_accounts = fields.Boolean(compute='_compute_has_free_accounts')
    connection_id = fields.Many2one('bank.feed.connection', string='Bank Feed', readonly=True)
    account_ids = fields.One2many(related='connection_id.account_ids', readonly=False, string='Bank Accounts')
    progress = fields.Html(compute='_compute_progress', sanitize=False)
    base_url = fields.Char(string='Address of this Odoo', compute='_compute_base_url')
    base_url_public = fields.Boolean(compute='_compute_base_url')
    return_url = fields.Char(string='Return Address', compute='_compute_base_url',
                             help="Where the provider sends the user back after the consent at the bank. Odoo adds "
                                  "the connection and a single use token to it.")

    # -------------------------------------------------------------------------
    # Steps: a provider module adds its own between the start and the sync
    # -------------------------------------------------------------------------

    @api.model
    def _get_step_selection(self):
        provider = self.env._('Provider')
        sync = self.env._('Sync From')
        accounts = self.env._('Accounts')
        return [('start', provider), ('sync', sync), ('accounts', accounts)]

    def _provider_steps(self):
        """ :return: the steps of the provider of the wizard, between the start and the sync """
        return []

    def _steps(self):
        self.ensure_one()
        if self.mode == 'existing' and self.step == 'start':
            return ['start']
        return ['start', *self._provider_steps(), 'sync', 'accounts']

    @api.model
    def _get_provider_selection(self):
        return self.env['bank.feed.connection']._fields['provider'].selection

    def _compute_has_providers(self):
        for wizard in self:
            wizard.has_providers = bool(self._get_provider_selection())

    @api.depends('company_id')
    def _compute_has_free_accounts(self):
        for wizard in self:
            wizard.has_free_accounts = bool(self.env['bank.feed.account'].search_count([
                ('company_id', '=', wizard.company_id.id), ('journal_id', '=', False),
                ('connection_id.state', 'in', ('connected', 'expiring')),
            ], limit=1))

    @api.depends('journal_id')
    def _compute_company_id(self):
        for wizard in self:
            if wizard.journal_id:
                wizard.company_id = wizard.journal_id.company_id
            elif not wizard.company_id:
                wizard.company_id = self.env.company

    @api.model
    def default_get(self, fields):
        values = super().default_get(fields)
        selection = self._get_provider_selection()
        if 'provider' in fields and len(selection) == 1 and not values.get('provider'):
            values['provider'] = selection[0][0]
        return values

    @api.depends('journal_id')
    def _compute_name(self):
        for wizard in self:
            wizard.name = wizard.journal_id.name or wizard.name

    @api.depends('step', 'mode', 'provider')
    def _compute_progress(self):
        labels = dict(self._fields['step']._description_selection(self.env))
        for wizard in self:
            steps = wizard._steps()
            current = steps.index(wizard.step) if wizard.step in steps else 0
            items = []
            for index, step in enumerate(steps):
                state = 'done' if index < current else 'current' if index == current else 'todo'
                items.append(Markup(
                    '<li class="o_bank_feed_stepper_%s"><span class="o_bank_feed_stepper_dot">%s</span>'
                    '<span class="o_bank_feed_stepper_label">%s</span></li>') % (
                    state, '✓' if state == 'done' else index + 1, labels.get(step, step)))
            wizard.progress = Markup('<ol class="o_bank_feed_stepper">%s</ol>') % Markup().join(items)

    @api.depends('company_id')
    def _compute_base_url(self):
        for wizard in self:
            base_url = (wizard.company_id or self.env.company).get_base_url().rstrip('/')
            wizard.base_url = base_url
            wizard.base_url_public = is_public_https(base_url)
            wizard.return_url = f'{base_url}/bank_feed/callback/<connection>/<token>'

    # -------------------------------------------------------------------------
    # Navigation
    # -------------------------------------------------------------------------

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Connect a Bank'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'dialog_size': 'extra-large'},
        }

    def _check_step(self):
        """ Check the values of the current step before the next one; a provider adds its own checks """
        self.ensure_one()
        if self.step == 'start':
            if self.journal_id and self.journal_id.bank_feed_account_ids:
                raise UserError(self.env._('The journal %s already has a bank feed.', self.journal_id.display_name))
            if not self.provider:
                raise UserError(self.env._('Install a bank feed provider module first, then choose it here.'))

    def action_next(self):
        self.ensure_one()
        self.env['bank.feed.connection']._check_manager()
        self._check_step()
        steps = self._steps()
        index = steps.index(self.step) if self.step in steps else 0
        self.step = steps[min(index + 1, len(steps) - 1)]
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        steps = self._steps()
        index = steps.index(self.step) if self.step in steps else 0
        self.step = steps[max(index - 1, 0)]
        return self._reopen()

    # -------------------------------------------------------------------------
    # Connect
    # -------------------------------------------------------------------------

    def action_connect(self):
        self.ensure_one()
        self.env['bank.feed.connection']._check_manager()
        journal = self.journal_id
        if journal.bank_feed_account_ids:
            raise UserError(self.env._('The journal %s already has a bank feed.', journal.display_name))
        if self.mode == 'existing':
            if not journal:
                raise UserError(self.env._('Choose the journal of the bank account.'))
            if not self.feed_account_id:
                raise UserError(self.env._('Choose the bank account of the journal.'))
            self.feed_account_id.write({'journal_id': journal.id, 'sync_start_date': self.sync_start_date})
            journal.bank_statements_source = 'bank_feed'
            return journal.action_bank_feed_open()
        if not self.provider:
            raise UserError(self.env._('Install a bank feed provider module first, then choose it here.'))
        connection = self.env['bank.feed.connection'].create({
            'name': self.name or journal.name or self.env._('Bank'),
            'provider': self.provider,
            'company_id': self.company_id.id,
            'pending_journal_id': journal.id,
            'sync_start_date': self.sync_start_date,
        })
        self.connection_id = connection
        if journal:
            journal.bank_statements_source = 'bank_feed'
        return connection.action_connect()

    def action_finish(self):
        """ The accounts are linked: open the connection """
        self.ensure_one()
        connection = self.connection_id
        connection._check_manager()
        for journal in connection.account_ids.journal_id:
            if journal.bank_statements_source == 'undefined':
                journal.bank_statements_source = 'bank_feed'
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'bank.feed.connection',
            'res_id': connection.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_finish_sync(self):
        """ The accounts are linked: fetch the transactions now """
        self.ensure_one()
        self.action_finish()
        return self.connection_id.action_sync()
