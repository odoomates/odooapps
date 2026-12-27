import base64
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_sepa_direct_debit import sepa_dd

# the order of the children of every element the module writes, from the ISO 20022 message definitions
ORDER = {
    'CstmrDrctDbtInitn': ['GrpHdr', 'PmtInf'],
    'GrpHdr': ['MsgId', 'CreDtTm', 'NbOfTxs', 'CtrlSum', 'InitgPty'],
    'InitgPty': ['Nm', 'Id'],
    'PmtInf': ['PmtInfId', 'PmtMtd', 'BtchBookg', 'NbOfTxs', 'CtrlSum', 'PmtTpInf', 'ReqdColltnDt', 'Cdtr',
               'CdtrAcct', 'CdtrAgt', 'ChrgBr', 'CdtrSchmeId', 'DrctDbtTxInf'],
    'PmtTpInf': ['SvcLvl', 'LclInstrm', 'SeqTp'],
    'DrctDbtTxInf': ['PmtId', 'InstdAmt', 'DrctDbtTx', 'DbtrAgt', 'Dbtr', 'DbtrAcct', 'RmtInf'],
    'DrctDbtTx': ['MndtRltdInf'],
    'MndtRltdInf': ['MndtId', 'DtOfSgntr', 'AmdmntInd', 'AmdmntInfDtls'],
    'AmdmntInfDtls': ['OrgnlMndtId', 'OrgnlCdtrSchmeId', 'OrgnlDbtrAcct', 'OrgnlDbtrAgt'],
    'Id': ['IBAN', 'Othr', 'PrvtId', 'OrgId'],
    'Dbtr': ['Nm', 'PstlAdr'],
    'Cdtr': ['Nm', 'PstlAdr'],
    'PstlAdr': ['StrtNm', 'PstCd', 'TwnNm', 'Ctry', 'AdrLine'],
    'FinInstnId': ['BIC', 'BICFI', 'Othr'],
    'Othr': ['Id', 'SchmeNm'],
    'RmtInf': ['Ustrd', 'Strd'],
}
REQUIRED = {
    'GrpHdr': ['MsgId', 'CreDtTm', 'NbOfTxs', 'CtrlSum', 'InitgPty'],
    'PmtInf': ['PmtInfId', 'PmtMtd', 'NbOfTxs', 'CtrlSum', 'PmtTpInf', 'ReqdColltnDt', 'Cdtr', 'CdtrAcct',
               'CdtrAgt', 'CdtrSchmeId', 'DrctDbtTxInf'],
    'PmtTpInf': ['SvcLvl', 'LclInstrm', 'SeqTp'],
    'DrctDbtTxInf': ['PmtId', 'InstdAmt', 'DrctDbtTx', 'DbtrAgt', 'Dbtr', 'DbtrAcct'],
    'MndtRltdInf': ['MndtId', 'DtOfSgntr', 'AmdmntInd'],
}
LATIN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/-?:().,'+ ")
ICS_FR = 'FR72ZZZ123456'


