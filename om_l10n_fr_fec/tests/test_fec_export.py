from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestFecExport(TransactionCase):
    def wizard(self, **extra):
        company = self.env.company
        vals = dict(company_id=company.id, date_from=date(2024, 1, 1),
                    date_to=date(2024, 12, 31), test_file=True,
                    export_type="official", fec_encoding="utf-8")
        vals.update(extra)
        return self.env["l10n_fr.fec.export.wizard"].with_context(
            allowed_company_ids=[company.id]).create(vals)

    def test_encoding(self):
        data = "Café €".encode()
        self.assertEqual(self.wizard()._fec_encode(data), data)
        w = self.wizard(fec_encoding="iso-8859-15")
        self.assertEqual(w._fec_encode(data), data.decode().encode("iso-8859-15"))
        with self.assertRaises(UserError):
            w._fec_encode("JournalCode|EcritureLib\nOD|—".encode())

    def test_inactive_company(self):
        other = self.env["res.company"].create({"name": "FEC inactive test"})
        w = self.wizard(company_id=other.id)
        with self.assertRaises(UserError):
            w.create_fec_report_action()
        self.assertFalse(w.fec_file)

    def test_confirmation_and_scope(self):
        for extra in ({}, {"export_type": "nonofficial", "fec_confirm_lock": True}):
            w = self.wizard(test_file=False, **extra)
            with self.assertRaises(UserError):
                w.create_fec_report_action()
            self.assertFalse(w.fec_file)

    def test_encoding_failure_before_lock(self):
        w = self.wizard(test_file=False, fec_confirm_lock=True,
                        fec_encoding="iso-8859-15")
        company = w.company_id
        initial = company.fiscalyear_lock_date
        def stream(record):
            yield "JournalCode|EcritureLib\nOD|—".encode()
        with patch.object(type(w), "_get_fec_stream", stream), \
             patch.object(type(company), "write", side_effect=AssertionError("Unexpected company write")):
            action = w.create_fec_report_action()
            self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertTrue(w.fec_review_digest)
        self.assertFalse(w.fec_file)
        self.assertFalse(w.test_file)
        self.assertTrue(w.fec_confirm_lock)
        self.assertEqual(company.fiscalyear_lock_date, initial)

    def test_direct_confirmation(self):
        w = self.wizard(test_file=False)
        with patch.object(type(w.company_id), "write", side_effect=AssertionError("Unexpected company write")):
            with self.assertRaises(UserError):
                w.with_context(fec_test_mode=True).generate_fec()
        self.assertFalse(w.fec_file)

    def test_direct_inactive_company(self):
        other = self.env["res.company"].create({"name": "FEC direct inactive"})
        w = self.wizard(company_id=other.id)
        with self.assertRaises(UserError):
            w.generate_fec()
        self.assertFalse(w.fec_file)

    def test_direct_encodings(self):
        data = "JournalCode|EcritureLib\nOD|Café €\n".encode()
        def stream(record):
            yield data
        for encoding in ("utf-8", "iso-8859-15"):
            w = self.wizard(fec_encoding=encoding)
            with patch.object(type(w), "_get_fec_stream", stream), \
                 patch.object(type(w.company_id), "write", side_effect=AssertionError("Unexpected company write")):
                result = w.generate_fec()
            self.assertEqual(b"".join(result["file_content"]), data.decode().encode(encoding))
            self.assertTrue(w.fec_file)
            self.assertEqual(w.filename, result["file_name"])
            self.assertTrue(w.test_file)

    def test_direct_lock_order(self):
        w = self.wizard(test_file=False, fec_confirm_lock=True,
                        fec_encoding="iso-8859-15")
        events = []
        def stream(record):
            self.assertTrue(record.test_file)
            events.append("stream")
            yield "JournalCode|EcritureLib\nOD|Café €\n".encode()
        def lock(record, vals):
            self.assertEqual(record, w.company_id)
            self.assertTrue(w.fec_file)
            self.assertEqual(vals, {"fiscalyear_lock_date": w.date_to})
            events.append("lock")
            return True
        # A future end date ensures the native lock condition is exercised.
        w.date_to = max(w.date_to, date(2099, 12, 31))
        with patch.object(type(w), "_get_fec_stream", stream), \
             patch.object(type(w.company_id), "write", lock):
            w.generate_fec()
        self.assertEqual(events, ["stream", "lock"])
        self.assertFalse(w.test_file)
        self.assertFalse(w.fec_confirm_lock)

    def test_direct_encoding_failure(self):
        w = self.wizard(test_file=False, fec_confirm_lock=True,
                        fec_encoding="iso-8859-15")
        def stream(record):
            yield ("JournalCode|EcritureLib\nOD|" + chr(0x2014)).encode()
        with patch.object(type(w), "_get_fec_stream", stream), \
             patch.object(type(w.company_id), "write", side_effect=AssertionError("Unexpected company write")):
            with self.assertRaises(UserError):
                w.generate_fec()
        self.assertFalse(w.fec_file)
        self.assertFalse(w.test_file)
        self.assertTrue(w.fec_confirm_lock)


    def test_substitution_families(self):
        w = self.wizard(fec_encoding="iso-8859-15")
        data = "JournalCode|EcritureLib\r\nOD|—–‑‐−’‘“”„…•\u202f\u2009— Café œ Œ €".encode()
        analysis = w._fec_analyze_encoding(data)
        self.assertEqual(analysis['substitutable_count'], 15)
        self.assertEqual(analysis['blocking_count'], 0)
        self.assertEqual([g['count'] for g in analysis['families']], [6, 2, 3, 1, 1, 2])
        expected = "JournalCode|EcritureLib\r\nOD|-----''\"\"\"...-  - Café œ Œ €"
        # CSV serialization may quote fields containing quotation marks.
        import csv
        import io
        actual = w._fec_apply_substitutions(data).decode('iso-8859-15')
        self.assertEqual(list(csv.reader(io.StringIO(actual), delimiter='|')),
                         list(csv.reader(io.StringIO(expected), delimiter='|')))

    def test_blocking_characters(self):
        w = self.wizard(fec_encoding="iso-8859-15")
        for data in ("JournalCode|EcritureLib\nOD|😀", "JournalCode|PieceRef\nOD|—"):
            raw = data.encode()
            self.assertEqual(w._fec_analyze_encoding(raw)['blocking_count'], 1)
            with self.assertRaises(UserError):
                w._fec_apply_substitutions(raw)
            with patch.object(type(w), '_get_fec_stream', lambda record: iter([raw])):
                self.assertEqual(w.create_fec_report_action()['type'], 'ir.actions.act_window')
                self.assertTrue(w.fec_review_blocked)
                with self.assertRaises(UserError):
                    w.action_fec_review_authorize()
            self.assertFalse(w.fec_file)

    def test_review_authorize(self):
        w = self.wizard(fec_encoding="iso-8859-15")
        raw = "JournalCode|EcritureLib\r\nOD|Café — €".encode()
        with patch.object(type(w), '_get_fec_stream', lambda record: iter([raw])), \
             patch.object(type(w.company_id), 'write', side_effect=AssertionError('Unexpected company write')):
            self.assertEqual(w.create_fec_report_action()['type'], 'ir.actions.act_window')
            self.assertFalse(w.fec_file)
            self.assertEqual(w.action_fec_review_authorize()['type'], 'ir.actions.act_window')
        self.assertTrue(w.fec_file)
        self.assertFalse(w.fec_review_digest)

    def test_review_utf8(self):
        w = self.wizard(fec_encoding="iso-8859-15")
        raw = "JournalCode|EcritureLib\r\nOD|Café — 😀".encode()
        with patch.object(type(w), '_get_fec_stream', lambda record: iter([raw])):
            w.create_fec_report_action()
            self.assertEqual(w.action_fec_review_utf8()['type'], 'ir.actions.act_window')
        self.assertEqual(w.fec_encoding, 'utf-8')
        self.assertTrue(w.fec_file)

    def test_review_changed_content(self):
        w = self.wizard(fec_encoding="iso-8859-15")
        raw = "JournalCode|EcritureLib\r\nOD|—".encode()
        with patch.object(type(w), '_get_fec_stream', lambda record: iter([raw])):
            w.create_fec_report_action()
        with patch.object(type(w), '_get_fec_stream', lambda record: iter([raw + b'x'])):
            with self.assertRaises(UserError):
                w.action_fec_review_authorize()
        self.assertFalse(w.fec_file)


