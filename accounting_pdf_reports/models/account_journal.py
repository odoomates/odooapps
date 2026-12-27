from odoo import api, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    # The ledger of a report: 'statutory' (the journals without a ledger), the id of a ledger as a text (its
    # journals alone, as the Ledger filter of the journal items), or 'all'.

    @api.model
    def _om_ledger_journals(self):
        """ The journals of the separate ledgers, archived ones included: their entries still count """
        return self.sudo().with_context(active_test=False).search([('journal_group_id', '!=', False)])

    @api.model
    def _om_ledger_choices(self, company_ids):
        """ [(ledger, name)] a report on these companies can show; [] when none of them keeps a separate ledger """
        journals = self._om_ledger_journals().filtered(lambda journal: journal.company_id.id in company_ids)
        if not journals:
            return []
        ledgers = journals.journal_group_id.sorted(lambda ledger: (ledger.sequence, ledger.id))
        return [
            ('statutory', self.env._("Statutory ledger")),
            *((str(ledger.id), ledger.name) for ledger in ledgers),
            ('all', self.env._("All ledgers")),
        ]

    @api.model
    def _om_ledger_domain(self, ledger=None, journal_ids=None, field='journal_id'):
        """ The items of a ledger, the statutory one by default. The journals the user chose always win: they are
        shown whatever their ledger is.

        The journals are resolved to their ids: the reports splice this domain in the FROM clause of their own
        queries, where the join of 'journal_id.journal_group_id' has no alias.
        """
        if journal_ids:
            return [(field, 'in', list(journal_ids))]
        ledger = str(ledger or 'statutory')
        if ledger == 'all':
            return []
        journals = self._om_ledger_journals()
        if ledger != 'statutory':
            return [(field, 'in', journals.filtered(lambda journal: str(journal.journal_group_id.id) == ledger).ids)]
        return [(field, 'not in', journals.ids)] if journals else []

    @api.model
    def _om_ledger_label(self, company_ids, ledger=None, journal_ids=None):
        """ The ledgers a report shows, those of its journals when they are given; '' without separate ledger """
        choices = dict(self._om_ledger_choices(company_ids))
        if not choices:
            return ''
        if not journal_ids:
            return choices.get(str(ledger or 'statutory'), '')
        used = {str(journal.journal_group_id.id or 'statutory') for journal in self.sudo().browse(journal_ids)}
        return ', '.join(name for key, name in choices.items() if key in used)
