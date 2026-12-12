"""The withholdings on fees of the posted documents: one row per document carrying a second category withholding tax
(boleta de honorarios electrónica 71, boleta de honorarios 70, third-party boletas and any other document), with the
fees (the base of the withholding) and the amount withheld, in the currency of the company. A credit note counts
negative."""
from odoo import api, fields, models, tools
from odoo.tools import SQL

from .rates import TAX_GROUP


class OmL10nClHonorariosReport(models.Model):
    _name = 'om.l10n.cl.honorarios.report'
    _description = 'Chile Honorarios Withholding'
    _auto = False
    _order = 'date desc, move_id desc'
    _rec_name = 'move_id'

    move_id = fields.Many2one('account.move', string='Document', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    date = fields.Date(string='Accounting Date', readonly=True)
    invoice_date = fields.Date(string='Bill Date', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Provider', readonly=True)
    vat = fields.Char(string='RUT', related='partner_id.vat')
    document_type_id = fields.Many2one('l10n_latam.document.type', readonly=True)
    folio = fields.Char(string='Folio', related='move_id.l10n_latam_document_number')
    kind = fields.Selection([('electronic', 'Electronic Boleta'), ('paper', 'Paper Boleta'),
                             ('other', 'Third-party or Other')], readonly=True)
    gross = fields.Monetary(string='Fees', readonly=True, help="The base of the withholding.")
    withheld = fields.Monetary(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL("""
            CREATE OR REPLACE VIEW %(table)s AS (
            WITH family AS (
                SELECT t.id
                  FROM account_tax t
                  JOIN ir_model_data d ON d.model = 'account.tax.group' AND d.module = 'account'
                                      AND d.res_id = t.tax_group_id AND d.name LIKE %(group)s
            ), withheld AS (
                SELECT l.move_id, -SUM(l.balance) AS withheld
                  FROM account_move_line l
                 WHERE l.parent_state = 'posted' AND l.tax_line_id IN (SELECT id FROM family)
              GROUP BY l.move_id
            ), gross AS (
                SELECT l.move_id, SUM(l.balance) AS gross
                  FROM account_move_line l
                 WHERE l.parent_state = 'posted' AND l.display_type = 'product'
                   AND EXISTS (SELECT 1 FROM account_move_line_account_tax_rel r
                                WHERE r.account_move_line_id = l.id AND r.account_tax_id IN (SELECT id FROM family))
              GROUP BY l.move_id
            )
            SELECT m.id AS id, m.id AS move_id, m.company_id, c.currency_id, m.date, m.invoice_date,
                   m.commercial_partner_id AS partner_id, m.l10n_latam_document_type_id AS document_type_id,
                   CASE dt.code WHEN '71' THEN 'electronic' WHEN '70' THEN 'paper' ELSE 'other' END AS kind,
                   COALESCE(g.gross, 0.0) AS gross, w.withheld
              FROM account_move m
              JOIN withheld w ON w.move_id = m.id
              JOIN res_company c ON c.id = m.company_id
         LEFT JOIN gross g ON g.move_id = m.id
         LEFT JOIN l10n_latam_document_type dt ON dt.id = m.l10n_latam_document_type_id
            )
        """, table=SQL.identifier(self._table), group='%\\_' + TAX_GROUP))

    @api.model
    def _om_cl_total(self, company, date_from, date_to):
        """The amount withheld on fees by ``company`` (and its branches) in the period: F29 code 151."""
        self.env.flush_all()
        rows = self.search([('company_id', 'child_of', company.id), ('date', '>=', date_from),
                            ('date', '<=', date_to)])
        return company.currency_id.round(sum(rows.mapped('withheld')))
