from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..controllers.main import CALLBACK_KINDS
from ..models.res_company import SALTEDGE_CREDENTIAL_GROUPS

SALTEDGE_PAGES = {
    'product': 'https://www.saltedge.com/products/account_information',
    'partner_program': 'https://www.saltedge.com/products/account_information/partner_program',
    'docs': 'https://docs.saltedge.com/v6/',
    'callbacks': 'https://www.saltedge.com/clients/callbacks/edit',
}


class BankFeedConnectWizard(models.TransientModel):
    _inherit = 'bank.feed.connect.wizard'

    # read with the rights of the user: the keys of the companies they reach only
    saltedge_app_id = fields.Char(related='company_id.saltedge_app_id', readonly=False, related_sudo=False,
                                  groups=SALTEDGE_CREDENTIAL_GROUPS)
    saltedge_secret = fields.Char(related='company_id.saltedge_secret', readonly=False, related_sudo=False,
                                  groups=SALTEDGE_CREDENTIAL_GROUPS)
    saltedge_private_key = fields.Char(related='company_id.saltedge_private_key', readonly=False,
                                       related_sudo=False, groups=SALTEDGE_CREDENTIAL_GROUPS)
    saltedge_include_fake = fields.Boolean(related='company_id.saltedge_include_fake', readonly=False,
                                           related_sudo=False, groups=SALTEDGE_CREDENTIAL_GROUPS)
    saltedge_check = fields.Html(readonly=True, sanitize=False)
    saltedge_link_product = fields.Char(compute='_compute_saltedge_links')
    saltedge_link_partner_program = fields.Char(compute='_compute_saltedge_links')
    saltedge_link_docs = fields.Char(compute='_compute_saltedge_links')
    saltedge_link_callbacks = fields.Char(compute='_compute_saltedge_links')
    saltedge_callback_success = fields.Char(string='Success', compute='_compute_saltedge_callbacks')
    saltedge_callback_fail = fields.Char(string='Failure', compute='_compute_saltedge_callbacks')
    saltedge_callback_notify = fields.Char(string='Notify', compute='_compute_saltedge_callbacks')
    saltedge_callback_destroy = fields.Char(string='Destroy', compute='_compute_saltedge_callbacks')

    @api.model
    def _get_step_selection(self):
        selection = super()._get_step_selection()
        account = self.env._('Salt Edge Account')
        keys = self.env._('Salt Edge Keys')
        return selection[:1] + [('saltedge_account', account), ('saltedge_keys', keys)] + selection[1:]

    def _provider_steps(self):
        if self.provider == 'saltedge':
            return [*super()._provider_steps(), 'saltedge_account', 'saltedge_keys']
        return super()._provider_steps()

    def _compute_saltedge_links(self):
        for wizard in self:
            for page, url in SALTEDGE_PAGES.items():
                wizard[f'saltedge_link_{page}'] = url

    @api.depends('base_url')
    def _compute_saltedge_callbacks(self):
        for wizard in self:
            for kind in CALLBACK_KINDS:
                wizard[f'saltedge_callback_{kind}'] = f'{wizard.base_url}/bank_feed/saltedge/callback/{kind}'

    def _check_step(self):
        super()._check_step()
        if self.step == 'saltedge_keys':
            company = self.company_id.sudo()
            if not company.saltedge_app_id or not company.saltedge_secret:
                raise UserError(self.env._('Enter the App ID and the Secret of your Salt Edge application first.'))

    def _saltedge_check_html(self, success, message):
        css, mark = ('text-success', '✓') if success else ('text-danger', '✗')
        return Markup('<div class="%s"><b>%s</b> %s</div>') % (css, mark, message)

    def action_saltedge_test(self):
        """ Check the keys of the company with Salt Edge and show the answer on the page """
        self.ensure_one()
        self.env['bank.feed.connection']._check_manager()
        try:
            self.env['bank.feed.connection']._saltedge_api(self.company_id).request('GET', '/countries')
        except UserError as error:
            self.saltedge_check = self._saltedge_check_html(False, str(error))
        else:
            self.saltedge_check = self._saltedge_check_html(True, self.env._('Salt Edge accepted the keys.'))
        return self._reopen()
