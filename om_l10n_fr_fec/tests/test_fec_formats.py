from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes


@tagged("post_install", "-at_install")
class TestFecFormats(TransactionCase):
    def test_formats(self):
        validator = self.env["fec.validator"]
        importer = self.env["fec.import.wizard"]
        for delimiter in ("|", "\t"):
            for encoding in ("utf-8", "utf-8-sig", "iso-8859-15"):
                for senses in (None, ("D", "C"), ("+1", "-1")):
                    for amount in ("100,00", "-100,00"):
                        with self.subTest(delimiter=delimiter, encoding=encoding, senses=senses, amount=amount):
                            header = validator._amount_headers() if senses else validator.HEADERS
                            rows = []
                            for index, code in enumerate(("606000", "706100")):
                                if senses:
                                    pair = [amount, senses[index]]
                                else:
                                    pair = [amount, "0,00"] if index == 0 else ["0,00", amount]
                                rows.append(["OD", "Opérations", "001", "20261130", code, "Compte", "", "", "P1",
                                             "20261130", "Écriture", *pair, "", "", "20261130", "", ""])
                            text = "\r\n".join(delimiter.join(r) for r in [header, *rows]) + "\r\n"
                            data = BinaryBytes(text.encode(encoding))
                            result = validator.validate(data)
                            self.assertTrue(result["ok"], result)
                            decoded, _ = validator._decode(data)
                            canonical = list(validator._import_rows(decoded))
                            first = importer._accounting_amounts(canonical[0])
                            self.assertEqual(first, (-100.0, 0.0) if amount.startswith("-") else (100.0, 0.0))
                            self.assertEqual(importer._accounting_amounts(canonical[1]), first[::-1])
                            if not senses:
                                self.assertEqual(canonical, [dict(zip(header, row, strict=False)) for row in rows])

    def test_invalid_sense(self):
        validator = self.env["fec.validator"]
        row = ["OD", "Journal", "001", "20261130", "606000", "Compte", "", "", "P1", "20261130", "Test", "100,00", "X",
               "", "", "20261130", "", ""]
        text = "|".join(validator._amount_headers()) + "\n" + "|".join(row)
        self.assertFalse(validator.validate(BinaryBytes(text.encode()))["ok"])

    def test_signed_import(self):
        from uuid import uuid4

        from odoo import fields
        company = self.env.company
        initial_storno = company.account_storno
        validator = self.env["fec.validator"]
        Move = self.env["account.move"]
        prefix = "FEC23-" + uuid4().hex[:12]
        date = fields.Date.today().strftime("%Y%m%d")
        for post in (False, True):
            number = prefix + str(int(post))
            rows = []
            amounts = (("100,00", "0,00"), ("0,00", "100,00"), ("-40,00", "0,00"), ("0,00", "-40,00"))
            for i, (debit, credit) in enumerate(amounts):
                rows.append(["F23", "FEC test", number, date, "606000" if i % 2 == 0 else "706100", "Compte test", "",
                             "", number, date, "FEC line %s" % i, debit, credit, "", "", date, "", ""])
            data = BinaryBytes(("\n".join("|".join(r) for r in [validator.HEADERS, *rows]) + "\n").encode())
            wizard = self.env["fec.import.wizard"].create({
                "company_id": company.id, "file_data": data, "file_name": "test.txt", "auto_create_accounts": True,
                "auto_create_journals": True, "dry_run": False, "post_moves": post})
            wizard.action_import()
            self.env.flush_all()
            self.env.invalidate_all()
            moves = Move.search([("company_id", "=", company.id), ("fec_source_entry_num", "=", number)])
            self.assertEqual(len(moves), 1)
            self.assertEqual(moves.state, "posted" if post else "draft")
            self.assertEqual(len(moves.line_ids), 4)
            lines = {line.name: line for line in moves.line_ids}
            expected = ((100, 0, False), (0, 100, False), (-40, 0, True), (0, -40, True))
            for i, (debit, credit, storno) in enumerate(expected):
                line = lines["FEC line %s" % i]
                self.assertEqual((line.debit, line.credit, line.is_storno), (debit, credit, storno))
            self.assertEqual(sum(moves.line_ids.mapped("debit")), 60)
            self.assertEqual(sum(moves.line_ids.mapped("credit")), 60)
            wizard.action_import()
            self.assertEqual(
                Move.search_count([("company_id", "=", company.id), ("fec_source_entry_num", "=", number)]), 1)
            self.assertEqual(company.account_storno, initial_storno)