@tagged('post_install', '-at_install')
class TestSepaDirectDebit(AccountTestInvoicingCommon):
    country_code = 'FR'
    chart_template = 'generic_coa'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({
            'name': 'Atelier Bérénice & Cie', 'street': "12 rue de l'Église", 'zip': '69002', 'city': 'Lyon',
            'email': 'compta@atelier.example.com', 'om_sdd_creditor_identifier': ICS_FR,
        })
        cls.bank = cls.company_data['default_journal_bank']
        cls.bank.bank_account_id = cls.env['res.partner.bank'].create({
            'acc_number': 'FR14 2004 1010 0505 0001 3M02 606',
            'partner_id': cls.company.partner_id.id,
            'bank_id': cls._bank('PSSTFRPPLYO').id,
        })
        cls.sdd_method = cls.env.ref('om_account_sepa_direct_debit.account_payment_method_sepa_dd')
        if not cls.bank.inbound_payment_method_line_ids.filtered(lambda line: line.code == 'sepa_dd'):
            cls.bank.inbound_payment_method_line_ids = [Command.create({'payment_method_id': cls.sdd_method.id})]
        cls.sdd_line = cls.bank.inbound_payment_method_line_ids.filtered(lambda line: line.code == 'sepa_dd')
        cls.customer_fr = cls.env['res.partner'].create({
            'name': "Pâtisserie Étoile d'Orléans & Fils", 'street': "3 place Jeanne-d'Arc", 'zip': '45000',
            'city': 'Orléans', 'country_id': cls.env.ref('base.fr').id, 'vat': 'FR23334175221', 'is_company': True,
            'email': 'etoile@example.com',
        })
        cls.customer_de = cls.env['res.partner'].create({
            'name': 'Müller Straßenbau GmbH', 'street': 'Königsallee 1', 'zip': '40212', 'city': 'Düsseldorf',
            'country_id': cls.env.ref('base.de').id, 'vat': 'DE123456788', 'is_company': True,
            'email': 'mueller@example.com',
        })
        cls.bank_fr = cls._bank_account(cls.customer_fr, 'FR76 3000 6000 0112 3456 7890 189')
        cls.bank_de = cls._bank_account(cls.customer_de, 'DE89370400440532013000', bic='COBADEFFXXX')
        cls.today = fields.Date.context_today(cls.bank)
        # far enough for the pre-notification of 14 days and the D-1 rule
        cls.collection_date = sepa_dd.earliest_collection_date(cls.today + timedelta(days=14))

    @classmethod
    def _bank(cls, bic):
        return cls.env['res.bank'].create({'name': 'Bank %s' % bic, 'bic': bic})

    @classmethod
    def _bank_account(cls, partner, number, bic=None):
        return cls.env['res.partner.bank'].create({'acc_number': number, 'partner_id': partner.id,
                                                   'bank_id': cls._bank(bic).id if bic else False})

    def _mandate(self, partner, mandate_type='recurrent', activate=True, **vals):
        mandate = self.env['om.sdd.mandate'].create({
            'partner_id': partner.id, 'partner_bank_id': partner.bank_ids[:1].id, 'mandate_type': mandate_type,
            'signature_date': self.today - timedelta(days=30), **vals,
        })
        if activate:
            mandate.action_activate()
        return mandate

    def _payment(self, partner, amount, memo=None, pay_date=None):
        return self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': partner.id, 'amount': amount,
            'journal_id': self.bank.id, 'payment_method_line_id': self.sdd_line.id, 'memo': memo,
            'date': pay_date or self.collection_date,
        })

    def _batch(self, payments, prenotify=True):
        batch = self.env['account.batch.payment'].browse(payments.action_create_batch_payment()['res_id'])
        if prenotify:
            # the customers were told 14 days or more before the collection date
            payments._om_sdd_send_prenotification()
            payments.om_sdd_prenotified_date = self.today
        return batch

    def _xml(self, batch):
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        root = etree.fromstring(base64.b64decode(batch.export_file), parser)
        for node in root.iter():
            tag = etree.QName(node).localname
            children = [etree.QName(child).localname for child in node]
            if tag in ORDER:
                positions = [ORDER[tag].index(child) for child in children]
                self.assertEqual(positions, sorted(positions), 'order of %s: %s' % (tag, children))
            for child in REQUIRED.get(tag, []):
                self.assertIn(child, children, '%s needs %s' % (tag, child))
            if node.text and node.text.strip():
                self.assertFalse(set(node.text) - LATIN, 'non-Latin text in %s: %s' % (tag, node.text))
        return root

    @staticmethod
    def _find(node, path):
        ns = {'p': etree.QName(node).namespace}
        return node.findall('.//' + '/'.join('p:' + part for part in path.split('/')), ns)

    def _text(self, node, path):
        return [found.text for found in self._find(node, path)]

    def _invoice(self, partner, amount, due=None):
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': partner.id, 'invoice_date': self.today,
            'invoice_date_due': due or self.today, 'payment_reference': 'FACT-%s' % partner.id,
            'invoice_line_ids': [Command.create({'name': 'Prestation', 'price_unit': amount, 'tax_ids': []})],
        })
        invoice.action_post()
        return invoice

    # -------------------------------------------------------------------------

    def test_creditor_identifier(self):
        self.assertTrue(sepa_dd.is_valid_creditor_identifier('FR72 ZZZ 123456'))
        self.assertTrue(sepa_dd.is_valid_creditor_identifier('DE98ZZZ09999999999'))
        self.assertFalse(sepa_dd.is_valid_creditor_identifier('FR73ZZZ123456'))
        self.assertFalse(sepa_dd.is_valid_creditor_identifier('FR72ZZZ1234567'))
        with self.assertRaises(ValidationError):
            self.company.om_sdd_creditor_identifier = 'FR00ZZZ123456'

    def test_collection_date_calendar(self):
        # Friday 3 April 2026 is Good Friday, Monday 6 April Easter Monday
        self.assertFalse(sepa_dd.is_target_day(date(2026, 4, 3)))
        self.assertFalse(sepa_dd.is_target_day(date(2026, 4, 6)))
        self.assertEqual(sepa_dd.earliest_collection_date(date(2026, 4, 2)), date(2026, 4, 7))
        self.assertEqual(sepa_dd.earliest_collection_date(date(2026, 12, 24)), date(2026, 12, 28))
        self.assertEqual(sepa_dd.earliest_collection_date(date(2026, 12, 5)), date(2026, 12, 8))

    def test_mandate_lifecycle(self):
        mandate = self._mandate(self.customer_fr, activate=False, signature_date=False)
        self.assertEqual(mandate.state, 'draft')
        self.assertTrue(mandate.name.startswith('SDD-'))
        with self.assertRaisesRegex(UserError, 'signed'):
            mandate.action_activate()
        mandate.signature_date = self.today - relativedelta(months=2)
        mandate.action_activate()
        self.assertEqual(mandate.state, 'active')
        self.assertEqual(mandate.expiry_date, mandate.signature_date + relativedelta(months=36))
        self.assertFalse(mandate.is_expired)
        with self.assertRaises(UserError):
            mandate.unlink()
        with self.assertRaises(ValidationError):
            mandate.name = 'RUM WITH SPACES'
        mandate.action_close()
        self.assertEqual(mandate.state, 'closed')
        other = self._mandate(self.customer_de)
        other.action_revoke()
        self.assertEqual(other.state, 'revoked')
        with self.assertRaises(UserError):
            other.action_activate()
        draft = self._mandate(self.customer_de, activate=False)
        draft.unlink()
        # B2B: business customers only
        consumer = self.env['res.partner'].create({'name': 'Jeanne Martin'})
        self._bank_account(consumer, 'FR7630006000011234567890189')
        b2b = self._mandate(consumer, activate=False, scheme='b2b')
        with self.assertRaisesRegex(UserError, 'as a company'):
            b2b.action_activate()
        self.assertTrue(self._mandate(self.customer_de, scheme='b2b').state == 'active')
        self.assertEqual(self.customer_fr.om_sdd_mandate_count, 1)
        self.assertEqual(self.customer_de.om_sdd_mandate_count, 2)

    def test_mandate_pdf(self):
        mandate = self._mandate(self.customer_fr, activate=False)
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_account_sepa_direct_debit.action_report_sdd_mandate', mandate.ids)[0].decode()
        self.assertIn(mandate.name, html)
        self.assertIn(ICS_FR, html)
        self.assertIn('8 weeks', html)

    def test_file_first_recurrent_oneoff(self):
        self.bank.om_sdd_use_frst = True
        recurrent_fr = self._mandate(self.customer_fr)
        oneoff_de = self._mandate(self.customer_de, mandate_type='oneoff')
        payments = self._payment(self.customer_fr, 120.5, memo='FACT 2026/001 Pâtisserie') \
            | self._payment(self.customer_de, 980.0, memo='RE-88231 Straße')
        self.assertEqual(payments.om_sdd_mandate_id, recurrent_fr | oneoff_de)
        batch = self._batch(payments)
        batch.action_validate_batch()
        self.assertEqual(batch.state, 'sent')
        root = self._xml(batch)
        self.assertEqual(etree.QName(root).namespace, 'urn:iso:std:iso:20022:tech:xsd:pain.008.001.02')
        self.assertEqual(self._text(root, 'GrpHdr/NbOfTxs'), ['2'])
        self.assertEqual(self._text(root, 'GrpHdr/CtrlSum'), ['1100.50'])
        self.assertEqual(self._text(root, 'GrpHdr/InitgPty/Nm'), ['Atelier Berenice + Cie'])
        self.assertEqual(sorted(self._text(root, 'PmtInf/PmtTpInf/SeqTp')), ['FRST', 'OOFF'])
        self.assertEqual(self._text(root, 'PmtInf/PmtMtd'), ['DD', 'DD'])
        self.assertEqual(set(self._text(root, 'PmtInf/PmtTpInf/LclInstrm/Cd')), {'CORE'})
        self.assertEqual(set(self._text(root, 'PmtInf/ReqdColltnDt')), {str(self.collection_date)})
        self.assertEqual(set(self._text(root, 'CdtrSchmeId/Id/PrvtId/Othr/Id')), {ICS_FR})
        self.assertEqual(set(self._text(root, 'CdtrSchmeId/Id/PrvtId/Othr/SchmeNm/Prtry')), {'SEPA'})
        self.assertEqual(set(self._text(root, 'CdtrAcct/Id/IBAN')), {'FR1420041010050500013M02606'})
        self.assertEqual(sorted(self._text(root, 'DbtrAcct/Id/IBAN')),
                         ['DE89370400440532013000', 'FR7630006000011234567890189'])
        self.assertEqual(sorted(self._text(root, 'Dbtr/Nm')),
                         ["Muller Strassenbau GmbH", "Patisserie Etoile d'Orleans + Fils"])
        self.assertEqual(sorted(self._text(root, 'MndtRltdInf/MndtId')), sorted([recurrent_fr.name, oneoff_de.name]))
        self.assertEqual(set(self._text(root, 'MndtRltdInf/AmdmntInd')), {'false'})
        # a debtor bank without BIC within the EEA
        self.assertIn('NOTPROVIDED', self._text(root, 'DbtrAgt/FinInstnId/Othr/Id'))
        self.assertIn('COBADEFFXXX', self._text(root, 'DbtrAgt/FinInstnId/BIC'))
        self.assertIn('RE-88231 Strasse', self._text(root, 'RmtInf/Ustrd'))
        self.assertEqual(sorted(self._text(root, 'DrctDbtTxInf/PmtId/EndToEndId')),
                         sorted(payments.mapped('om_sepa_end_to_end_id')))
        # the one-off mandate is closed, the recurrent one goes on with RCUR
        self.assertEqual(oneoff_de.state, 'closed')
        self.assertEqual(recurrent_fr.last_collection_date, self.collection_date)
        second = self._payment(self.customer_fr, 75.0, pay_date=self.collection_date + timedelta(days=30))
        batch2 = self._batch(second)
        batch2.action_validate_batch()
        self.assertEqual(self._text(self._xml(batch2), 'PmtInf/PmtTpInf/SeqTp'), ['RCUR'])
        # the final collection closes the mandate
        recurrent_fr.final_collection = True
        last = self._payment(self.customer_fr, 50.0, pay_date=self.collection_date + timedelta(days=60))
        batch3 = self._batch(last)
        batch3.action_validate_batch()
        self.assertEqual(self._text(self._xml(batch3), 'PmtInf/PmtTpInf/SeqTp'), ['FNAL'])
        self.assertEqual(recurrent_fr.state, 'closed')
        # back to draft: the mandate is open again
        batch3.action_draft()
        self.assertEqual(recurrent_fr.state, 'active')
        self.assertFalse(last.om_sdd_sequence_type)

    def test_first_collection_rcur_by_default(self):
        self._mandate(self.customer_fr)
        batch = self._batch(self._payment(self.customer_fr, 10.0))
        batch.action_validate_batch()
        self.assertEqual(self._text(self._xml(batch), 'PmtInf/PmtTpInf/SeqTp'), ['RCUR'])

    def test_version_08_and_amendment(self):
        self.bank.om_sdd_pain_version = sepa_dd.PAIN_008_08
        mandate = self._mandate(self.customer_de)
        first = self._batch(self._payment(self.customer_de, 10.0))
        first.action_validate_batch()
        # the customer moves the account to another bank and the reference changes
        old_name = mandate.name
        mandate.partner_bank_id = self._bank_account(self.customer_de, 'DE02120300000000202051', bic='BYLADEM1001')
        mandate.name = 'NEW-REF-1'
        batch = self._batch(self._payment(self.customer_de, 20.0, pay_date=self.collection_date + timedelta(days=7)))
        batch.action_validate_batch()
        root = self._xml(batch)
        self.assertEqual(etree.QName(root).namespace, 'urn:iso:std:iso:20022:tech:xsd:pain.008.001.08')
        self.assertEqual(self._text(root, 'DbtrAgt/FinInstnId/BICFI'), ['BYLADEM1001'])
        self.assertEqual(self._text(root, 'Dbtr/PstlAdr/TwnNm'), ['Dusseldorf'])
        self.assertEqual(self._text(root, 'MndtRltdInf/AmdmntInd'), ['true'])
        self.assertEqual(self._text(root, 'AmdmntInfDtls/OrgnlMndtId'), [old_name])
        self.assertEqual(self._text(root, 'AmdmntInfDtls/OrgnlDbtrAcct/Id/Othr/Id'), ['SMNDA'])
        # the next collection carries no amendment
        batch2 = self._batch(self._payment(self.customer_de, 30.0, pay_date=self.collection_date + timedelta(days=14)))
        batch2.action_validate_batch()
        self.assertEqual(self._text(self._xml(batch2), 'MndtRltdInf/AmdmntInd'), ['false'])

    def test_expired_mandate_refused(self):
        mandate = self._mandate(self.customer_fr, signature_date=self.today - relativedelta(months=37))
        self.assertTrue(mandate.is_expired)
        self.assertIn(mandate, self.env['om.sdd.mandate'].search([('is_expired', '=', True)]))
        batch = self._batch(self._payment(self.customer_fr, 10.0))
        with self.assertRaisesRegex(UserError, 'expired'):
            batch.action_validate_batch()
        self.assertEqual(batch.state, 'draft')
        self.assertEqual(batch.payment_ids.state, 'draft')

    def test_bad_iban_refused(self):
        bad = self._bank_account(self.customer_fr, 'FR7630006000011234567890188')
        mandate = self._mandate(self.customer_fr, activate=False, partner_bank_id=bad.id)
        with self.assertRaisesRegex(UserError, 'not a valid IBAN'):
            mandate.action_activate()
        # an active mandate whose account was changed to a wrong one
        mandate.partner_bank_id = self.bank_fr
        mandate.action_activate()
        mandate.partner_bank_id = bad
        batch = self._batch(self._payment(self.customer_fr, 10.0))
        with self.assertRaisesRegex(UserError, 'not a valid IBAN'):
            batch.action_validate_batch()

    def test_non_eur_refused(self):
        self._mandate(self.customer_fr)
        usd_bank = self.env['account.journal'].create({
            'name': 'Bank USD', 'type': 'bank', 'code': 'BUSD',
            'currency_id': self.setup_other_currency('USD', rates=[('2000-01-01', 1.2)]).id,
            'bank_account_id': self.bank.bank_account_id.copy({'acc_number': 'FR7630006000011234567890189'}).id,
        })
        usd_bank.inbound_payment_method_line_ids = [Command.create({'payment_method_id': self.sdd_method.id})]
        line = usd_bank.inbound_payment_method_line_ids.filtered(lambda line: line.code == 'sepa_dd')
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': self.customer_fr.id,
            'amount': 10.0, 'journal_id': usd_bank.id, 'payment_method_line_id': line.id,
            'date': self.collection_date,
        })
        batch = self._batch(payment)
        with self.assertRaisesRegex(UserError, 'EUR only'):
            batch.action_validate_batch()

    def test_collection_date_too_early(self):
        self.company.om_sdd_prenotification_email = False
        self._mandate(self.customer_fr)
        batch = self._batch(self._payment(self.customer_fr, 10.0, pay_date=self.today), prenotify=False)
        with self.assertRaisesRegex(UserError, 'too early'):
            batch.action_validate_batch()
        batch.payment_ids.date = sepa_dd.earliest_collection_date(self.today)
        batch.action_validate_batch()
        self.assertEqual(batch.state, 'sent')

    def test_prenotification(self):
        mandate = self._mandate(self.customer_fr)
        payment = self._payment(self.customer_fr, 99.9, memo='FACT-42')
        batch = self._batch(payment, prenotify=False)
        with self.assertRaisesRegex(UserError, 'not pre-notified'):
            batch.action_validate_batch()
        batch.action_om_sdd_send_prenotifications()
        self.assertEqual(payment.om_sdd_prenotified_date, self.today)
        message = payment.message_ids.filtered(lambda message: mandate.name in (message.body or ''))
        self.assertTrue(message)
        self.assertIn(self.customer_fr.partner_share and self.customer_fr, message.partner_ids)
        self.assertIn(ICS_FR, message.body)
        # a new amount needs a new pre-notification
        payment.amount = 100.0
        self.assertFalse(payment.om_sdd_prenotified_date)
        payment.om_sdd_prenotified_date = self.today
        # a shorter period agreed with the customer
        payment.date = sepa_dd.earliest_collection_date(self.today)
        payment.om_sdd_prenotified_date = self.today
        with self.assertRaisesRegex(UserError, 'less than 14 days'):
            batch.action_validate_batch()
        mandate.prenotification_days = 0
        batch.action_validate_batch()
        self.assertEqual(batch.state, 'sent')

    def test_collect_wizard(self):
        mandate = self._mandate(self.customer_fr)
        invoice_fr = self._invoice(self.customer_fr, 300.0)
        invoice_later = self._invoice(self.customer_fr, 50.0, due=self.collection_date + timedelta(days=40))
        invoice_de = self._invoice(self.customer_de, 200.0)  # no mandate
        # the mandate is shown on the invoice and its PDF
        self.assertEqual(invoice_fr.om_sdd_mandate_id, mandate)
        self.assertFalse(invoice_de.om_sdd_mandate_id)
        # the PDF line only when the company setting is on (off by default)
        self.assertFalse(self.company.om_sdd_invoice_note)
        html = self.env['ir.actions.report']._render_qweb_html('account.account_invoices', invoice_fr.ids)[0].decode()
        self.assertNotIn('FR76 **** 0189', html)
        self.company.om_sdd_invoice_note = True
        html = self.env['ir.actions.report']._render_qweb_html('account.account_invoices', invoice_fr.ids)[0].decode()
        self.assertIn(mandate.name, html)
        self.assertIn('FR76 **** 0189', html)
        wizard = self.env['om.sdd.collect'].create({'journal_id': self.bank.id,
                                                     'collection_date': self.collection_date})
        self.assertEqual(wizard.invoice_ids, invoice_fr)
        action = wizard.action_collect()
        batch = self.env['account.batch.payment'].browse(action['res_id'])
        self.assertEqual(batch.payment_ids.partner_id, self.customer_fr)
        self.assertEqual(batch.payment_ids.amount, 300.0)
        self.assertEqual(batch.payment_ids.om_sdd_prenotified_date, self.today)
        self.assertIn(invoice_fr.payment_state, ('in_payment', 'paid'))
        self.assertNotEqual(invoice_later.payment_state, 'in_payment')
        # already collected: not proposed again
        wizard2 = self.env['om.sdd.collect'].create({'journal_id': self.bank.id,
                                                      'collection_date': self.collection_date})
        self.assertFalse(wizard2.invoice_ids)

    def test_return_reverses(self):
        mandate = self._mandate(self.customer_fr)
        invoice = self._invoice(self.customer_fr, 250.0)
        wizard = self.env['om.sdd.collect'].create({'journal_id': self.bank.id,
                                                     'collection_date': self.collection_date})
        batch = self.env['account.batch.payment'].browse(wizard.action_collect()['res_id'])
        batch.payment_ids.om_sdd_prenotified_date = self.today
        batch.action_validate_batch()
        payment = batch.payment_ids
        self.assertEqual(mandate.last_collection_date, self.collection_date)
        if payment.move_id:
            self.assertEqual(invoice.payment_state, 'paid' if invoice.amount_residual == 0 else 'in_payment')
        wizard = self.env['om.sdd.return'].with_context(default_payment_ids=payment.ids).create({'reason': 'AC04'})
        self.assertTrue(wizard.revoke_mandate)
        wizard.action_confirm()
        self.assertEqual(payment.state, 'rejected')
        self.assertEqual(payment.om_sdd_return_reason, 'AC04')
        self.assertEqual(invoice.payment_state, 'not_paid')
        self.assertEqual(invoice.amount_residual, 250.0)
        self.assertEqual(mandate.state, 'revoked')
        self.assertFalse(mandate.last_collection_date)
        if payment.move_id:
            reversal = payment.om_sdd_return_move_id
            self.assertEqual(reversal.state, 'posted')
            self.assertEqual(reversal.reversed_entry_id, payment.move_id)
            self.assertTrue(all(line.reconciled for line in (payment.move_id | reversal).line_ids
                                if line.account_id.reconcile))
        with self.assertRaises(UserError):
            batch.action_generate_file()

    def test_return_of_oneoff_reopens(self):
        self.company.om_sdd_prenotification_email = False
        mandate = self._mandate(self.customer_de, mandate_type='oneoff')
        batch = self._batch(self._payment(self.customer_de, 40.0), prenotify=False)
        batch.action_validate_batch()
        self.assertEqual(mandate.state, 'closed')
        batch.payment_ids._om_sdd_register_return('AM04', self.today)
        self.assertEqual(mandate.state, 'active')

    def test_outbound_batch_untouched(self):
        """ The other payment methods keep their flow. """
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': self.customer_fr.id,
            'amount': 10.0, 'journal_id': self.bank.id,
            'payment_method_line_id': self.bank.inbound_payment_method_line_ids.filtered(
                lambda line: line.code == 'manual')[:1].id,
        })
        self.assertFalse(payment.om_sdd_mandate_id)
        batch = self._batch(payment, prenotify=False)
        batch.action_validate_batch()
        self.assertEqual(batch.state, 'sent')
        self.assertFalse(batch.export_file)