@tagged("post_install", "-at_install")
class TestFecExportCompanies(AccountTestInvoicingCommon):

    def test_branches_and_other_companies(self):
        """ The FEC of a company has the entries of its branches, never those of another company,
        and the opening balance uses the company's own accounts with another company active. """
        main = self.env.company
        branch = self.env["res.company"].create({
            "name": "FEC branch", "country_id": main.country_id.id, "parent_id": main.id})
        self.cr.precommit.run()  # load the chart of the branch
        other = self.setup_other_company(name="FEC other company")["company"]
        self.env.user.company_ids |= branch | other
        self.init_invoice("out_invoice", self.partner_a, "2019-01-01", amounts=[1000], post=True)
        self.init_invoice("out_invoice", self.partner_a, "2020-03-01", amounts=[110], post=True)
        self.init_invoice("out_invoice", self.partner_a, "2020-03-01", amounts=[220], post=True, company=branch)
        self.init_invoice("out_invoice", self.partner_a, "2020-03-01", amounts=[330], post=True, company=other)

        wizard = self.env["l10n_fr.fec.export.wizard"].with_context(
            allowed_company_ids=(main | branch | other).ids,
        ).create({
            "company_id": main.id, "date_from": date(2020, 1, 1), "date_to": date(2020, 12, 31),
            "test_file": True, "export_type": "official", "fec_encoding": "utf-8",
        })
        content = b"".join(wizard.generate_fec()["file_content"]).decode()
        self.assertIn("000000000000110,00", content)
        self.assertIn("000000000000220,00", content)
        self.assertNotIn("000000000000330,00", content)
        earnings = self.env["account.account"].search([
            *self.env["account.account"]._check_company_domain(main),
            ("account_type", "=", "equity_unaffected"),
        ], order="code desc", limit=1)
        opening = [line for line in content.splitlines() if "|OUVERTURE/2020|" in line]
        self.assertIn(earnings.code, [line.split("|")[4] for line in opening])
        self.assertNotIn("|False|", content)
