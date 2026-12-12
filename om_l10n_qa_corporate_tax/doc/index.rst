============================
Qatar - Corporate Income Tax
============================

User guide of ``om_l10n_qa_corporate_tax`` for Odoo 20.

1. Tag the accounts
===================

Accounting > Corporate Income Tax > Adjustment Categories lists the categories. Put the tag of a category on its
accounts (or choose the accounts on the category): fines and penalties, goodwill amortisation, non-deductible taxes,
other non-deductible expenses, donations, exempt income. Note: Odoo gives a new account the tags of the account
with the closest code, so check the tags of the accounts you create next to a tagged account.

2. Compute the return
=====================

Accounting > Corporate Income Tax > Returns: create the return of the tax year, give the exempt share (the share of
the profit of the Qatari owners and of the GCC nationals resident in Qatar) and Compute. The Tax tab shows the
accounting profit, the adjustments, the losses used, the taxable income, the taxable share and the tax at 10 %.
Adjustments: change an amount by hand (kept on the next Compute, Back to the books restores it) or add a manual
adjustment. Tax Losses: enter the losses of the years before your first return in Odoo; the following years take
them from the previous return. Give the tax already paid to see the tax payable.

3. Check and file
=================

The Reconciliation tab goes from the net profit of the accounts to the tax payable; Export Excel gives the working
paper with the adjustments and the losses. A warning shows when the income tax in the books differs from the tax of
the return. File the return on Dhareeba within four months of the end of the year, then Mark as Filed with the
Dhareeba reference: the year is locked (Reset to Draft is for the accounting manager).
