from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class OmL10nUkMtdObligation(models.Model):
    """A VAT obligation of a company as HMRC lists it: the period, its key, the due date and whether a return
    was received."""
    _name = 'om.l10n.uk.mtd.obligation'
    _description = 'HMRC VAT Obligation'
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _key_uniq = models.Constraint('UNIQUE(company_id, period_key)', "An obligation is listed once per company.")

    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='cascade')
    period_key = fields.Char(string='Period Key', required=True, readonly=True)
    date_from = fields.Date(string='Period Start', required=True, readonly=True)
    date_to = fields.Date(string='Period End', required=True, readonly=True)
    due_date = fields.Date(string='Due Date', readonly=True)
    status = fields.Selection([('O', 'Open'), ('F', 'Fulfilled')], string='Status', readonly=True)
    received_date = fields.Date(string='Received On', readonly=True)
    vat_return_id = fields.Many2one('om.l10n.uk.vat.return', string='VAT Return', compute='_compute_vat_return_id')

    @api.depends('company_id', 'period_key', 'date_from')
    def _compute_vat_return_id(self):
        Return = self.env['om.l10n.uk.vat.return']
        for obligation in self:
            obligation.vat_return_id = Return.search([
                ('company_id', '=', obligation.company_id.id), '|', ('period_key', '=', obligation.period_key),
                ('date_from', '=', obligation.date_from)], limit=1)

    @api.model
    def _mtd_sync(self, connection, client_info, server_info):
        """The obligations of the last twelve months and the open ones, from HMRC (the API takes at most 366
        days)."""
        company = connection.company_id
        vrn = connection._mtd_vrn(company)
        today = fields.Date.context_today(self)
        _status, payload = connection._mtd_call(
            'GET', '/organisations/vat/%s/obligations' % vrn, client_info, server_info,
            params={'from': fields.Date.to_string(today - relativedelta(days=365)),
                    'to': fields.Date.to_string(today)})
        records = self.browse()
        for item in payload.get('obligations') or []:
            values = {
                'company_id': company.id, 'period_key': item['periodKey'], 'date_from': item['start'],
                'date_to': item['end'], 'due_date': item.get('due') or False, 'status': item.get('status') or False,
                'received_date': item.get('received') or False,
            }
            existing = self.search([('company_id', '=', company.id), ('period_key', '=', item['periodKey'])])
            if existing:
                existing.write(values)
                records |= existing
            else:
                records |= self.create(values)
        return records

    def action_create_return(self):
        """The VAT return of the obligation (created when missing), with its dates and period key."""
        self.ensure_one()
        months = (self.date_to.year - self.date_from.year) * 12 + self.date_to.month - self.date_from.month + 1
        vat_return = self.vat_return_id or self.env['om.l10n.uk.vat.return'].create({
            'company_id': self.company_id.id, 'date_from': self.date_from, 'period_key': self.period_key,
            'period_type': 'monthly' if months == 1 else ('yearly' if months == 12 else 'quarterly')})
        if not vat_return.period_key and vat_return.state == 'draft':
            vat_return.period_key = self.period_key
        return {'type': 'ir.actions.act_window', 'res_model': 'om.l10n.uk.vat.return', 'res_id': vat_return.id,
                'view_mode': 'form'}

    def action_retrieve_from_hmrc(self):
        """Retrieve the obligations of the current company from HMRC (through the page that collects the browser
        data of the fraud prevention headers)."""
        connection = self.env['om.l10n.uk.mtd.connection']._mtd_for_company(self.env.company)
        return connection._mtd_browser_action('obligations')
