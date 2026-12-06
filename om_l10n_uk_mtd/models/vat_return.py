import json

from markupsafe import Markup

from odoo import fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_l10n_uk_vat.models.vat_return import POUND_BOXES

_lt = LazyTranslate(__name__)

# HMRC VAT (MTD) API 1.0: body of a VAT return, box -> field
API_FIELDS = {
    '1': 'vatDueSales', '2': 'vatDueAcquisitions', '3': 'totalVatDue', '4': 'vatReclaimedCurrPeriod',
    '5': 'netVatDue', '6': 'totalValueSalesExVAT', '7': 'totalValuePurchasesExVAT',
    '8': 'totalValueGoodsSuppliedExVAT', '9': 'totalAcquisitionsExVAT',
}
# the legal declaration of the HMRC MTD VAT end-to-end service guide
DECLARATION = _lt("When you submit this VAT information you are making a legal declaration that the information "
                  "is true and complete. A false declaration can result in prosecution.")


class OmL10nUkVatReturn(models.Model):
    _inherit = 'om.l10n.uk.vat.return'

    mtd_submitted = fields.Boolean(string='Submitted through MTD', readonly=True, copy=False)
    mtd_processing_date = fields.Datetime(string='HMRC Processing Date', readonly=True, copy=False)
    mtd_charge_ref = fields.Char(string='Charge Reference', readonly=True, copy=False)
    mtd_payment_indicator = fields.Char(string='Payment Indicator', readonly=True, copy=False)
    mtd_declaration_user_id = fields.Many2one('res.users', string='Declared By', readonly=True, copy=False)
    mtd_declaration_date = fields.Datetime(string='Declared On', readonly=True, copy=False)

    def _mtd_body(self):
        """The VAT return as the HMRC API takes it: boxes 1 to 5 in pounds and pence, 6 to 9 in whole pounds,
        box 5 positive."""
        self.ensure_one()
        boxes = self._uk_boxes()
        body = {'periodKey': self.period_key}
        for box, name in API_FIELDS.items():
            amount = abs(boxes[box]) if box == '5' else boxes[box]
            body[name] = int(amount) if box in POUND_BOXES else round(amount, 2)
        body['finalised'] = True
        return body

    def _mtd_check_manager(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._("Only accounting administrators can submit a VAT return to HMRC."))

    def _mtd_check_ready(self):
        """What filing asks of a return (computed, no check to fix, the books unchanged since), plus the period key
        and the declaration HMRC needs."""
        self.ensure_one()
        self._mtd_check_manager()
        if self.state != 'draft':
            raise UserError(self.env._("%(name)s is filed already.", name=self.name))
        if not self.compute_date:
            raise UserError(self.env._("Compute %(name)s before submitting it.", name=self.name))
        if not self.period_key:
            raise UserError(self.env._(
                "%(name)s has no period key: retrieve the obligations from HMRC and create the return from its "
                "obligation, or type the period key.", name=self.name))
        if not self.mtd_declaration_date:
            raise UserError(self.env._("Accept the declaration before submitting the return."))
        self._om_run_checks()
        errors = self.check_ids.filtered(lambda check: check.severity == 'error' and not check.reviewed)
        if errors:
            raise UserError(self.env._("The return cannot be submitted:\n%(errors)s",
                                       errors='\n'.join(errors.mapped('message'))))
        boxes = self._om_differences()
        if boxes:
            raise UserError(self.env._(
                "The books changed since the return was computed (boxes %(boxes)s): compute it again before "
                "submitting.", boxes=', '.join(boxes)))

    def _mtd_submit(self, connection, client_info, server_info):
        """Submit the return to HMRC; once HMRC accepts it, the return is filed with the HMRC receipt. The Tax
        Closing of the period then locks it, as for a return filed by hand."""
        self.ensure_one()
        self._mtd_check_ready()
        vrn = connection._mtd_vrn(self.company_id)
        _status, receipt = connection._mtd_call('POST', '/organisations/vat/%s/returns' % vrn, client_info,
                                                server_info, body=self._mtd_body())
        processing = receipt.get('processingDate')
        self.with_context(**{self._om_compute_key: True}).write({
            'state': 'filed',
            'filed_on': fields.Datetime.now(),
            'filing_date': fields.Date.context_today(self),
            'reference': receipt.get('formBundleNumber') or False,
            'mtd_submitted': True,
            'mtd_processing_date': processing and fields.Datetime.to_datetime(
                processing.replace('T', ' ').rstrip('Z')[:19]) or False,
            'mtd_charge_ref': receipt.get('chargeRefNumber') or False,
            'mtd_payment_indicator': receipt.get('paymentIndicator') or False,
        })
        self.message_post(body=Markup('%s<pre>%s</pre>') % (
            self.env._("Submitted to HMRC. Receipt:"), json.dumps(receipt, indent=2)))

    def _mtd_view(self, connection, client_info, server_info):
        """The return as HMRC holds it, in the chatter."""
        self.ensure_one()
        if not self.period_key:
            raise UserError(self.env._("%(name)s has no period key.", name=self.name))
        vrn = connection._mtd_vrn(self.company_id)
        _status, payload = connection._mtd_call('GET', '/organisations/vat/%s/returns/%s' % (vrn, self.period_key),
                                                client_info, server_info)
        self.message_post(body=Markup('%s<pre>%s</pre>') % (
            self.env._("VAT return held by HMRC:"), json.dumps(payload, indent=2)))

    def action_mtd_submit(self):
        self.ensure_one()
        self._mtd_check_manager()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("Submit to HMRC"),
            'res_model': 'om.l10n.uk.mtd.submit.wizard', 'view_mode': 'form', 'target': 'new',
            'context': {'default_return_id': self.id},
        }

    def action_mtd_view(self):
        self.ensure_one()
        self._mtd_check_manager()
        connection = self.env['om.l10n.uk.mtd.connection']._mtd_for_company(self.company_id)
        return connection._mtd_browser_action('view', self.id)
