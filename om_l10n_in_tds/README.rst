==============================
India - TDS and TCS Compliance
==============================

Indian TDS and TCS on top of the withholding taxes of the Indian localization
of Odoo Community (``l10n_in``). The localization withholds TDS at the rate of
the tax when a bill is paid; this module adds the rules around it and the
quarterly compliance:

* **Thresholds** per section and financial year: single transaction, yearly
  aggregate and monthly limits, with the total of the year for the PAN of the
  deductee (all partners sharing the PAN). Crossing the yearly limit takes the
  TDS of the earlier bills left without it; purchase of goods is taxed on the
  part above the limit only, for buyers above the turnover limit.
* **Lower or nil deduction certificates** (section 197 of the Income-tax Act
  1961, section 395 of the Income-tax Act 2025): number, section, rate,
  validity and amount limit, with the amount used so far. Beyond the limit the
  normal rate applies.
* **Higher rate** when the PAN is missing or inoperative (twice the rate or
  20 %, 5 % for purchase of goods and e-commerce).
* Transporters with a declaration and deductees with a declaration of no
  deduction are kept out, with their reason code.
* **Challan register** (ITNS 281): BSR code, date of deposit, serial number,
  minor head, tax, surcharge, cess, interest, fee; the deductions paid by the
  challan, the unallocated balance and the payment entry of the deposit.
* **Quarterly statements**: deductee and challan rows of 26Q, 27Q and 27EQ up
  to the financial year 2025-26, Form No. 140, 144 and 143 from the tax year
  2026-27, with a text file in the layout of the File Validation Utility and
  an Excel file. The points to check before filing are listed.
* **Form 16A / 27D**: the certificates to receive from customers and to issue
  to vendors, quarter by quarter, with the amount in the books.
* **26AS / AIS reconciliation**: the TDS receivable in the books against the
  26AS text file or a 26AS / AIS spreadsheet, customer by customer (TAN):
  matched, difference, missing in 26AS, missing in the books.

The sections of both Acts are records with their statement codes and their
thresholds; the section of a statement row is chosen by date (the Income-tax
Act 2025 from 1 April 2026). Salary TDS (24Q / 138) is not covered.

How the TDS is set
==================

The TDS of a bill line is set from the rules (thresholds, certificate, PAN)
with the button *Apply TDS Rules* of the bill, or when the bill is confirmed
if the setting *TDS Rules* is *Apply when the bill is confirmed*. The amount
goes into the tax computation of the bill, so the withholding total of the
bill, the payment wizard and the payment entry all show it. A line changed
afterwards goes back to the rate of the tax until the rules are applied again.

Where
=====

* Invoicing > TDS / TCS: Quarterly Statements, Challans, Lower Deduction
  Certificates, Form 16A / 27D, Certificates to Track, 26AS / AIS
  Reconciliation.
* Invoicing > Configuration > TDS / TCS Sections: sections, statement codes and
  thresholds.
* Settings > Invoicing > Indian Integration: TDS rules, previous year turnover,
  deductor type, person responsible, interest and fee account.
* PAN: PAN status, transporter, declaration and certificates.

To check
========

The statement file follows the file formats published by Protean (26Q 7.8,
27Q 7.5, 27EQ 6.9; Form No. 140, 144 and 143 of 22 July 2026). Always validate
it with the File Validation Utility. Fields the books do not hold (nature of
remittance and country for non-residents, Form No. 121 numbers, cash
withdrawal amounts) are listed as points to complete in the Return Preparation
Utility. The thresholds of the Income-tax Act 2025 are those of the Finance Act
2025 carried over: check them every year.

Dependencies
============

* ``l10n_in``: the Indian charts of accounts, the TDS / TCS taxes and the PAN
  entities (with ``l10n_account_withholding_tax``).

Credits
=======

Odoo Mates, odoomates@gmail.com
