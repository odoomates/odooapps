from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    fec_source_journal_code = fields.Char(
        string="FEC - JournalCode",
        copy=False,
        index="btree_not_null",
        readonly=True,
    )

    fec_source_entry_num = fields.Char(
        string="FEC - EcritureNum",
        copy=False,
        index="btree_not_null",
        readonly=True,
    )

    fec_source_piece_ref = fields.Char(
        string="FEC - PieceRef",
        copy=False,
        readonly=True,
    )

    fec_source_piece_date = fields.Date(
        string="FEC - PieceDate",
        copy=False,
        readonly=True,
    )

    fec_source_hash = fields.Char(
        string="FEC - Source hash",
        copy=False,
        readonly=True,
    )

    fec_source_file = fields.Char(
        string="FEC - Source file",
        copy=False,
        readonly=True,
    )

    _fec_source_unique = models.Constraint(
        "UNIQUE(company_id, fec_source_journal_code, fec_source_entry_num)",
        "This FEC entry has already been imported for this company.",
    )
