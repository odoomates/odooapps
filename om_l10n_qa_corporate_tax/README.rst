============================
Qatar - Corporate Income Tax
============================

The corporate income tax working paper of Qatar (Income Tax Law No. 24 of
2018) for a tax year, from the books, built on the IFRS statements of Odoo
Mates (``om_account_ifrs``) and the Qatari localization (``l10n_qa``).

Features
========

* **From the books**: revenue, net profit, income tax and accounting profit
  before tax from the financial statements, for the company and its
  branches.
* **Tax adjustments** read from the accounts carrying the tags of the
  adjustment categories: fines and penalties, goodwill amortisation,
  non-deductible taxes, other non-deductible expenses, exempt income; the
  donations above 3 % of the net income; manual adjustments (depreciation
  difference, head office charges, others). Amounts changed by hand are kept
  when the return is computed again.
* **Tax losses** carried forward for up to five years, oldest first, with
  the expired part shown; the losses before the first return in Odoo are
  entered by hand; the next year takes them from the previous return.
* **Exempt share** of the profit of the Qatari owners and of the GCC
  nationals resident in Qatar, taken from the previous return.
* **Tax** at 10 % on the taxable share, the tax already paid, the tax
  payable, and the difference with the income tax of the books.
* **Reconciliation** from the net profit of the accounts to the tax payable,
  for the accountant and the auditor; **Excel** working paper.
* **Locked** once filed with the Dhareeba reference.

A preparation report: the return is filed by the company on Dhareeba (no
direct electronic filing); no journal entry is posted.

UNCONFIRMED: the rules were checked in the guides of tax advisers quoting
the law and the Executive Regulations, not in a text of the General Tax
Authority: the rate (10 %), the exemption of the share of the Qatari and GCC
owners and how it applies to listed companies and their subsidiaries, the
five years of loss carry-forward (and any condition on a change of
ownership, not applied), the 3 % donations limit and the four months to file.
The rate, the limit and the years are fields of the return. Not covered: the
special rates of oil and gas operations and of agreements, XBRL financial
statements, Pillar Two.

Credits
=======

Odoo Mates, odoomates@gmail.com
