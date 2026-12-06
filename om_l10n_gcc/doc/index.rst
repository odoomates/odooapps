=====================
GCC - Accounting Base
=====================

User guide of ``om_l10n_gcc`` for Odoo 20.

1. What it does
===============

It is the common base of the accounting modules of the GCC countries. It is installed by them, or by itself on a
database with a company in the United Arab Emirates, Saudi Arabia, Oman, Bahrain, Qatar or Kuwait. It installs
IFRS Financial Statements, Tax Returns and the Community GCC invoices in English and Arabic. The GCC IBANs and the
reading of the bank statements are in GCC - Bank Statement Import Base (``om_l10n_gcc_bank_statement``), installed
by the bank statement modules of the countries.

2. IFRS statements in English and Arabic
========================================

For a company whose fiscal country is a GCC country, the IFRS statements use the wording of the region (employees'
end of service benefits). In Accounting, Configuration, Settings, block IFRS Financial Statements, set
**Statement Labels** to English and a second language: the statements print each label in English and Arabic.
Have the Arabic terms checked by your auditor before you publish the statements.

3. Tax returns
==============

The due date of a return follows the country of the company:

==================  ==========================================
Country             Due date
==================  ==========================================
UAE                 the 28th day after the end of the period
Saudi Arabia        the last day of the next month
Bahrain             the last day of the next month
Oman                the 30th day after the end of the period
Qatar, Kuwait       the default of Tax Returns (no VAT yet)
==================  ==========================================

The boxes of the Community VAT returns are known by their place in the GCC VAT agreement. Run Checks then also
lists:

* an invoice in an export, import or GCC box whose partner is in the country of the company;
* an invoice in the box of the supplies to registered customers in other GCC states whose partner has no tax number
  or is not in another GCC state;
* a tax number of the company without the usual format of its country.

These are warnings: mark them as reviewed when they are right.

4. For a country module
=======================

* ``models/gcc.py``: tax numbers (``tax_number_problem``), due dates (``due_date``), the GCC categories of the
  boxes (``CATEGORIES``, ``BOXES``).
* ``models/ifrs_gcc.py``: ``GccLayout``, the IFRS layout to subclass with the accounts of the chart.
* ``om.tax.return.mixin._om_gcc_boxes()``: add the boxes of the country return.
* The bank statement reader ``GccBankReader`` and the currencies and IBANs (``iban_parts``) are in
  ``om_l10n_gcc_bank_statement``: a bank statement module depends on it, not on this module.
