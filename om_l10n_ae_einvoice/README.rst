=============================
UAE - E-Invoicing (PINT AE)
=============================

This module creates the e-invoices of the United Arab Emirates as XML files in
the PINT AE format (Peppol International invoice, UAE specialisation, UBL 2.1)
on Odoo 17 Community Edition, and reads the PINT AE files received from
suppliers. It is built on the UBL export of Odoo Community
(``account_edi_ubl_cii``), as the other PINT localizations of Odoo 17
(Singapore, Malaysia, Japan, Australia and New Zealand).

The module makes the file only. Sending it to the buyer through an Accredited
Service Provider (ASP) of the UAE network is not part of it: hand the file to
your ASP, or upload it in its portal.

Features
========

* **File on the invoice**: the PINT AE XML button of a posted customer invoice
  or credit note checks the invoice, creates the file, keeps it on the invoice
  and downloads it. A file once created is kept as it is: it is the file that
  was handed over.
* **Several invoices**: select them in the list, Actions, Download PINT AE XML:
  the missing files are created after all invoices are checked, and all files
  come in one ZIP.
* **Send & Print**: a customer in the UAE with a TRN gets the format "UAE
  (Peppol PINT AE)" on the Invoicing tab (also the customers already there when
  the module is installed, unless they have another format); with it, Send &
  Print attaches the PINT AE file.
* **Import**: a PINT AE file dropped on the vendor bills (or the customer
  invoices) is read as a UBL invoice: supplier, lines, taxes, amounts.
* **Header**: unique identifier (UUID) that never changes, transaction type
  flags (free trade zone, deemed supply, summary, continuous supply, disclosed
  agent, e-commerce, export), invoicing period, credit note reason and
  preceding invoice.
* **Parties**: TRN and TIN, endpoint on the UAE scheme (0235), the predefined
  endpoints for deemed supplies, buyers without TIN and exports, emirate codes
  (AUH, DXB, SHJ, UAQ, FUJ, AJM, RAK), trade licence, Emirates ID, passport or
  Cabinet Decision with the issuing authority.
* **Amounts in AED**: on an invoice in another currency, the exchange rate, the
  VAT total in AED and the invoice total in AED; on each line, the amount
  including VAT and the VAT in AED.
* **Taxes**: the taxes of the UAE chart of accounts get their PINT AE category
  (standard rate S, zero rated Z, exempt E, reverse charge AE) at the
  installation, for the companies already there and the new ones. A category
  set by hand is kept. The UAE chart of Odoo 17 has no out of scope tax: create
  one at 0 % with the Tax Category Code O. The exemption reason codes DL8.46.1
  to DL8.46.4 are added to the taxes.
* **Out of scope documents**: an invoice with only exempt and out of scope
  lines, or from a company without TRN, is issued with type 480 (credit note
  81).
* **Checks** before a file is made: TRN (15 digits, starting with 1 and ending
  with 03) and TIN, registration and issuing authority, addresses and emirates,
  the details each transaction type needs, credit note reason and preceding
  invoice, tax categories and rates.

Not supported
=============

* Sending and receiving through an ASP, and the reporting to the Federal Tax
  Authority that the ASP does.
* Profit margin scheme invoices, self-billing, and sales under the reverse
  charge (category AE on a customer invoice): the file is refused with a
  message.
* Validation against the official PINT AE rules files: the module checks the
  rules listed above in Odoo; the full validation is done by the ASP.

Points not confirmed
====================

These points follow the PINT AE documentation (v1.1.3) where it is clear, and
the official examples where the documentation leaves room. They will be
adjusted when the authority or the ASPs publish more:

* The TIN of a company with a TRN is taken as the first 10 digits of its TRN,
  as in the official examples, unless a UAE endpoint (0235) of 10 digits is set
  on the partner.
* The line amounts including VAT and the line VAT (BTAE-10 and BTAE-08) are
  given in AED, as the semantic model says; one official example gives them
  in the invoice currency.
* The invoice total in AED (BTAE-20) is written as a plain amount.
* A buyer in the UAE without TIN gets the predefined endpoint 9900000098 and
  is identified by its registration number.
* The layout of the trade licence, Emirates ID, passport and Cabinet Decision
  numbers is not checked.

Installation
============

Install it from the Apps on a database with a UAE company (UAE localization
``l10n_ae``). It needs the UBL/CII modules of Odoo (``account_edi_ubl_cii`` and
its tax extension ``account_edi_ubl_cii_tax_extension``), installed with it.

Configuration
=============

* **Company**: TRN, address with the emirate as state, and on the company's
  contact (Invoicing tab, UAE E-Invoicing) the Trade Licence (or Cabinet
  Decision, Emirates ID or passport) with the Licence Issuing Authority.
* **Customers**: TRN, address with the emirate; a customer in the UAE without
  TRN needs a registration number. The format "UAE (Peppol PINT AE)" on the
  Invoicing tab makes Send & Print attach the file.
* **Exempt taxes**: set the Tax Exemption Reason Code (DL8.46.x) on each
  exempt tax used on customer invoices.
* **Out of scope sales**: create a sales tax at 0 % with the Tax Category Code
  O (Advanced Options of the tax).

Usage
=====

Post the invoice, fill in the UAE E-Invoicing tab when a transaction type
applies (export is ticked by itself for a customer abroad), and click PINT AE
XML. For a credit note, choose the Credit Note Reason first.

Credits
=======

Contributors
------------

* Odoo Mates <odoomates@gmail.com>

Author & Maintainer
-------------------

This module is maintained by the Odoo Mates
