from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import format_date

from odoo.addons.base_iban.models.res_partner_bank import normalize_iban
from odoo.addons.om_account_sepa import sepa

from .. import sepa_dd

# what a mandate keeps once a collection was made with it: changing it needs a new mandate
FIELDS_FIXED_AFTER_COLLECTION = ('partner_id', 'company_id', 'scheme', 'mandate_type', 'signature_date')


class SddMandate(models.Model):
    _name = 'om.sdd.mandate'
    _description = 'SEPA Direct Debit Mandate'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Mandate Reference', required=True, copy=False, default='/', tracking=True,
        help="The unique mandate reference given to the customer (RUM in France). Leave it to be numbered "
             "automatically, or type the reference of a mandate signed on paper.")
    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True, tracking=True, index=True, check_company=True,
        domain="[('parent_id', '=', False)]")
    partner_bank_id = fields.Many2one(
        'res.partner.bank', string='IBAN', required=True, tracking=True, check_company=True,
        domain="[('partner_id', '=', partner_id)]",
        help="The account of the customer the collections are taken from.")
    bank_bic = fields.Char(related='partner_bank_id.bank_bic', string='BIC')
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    signature_date = fields.Date(
        tracking=True, help="The date the customer signed the mandate.")
    scheme = fields.Selection(
        [('core', 'Core'), ('b2b', 'Business to Business (B2B)')], required=True,
        default='core', tracking=True,
        help="Core: any customer, who may ask the bank for a refund within 8 weeks.\n"
             "B2B: business customers only, no refund; the customer must also register the mandate at the bank.")
    mandate_type = fields.Selection(
        [('recurrent', 'Recurrent'), ('oneoff', 'One-off')], string='Type of Payment', required=True,
        default='recurrent', tracking=True,
        help="A one-off mandate allows a single collection and is closed after it.")
    state = fields.Selection(
        [('draft', 'Draft'), ('active', 'Active'), ('revoked', 'Revoked'), ('closed', 'Closed')],
        required=True, default='draft', copy=False, tracking=True, index=True,
        help="Draft: waiting for the signature of the customer.\n"
             "Active: collections may be sent.\n"
             "Revoked: the customer or the bank withdrew the mandate.\n"
             "Closed: the mandate is finished (last collection made, or closed by you).")
    prenotification_days = fields.Integer(
        string='Pre-notification Days', default=lambda self: self.env.company.om_sdd_prenotification_days,
        help="How many days before each collection the customer is told; 14 unless a shorter period is agreed "
             "with the customer.")
    final_collection = fields.Boolean(
        string='Next Collection Is the Last', tracking=True,
        help="The next collection is sent as the final one (FNAL) and the mandate is closed after it.")
    closed_by_collection = fields.Boolean(copy=False, readonly=True)
    payment_ids = fields.One2many('account.payment', 'om_sdd_mandate_id', string='Collections')
    payment_count = fields.Integer(compute='_compute_payment_count')
    last_collection_date = fields.Date(
        string='Last Collection', compute='_compute_last_collection_date', store=True,
        help="The collection date of the last collection sent to the bank and not returned.")
    expiry_date = fields.Date(
        string='Valid Until', compute='_compute_expiry_date', store=True,
        help="A mandate without collection for 36 months expires: from the last collection, or from the signature "
             "when it was never used.")
    is_expired = fields.Boolean(string='Expired', compute='_compute_is_expired', search='_search_is_expired')
    note = fields.Text(string='Notes')
    creditor_identifier = fields.Char(compute='_compute_creditor_identifier')

    _name_company_uniq = models.Constraint(
        'unique(name, company_id)', 'The mandate reference must be unique in the company.')

    @api.depends('company_id.om_sdd_creditor_identifier')
    def _compute_creditor_identifier(self):
        for mandate in self:
            identifier = mandate.company_id.om_sdd_creditor_identifier
            if not identifier:
                journals = self.env['account.journal'].search([
                    ('company_id', '=', mandate.company_id.id), ('type', '=', 'bank'),
                    ('om_sdd_creditor_identifier', '!=', False)], limit=1)
                identifier = journals.om_sdd_creditor_identifier
            mandate.creditor_identifier = sepa_dd.normalize_creditor_identifier(identifier) or False

    @api.depends('payment_ids')
    def _compute_payment_count(self):
        for mandate in self:
            mandate.payment_count = len(mandate.payment_ids)

    @api.depends('payment_ids.is_sent', 'payment_ids.state', 'payment_ids.date', 'payment_ids.om_sdd_sequence_type')
    def _compute_last_collection_date(self):
        for mandate in self:
            dates = mandate._om_collections().mapped('date')
            mandate.last_collection_date = max(dates) if dates else False

    @api.depends('last_collection_date', 'signature_date')
    def _compute_expiry_date(self):
        for mandate in self:
            start = mandate.last_collection_date or mandate.signature_date
            mandate.expiry_date = start + relativedelta(months=sepa_dd.MANDATE_VALIDITY_MONTHS) if start else False

    def _compute_is_expired(self):
        today = fields.Date.context_today(self)
        for mandate in self:
            mandate.is_expired = bool(mandate.expiry_date and mandate.expiry_date < today)

    def _search_is_expired(self, operator, value):
        if operator in ('in', 'not in'):
            positive = (operator == 'in') == (True in value)
        elif operator in ('=', '!='):
            positive = (operator == '=') == bool(value)
        else:
            return NotImplemented
        expired = Domain('expiry_date', '<', fields.Date.context_today(self))
        return expired if positive else ~expired

    @api.constrains('name')
    def _check_name(self):
        for mandate in self:
            if mandate.name == '/':
                continue
            if len(mandate.name) > sepa.ID_LENGTH or sepa.identifier(mandate.name) != mandate.name:
                raise ValidationError(self.env._(
                    "The mandate reference %s may only hold up to 35 letters, digits and the characters / - ? : ( ) "
                    ". , ' + without spaces, and may not start or end with / nor contain //.", mandate.name))

    @api.constrains('prenotification_days')
    def _check_prenotification_days(self):
        if any(mandate.prenotification_days < 0 for mandate in self):
            raise ValidationError(self.env._('The pre-notification days cannot be negative.'))

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_bank_id.partner_id != self.partner_id:
            self.partner_bank_id = self.partner_id.bank_ids[:1]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('om.sdd.mandate') or '/'
        return super().create(vals_list)

    def write(self, vals):
        fixed = [fname for fname in FIELDS_FIXED_AFTER_COLLECTION if fname in vals]
        if fixed:
            for mandate in self.filtered('payment_ids'):
                if mandate._om_collections() and any(
                        mandate._fields[fname].convert_to_cache(vals[fname], mandate)
                        != mandate._fields[fname].convert_to_cache(mandate[fname], mandate) for fname in fixed):
                    raise UserError(self.env._(
                        'The mandate %s was already used for a collection: the customer, company, scheme, type and '
                        'signature date cannot change. Close it and sign a new mandate instead.', mandate.name))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(mandate.state != 'draft' or mandate.payment_ids for mandate in self):
            raise UserError(self.env._('Only a draft mandate without collections can be deleted; revoke or '
                                       'close it instead.'))

    # -------------------------------------------------------------------------
    # Collections
    # -------------------------------------------------------------------------

    def _om_collections(self, exclude=None):
        """ The collections sent to the bank with the mandate and not returned, cancelled or rejected. """
        self.ensure_one()
        payments = self.payment_ids.filtered(
            lambda payment: payment.is_sent and payment.om_sdd_sequence_type
            and payment.state not in ('canceled', 'rejected'))
        return payments - exclude if exclude else payments

    def _om_last_collection(self, exclude=None):
        return self._om_collections(exclude).sorted(lambda payment: (payment.date, payment.id))[-1:]

    def _om_iban(self):
        return normalize_iban(self.partner_bank_id.acc_number or '').upper()

    def _om_masked_iban(self):
        iban = self._om_iban()
        return '%s %s %s' % (iban[:4], '*' * 4, iban[-4:]) if iban else False

    def _om_bic(self):
        return (self.partner_bank_id.bank_bic or '').replace(' ', '').upper()

    def _om_is_usable(self, collection_date):
        """ :return: the reason the mandate cannot be used for a collection on that date, or False """
        self.ensure_one()
        if self.state != 'active':
            return self.env._('the mandate %(mandate)s is %(state)s', mandate=self.name,
                              state=dict(self._fields['state']._description_selection(self.env))[self.state])
        if self.expiry_date and self.expiry_date < collection_date:
            return self.env._('the mandate %(mandate)s expired on %(date)s (no collection for 36 months)',
                              mandate=self.name, date=format_date(self.env, self.expiry_date))
        if not self.signature_date or self.signature_date > collection_date:
            return self.env._('the mandate %s is not signed before the collection date', self.name)
        return False

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_activate(self):
        for mandate in self:
            if mandate.state != 'draft':
                raise UserError(self.env._('Only a draft mandate can be activated.'))
            if not mandate.signature_date:
                raise UserError(self.env._('Set the date the customer signed the mandate %s first.', mandate.name))
            if mandate.signature_date > fields.Date.context_today(mandate):
                raise UserError(self.env._('The signature date of the mandate %s is in the future.', mandate.name))
            problem = mandate._om_bank_problem()
            if problem:
                raise UserError(self.env._('Mandate %(mandate)s: %(problem)s.', mandate=mandate.name, problem=problem))
            if mandate.scheme == 'b2b' and not mandate.partner_id.commercial_partner_id.is_company:
                raise UserError(self.env._('B2B mandates are for business customers only: set %s as a company.',
                                           mandate.partner_id.display_name))
        self.write({'state': 'active', 'closed_by_collection': False})
        return True

    def _om_bank_problem(self):
        self.ensure_one()
        if not self.partner_bank_id:
            return self.env._('the IBAN of the customer is missing')
        iban, error = self.env['account.batch.payment']._om_sepa_iban(self.partner_bank_id)
        if error:
            return error
        bic = self._om_bic()
        if bic and not sepa.is_valid_bic(bic):
            return self.env._('the BIC %s is not valid', bic)
        return False

    def action_revoke(self):
        if any(mandate.state not in ('draft', 'active') for mandate in self):
            raise UserError(self.env._('Only a draft or active mandate can be revoked.'))
        self.write({'state': 'revoked', 'closed_by_collection': False})
        return True

    def action_close(self):
        if any(mandate.state != 'active' for mandate in self):
            raise UserError(self.env._('Only an active mandate can be closed.'))
        self.write({'state': 'closed', 'closed_by_collection': False})
        return True

    def action_print(self):
        return self.env.ref('om_account_sepa_direct_debit.action_report_sdd_mandate').report_action(self)

    def action_open_payments(self):
        self.ensure_one()
        return self.payment_ids._get_records_action(name=self.env._('Collections of %s', self.name),
                                                    context={'create': False})
