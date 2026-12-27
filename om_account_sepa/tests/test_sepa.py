import base64
from datetime import timedelta

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_sepa import sepa

# the order of the children of every element the module writes, from the ISO 20022 message definitions
ORDER = {
    'CstmrCdtTrfInitn': ['GrpHdr', 'PmtInf'],
    'GrpHdr': ['MsgId', 'CreDtTm', 'NbOfTxs', 'CtrlSum', 'InitgPty'],
    'InitgPty': ['Nm', 'Id'],
    'PmtInf': ['PmtInfId', 'PmtMtd', 'BtchBookg', 'NbOfTxs', 'CtrlSum', 'PmtTpInf', 'ReqdExctnDt', 'Dbtr',
               'DbtrAcct', 'DbtrAgt', 'ChrgBr', 'CdtTrfTxInf'],
    'PmtTpInf': ['SvcLvl', 'LclInstrm'],
    'CdtTrfTxInf': ['PmtId', 'Amt', 'CdtrAgt', 'Cdtr', 'CdtrAcct', 'RmtInf'],
    'Dbtr': ['Nm', 'PstlAdr'],
    'Cdtr': ['Nm', 'PstlAdr'],
    'PstlAdr': ['StrtNm', 'PstCd', 'TwnNm', 'Ctry', 'AdrLine'],
    'FinInstnId': ['BIC', 'BICFI', 'Othr'],
    'RmtInf': ['Ustrd', 'Strd'],
}
REQUIRED = {
    'GrpHdr': ['MsgId', 'CreDtTm', 'NbOfTxs', 'CtrlSum', 'InitgPty'],
    'PmtInf': ['PmtInfId', 'PmtMtd', 'NbOfTxs', 'CtrlSum', 'PmtTpInf', 'ReqdExctnDt', 'Dbtr', 'DbtrAcct',
               'DbtrAgt', 'CdtTrfTxInf'],
    'CdtTrfTxInf': ['PmtId', 'Amt', 'Cdtr', 'CdtrAcct'],
}
LATIN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/-?:().,'+ ")


@tagged('post_install', '-at_install')
class TestSepaCreditTransfer(AccountTestInvoicingCommon):
    country_code = 'FR'
    chart_template = 'generic_coa'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({'name': 'Atelier Bérénice & Cie', 'street': '12 rue de l\'Église', 'zip': '69002',
                           'city': 'Lyon'})
        cls.bank = cls.company_data['default_journal_bank']
        cls.bank.bank_account_id = cls.env['res.partner.bank'].create({
            'acc_number': 'FR14 2004 1010 0505 0001 3M02 606',
            'partner_id': cls.company.partner_id.id,
            'bank_id': cls._bank('PSSTFRPPLYO').id,
        })
        cls.sepa_method = cls.env.ref('om_account_sepa.account_payment_method_sepa_ct')
        cls.bank.outbound_payment_method_line_ids = [Command.create({'payment_method_id': cls.sepa_method.id})]
        cls.sepa_line = cls.bank.outbound_payment_method_line_ids.filtered(lambda line: line.code == 'sepa_ct')
        cls.vendor_fr = cls.env['res.partner'].create({
            'name': 'Électricité Générale d\'Orléans & Fils', 'street': '3 place Jeanne-d\'Arc', 'zip': '45000',
            'city': 'Orléans', 'country_id': cls.env.ref('base.fr').id,
        })
        cls.vendor_de = cls.env['res.partner'].create({
            'name': 'Müller Straßenbau GmbH', 'street': 'Königsallee 1', 'zip': '40212', 'city': 'Düsseldorf',
            'country_id': cls.env.ref('base.de').id,
        })
        cls.bank_fr = cls._bank_account(cls.vendor_fr, 'FR76 3000 6000 0112 3456 7890 189')
        cls.bank_de = cls._bank_account(cls.vendor_de, 'DE89370400440532013000', bic='COBADEFFXXX')

    @classmethod
    def _bank(cls, bic):
        return cls.env['res.bank'].create({'name': 'Bank %s' % bic, 'bic': bic})

    @classmethod
    def _bank_account(cls, partner, number, bic=None):
        return cls.env['res.partner.bank'].create({
            'acc_number': number, 'partner_id': partner.id, 'allow_out_payment': True,
            'bank_id': cls._bank(bic).id if bic else False,
        })

    def _payment(self, partner, amount, memo=None, bank=None, pay_date=None):
        return self.env['account.payment'].create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': partner.id,
            'partner_bank_id': (bank or partner.bank_ids[:1]).id,
            'amount': amount,
            'journal_id': self.bank.id,
            'payment_method_line_id': self.sepa_line.id,
            'memo': memo,
            'date': pay_date or fields.Date.context_today(self.bank),
        })

    def _batch(self, payments):
        return self.env['account.batch.payment'].browse(payments.action_create_batch_payment()['res_id'])

    def _xml(self, batch):
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        root = etree.fromstring(base64.b64decode(batch.export_file), parser)
        self._check_structure(root)
        return root

    def _check_structure(self, root):
        """ The children of every element in the order of the message definition, the mandatory ones present,
        every text in the EPC Latin character set. """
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

    @staticmethod
    def _find(node, path):
        ns = {'p': etree.QName(node).namespace}
        return node.findall('.//' + '/'.join('p:' + part for part in path.split('/')), ns)

    def _text(self, node, path):
        return [found.text for found in self._find(node, path)]

    # -------------------------------------------------------------------------

    def test_valid_file_french_company(self):
        payments = self._payment(self.vendor_fr, 1200.5, memo='FACT 2026/001 Électricité') \
            | self._payment(self.vendor_de, 300.25, memo='RF18 5390 0754 7034')
        batch = self._batch(payments)
        self.assertEqual(batch.currency_id.name, 'EUR')
        self.assertFalse(batch.layout_id)
        batch.action_validate_batch()
        self.assertEqual(batch.state, 'sent')
        self.assertTrue(batch.export_filename.endswith('.xml'))
        root = self._xml(batch)
        self.assertEqual(etree.QName(root).namespace, 'urn:iso:std:iso:20022:tech:xsd:pain.001.001.03')
        self.assertEqual(self._text(root, 'GrpHdr/NbOfTxs'), ['2'])
        self.assertEqual(self._text(root, 'GrpHdr/CtrlSum'), ['1500.75'])
        self.assertEqual(self._text(root, 'PmtInf/CtrlSum'), ['1500.75'])
        self.assertEqual(self._text(root, 'InitgPty/Nm'), ['Atelier Berenice + Cie'])
        self.assertEqual(self._text(root, 'DbtrAcct/Id/IBAN'), ['FR1420041010050500013M02606'])
        self.assertEqual(self._text(root, 'DbtrAgt/FinInstnId/BIC'), ['PSSTFRPPLYO'])
        self.assertEqual(self._text(root, 'PmtTpInf/SvcLvl/Cd'), ['SEPA'])
        self.assertEqual(self._text(root, 'ReqdExctnDt'), [fields.Date.context_today(batch).isoformat()])
        self.assertEqual(self._text(root, 'Cdtr/Nm'), ["Electricite Generale d'Orleans + Fils",
                                                       'Muller Strassenbau GmbH'])
        self.assertEqual(self._text(root, 'CdtrAcct/Id/IBAN'), ['FR7630006000011234567890189',
                                                                'DE89370400440532013000'])
        self.assertEqual(self._text(root, 'InstdAmt'), ['1200.50', '300.25'])
        self.assertEqual({node.get('Ccy') for node in self._find(root, 'InstdAmt')}, {'EUR'})
        # the French vendor has no BIC: no creditor agent; the German one has its BIC
        self.assertEqual(self._text(root, 'CdtrAgt/FinInstnId/BIC'), ['COBADEFFXXX'])
        self.assertEqual(self._text(root, 'RmtInf/Ustrd'), ['FACT 2026/001 Electricite'])
        self.assertEqual(self._text(root, 'CdtrRefInf/Ref'), ['RF18539007547034'])
        self.assertEqual(self._text(root, 'CdtrRefInf/Tp/CdOrPrtry/Cd'), ['SCOR'])
        # address: country and two lines in 001.001.03
        self.assertEqual(self._text(root, 'Cdtr/PstlAdr/Ctry'), ['FR', 'DE'])
        self.assertEqual(self._text(root, 'Cdtr/PstlAdr/AdrLine')[:2], ["3 place Jeanne-d'Arc", '45000 Orleans'])
        self.assertFalse(self._find(root, 'StrtNm'))
        # the file is in the chatter too
        self.assertTrue(batch.message_ids.attachment_ids.filtered(lambda a: a.name == batch.export_filename))

    def test_version_09(self):
        self.bank.write({'om_sepa_pain_version': sepa.PAIN_09, 'om_sepa_initiating_id': '12345678900012',
                         'om_sepa_initiating_issuer': 'SIRET'})
        batch = self._batch(self._payment(self.vendor_de, 99.99))
        batch.action_validate_batch()
        root = self._xml(batch)
        self.assertEqual(etree.QName(root).namespace, 'urn:iso:std:iso:20022:tech:xsd:pain.001.001.09')
        self.assertEqual(self._text(root, 'ReqdExctnDt/Dt'), [fields.Date.context_today(batch).isoformat()])
        self.assertEqual(self._text(root, 'DbtrAgt/FinInstnId/BICFI'), ['PSSTFRPPLYO'])
        self.assertEqual(self._text(root, 'CdtrAgt/FinInstnId/BICFI'), ['COBADEFFXXX'])
        self.assertFalse(self._find(root, 'BIC'))
        self.assertEqual(self._text(root, 'Cdtr/PstlAdr/StrtNm'), ['Konigsallee 1'])
        self.assertEqual(self._text(root, 'Cdtr/PstlAdr/PstCd'), ['40212'])
        self.assertEqual(self._text(root, 'Cdtr/PstlAdr/TwnNm'), ['Dusseldorf'])
        self.assertFalse(self._find(root, 'AdrLine'))
        self.assertEqual(self._text(root, 'InitgPty/Id/OrgId/Othr/Id'), ['12345678900012'])
        self.assertEqual(self._text(root, 'InitgPty/Id/OrgId/Othr/Issr'), ['SIRET'])
        # the payment keeps its reference in the file
        self.assertEqual(self._text(root, 'EndToEndId'), [batch.payment_ids.om_sepa_end_to_end_id])

    def test_end_to_end_ids_and_message_ids(self):
        payments = self._payment(self.vendor_fr, 10.0) | self._payment(self.vendor_fr, 20.0) \
            | self._payment(self.vendor_de, 30.0)
        batch = self._batch(payments)
        batch.action_validate_batch()
        root = self._xml(batch)
        ids = self._text(root, 'EndToEndId')
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)
        self.assertTrue(all(len(value) <= 35 for value in ids))
        self.assertEqual(sorted(ids), sorted(batch.payment_ids.mapped('om_sepa_end_to_end_id')))
        first_msg = self._text(root, 'MsgId')[0]
        # generating again gives a new message id; the payments and the batch stay as they are
        batch.action_generate_file()
        second_msg = self._text(self._xml(batch), 'MsgId')[0]
        self.assertNotEqual(first_msg, second_msg)
        self.assertEqual(batch.state, 'sent')
        self.assertLessEqual(len(second_msg), 35)

    def test_past_and_payment_dates(self):
        today = fields.Date.context_today(self.bank)
        late = self._payment(self.vendor_fr, 10.0, pay_date=today - timedelta(days=5))
        later = self._payment(self.vendor_de, 20.0, pay_date=today + timedelta(days=3))
        batch = self._batch(late | later)
        batch.date = today - timedelta(days=2)
        batch.action_validate_batch()
        # one execution date: the batch date, moved to today
        root = self._xml(batch)
        self.assertEqual(self._text(root, 'ReqdExctnDt'), [today.isoformat()])
        self.assertIn('in the past', batch.message_ids[0].body)
        # one group per payment date
        self.bank.om_sepa_date_per_payment = True
        batch.action_generate_file()
        root = self._xml(batch)
        self.assertEqual(self._text(root, 'ReqdExctnDt'), [today.isoformat(), later.date.isoformat()])
        self.assertEqual(self._text(root, 'PmtInf/NbOfTxs'), ['1', '1'])
        self.assertEqual(self._text(root, 'PmtInf/CtrlSum'), ['10.00', '20.00'])
        self.assertEqual(self._text(root, 'GrpHdr/CtrlSum'), ['30.00'])
        self.assertEqual(len(set(self._text(root, 'PmtInfId'))), 2)

    def test_instant_and_batch_booking(self):
        self.bank.om_sepa_batch_booking = False
        batch = self._batch(self._payment(self.vendor_fr, 50.0))
        batch.om_sepa_instant = True
        batch.action_validate_batch()
        root = self._xml(batch)
        self.assertEqual(self._text(root, 'LclInstrm/Cd'), ['INST'])
        self.assertEqual(self._text(root, 'BtchBookg'), ['false'])

    def test_errors_before_posting(self):
        bad = self._bank_account(self.vendor_fr, 'FR7630006000011234567890188')
        no_bank = self._payment(self.vendor_de, 10.0)
        turkish = self.env['res.partner'].create({'name': 'Istanbul Ltd', 'country_id': self.env.ref('base.tr').id})
        self._bank_account(turkish, 'TR330006100519786457841326')
        payments = self._payment(self.vendor_fr, 10.0, bank=bad) | no_bank | self._payment(turkish, 5.0)
        no_bank.partner_bank_id = False
        batch = self._batch(payments)
        with self.assertRaises(UserError) as error:
            batch.action_validate_batch()
        message = str(error.exception)
        self.assertIn('not a valid IBAN', message)
        self.assertIn('bank account of the vendor is missing', message)
        self.assertIn('not in a SEPA country', message)
        self.assertEqual(batch.state, 'draft')
        self.assertEqual(set(batch.payment_ids.mapped('state')), {'draft'})
        self.assertFalse(batch.export_file)

    def test_non_eur_and_outside_eea(self):
        usd_bank = self.env['account.journal'].create({
            'name': 'USD Bank', 'type': 'bank', 'code': 'USDB', 'currency_id': self.env.ref('base.USD').id,
        })
        # a Swiss vendor needs the BIC and the address
        swiss = self.env['res.partner'].create({'name': 'Zürich AG'})
        self._bank_account(swiss, 'CH9300762011623852957')
        batch = self._batch(self._payment(swiss, 10.0))
        with self.assertRaisesRegex(UserError, 'BIC of the bank of the vendor is needed outside the EEA'):
            batch.action_validate_batch()
        swiss.write({'city': 'Zürich', 'country_id': self.env.ref('base.ch').id})
        swiss.bank_ids.bank_id = self._bank('UBSWCHZH80A')
        batch.action_validate_batch()
        self.assertEqual(self._text(self._xml(batch), 'Cdtr/PstlAdr/Ctry'), ['CH'])
        # a journal of the batch in another currency than EUR
        batch_usd = self.env['account.batch.payment'].new({'journal_id': usd_bank.id, 'batch_type': 'outbound'})
        batch_usd.payment_method_line_id = self.sepa_line
        with self.assertRaisesRegex(UserError, 'EUR only'):
            batch_usd._om_sepa_check()

    def test_amount_and_debtor_checks(self):
        batch = self._batch(self._payment(self.vendor_fr, 1000000000.0))
        with self.assertRaisesRegex(UserError, 'above 999,999,999.99'):
            batch.action_validate_batch()
        self.bank.bank_account_id = False
        with self.assertRaisesRegex(UserError, 'Set the bank account'):
            batch.action_validate_batch()

    def test_transliteration(self):
        self.assertEqual(sepa.transliterate('Ærøskøbing Œuvre Łódź ß'), 'AEroskobing OEuvre Lodz ss')
        self.assertEqual(sepa.transliterate('A_B "C" <D> €5 @ home#1'), 'A-B C D 5 home 1')
        self.assertEqual(sepa.transliterate('Crème brûlée & Co'), 'Creme brulee + Co')
        self.assertEqual(sepa.cut('x' * 200, 140), 'x' * 140)
        self.assertEqual(sepa.identifier('/BATCH//OUT/2026 0001/'), 'BATCH/OUT/20260001')
        self.assertTrue(sepa.is_valid_bic('COBADEFFXXX'))
        self.assertTrue(sepa.is_valid_bic('PSSTFRPP'))
        self.assertFalse(sepa.is_valid_bic('COBADEF'))
        self.assertFalse(sepa.is_valid_bic('cobadeff'))

    def test_other_batches_unchanged(self):
        """ A batch of another payment method keeps its layout and its CSV file. """
        layout = self.env.ref('om_account_batch_payment.batch_layout_generic_csv')
        self.bank.om_batch_layout_id = layout
        manual = self.bank.outbound_payment_method_line_ids.filtered(lambda line: line.code == 'manual')
        payment = self._payment(self.vendor_fr, 10.0)
        payment.payment_method_line_id = manual
        batch = self._batch(payment)
        self.assertEqual(batch.layout_id, layout)
        batch.action_validate_batch()
        self.assertTrue(batch.export_filename.endswith('.csv'))
        self.assertFalse(payment.om_sepa_end_to_end_id)
        self.assertEqual(batch.om_sepa_file_count, 0)
