=============================
UAE - E-Invoicing (PINT AE)
=============================

User guide of ``om_l10n_ae_einvoice`` for Odoo 17.

1. What it does
===============

The UAE e-invoicing system uses the Peppol network: the seller's Accredited Service Provider (ASP) sends the
e-invoice to the buyer's ASP and reports it to the Federal Tax Authority. The e-invoice is an XML file in the
PINT AE format. This module makes that file from the posted invoices and credit notes, and reads the PINT AE
files of your suppliers. Sending the file is done by your ASP.

2. Before the first invoice
===========================

Company
-------

* **TRN** in the Tax ID field of the company (15 digits, for example ``100123456700003``).
* **Address**: street, city and the emirate as state.
* On the contact of the company, Invoicing tab, section UAE E-Invoicing: the **Trade Licence** and the
  **Licence Issuing Authority**. A government entity uses its Cabinet Decision instead; a person, the Emirates ID
  or a passport with its issuing country.

Customers
---------

* **TRN** and **address with the emirate** for a customer in the UAE.
* A customer in the UAE without TRN needs a registration number (trade licence, Emirates ID, passport) instead,
  in the same UAE E-Invoicing section.
* A customer abroad needs a street, a city and a state or region.
* A customer in the UAE with a TRN gets **UAE (Peppol PINT AE)** as e-invoice format on its Invoicing tab (it can
  be chosen for any customer): Send & Print then attaches the PINT AE file to the email.

Taxes
-----

The taxes of the UAE chart get their category by themselves. The UAE chart of Odoo 17 has no out of scope tax:
for out of scope sales, create a sales tax at 0 % with the **Tax Category Code** O (Accounting, Configuration,
Taxes, the tax, Advanced Options). For each **exempt** tax used on sales, set the **Tax Exemption Reason Code** in
the same place:

===========  ========================================
Code         Exempt supply
===========  ========================================
DL8.46.1     Financial services
DL8.46.2     Residential buildings
DL8.46.3     Bare land
DL8.46.4     Local passenger transport
===========  ========================================

3. Make the file
================

Post the invoice, then click **PINT AE XML**. The invoice is checked; when something is missing, a message lists
it. Otherwise the file is created, kept on the invoice and downloaded. Clicking again downloads the same file.

For several invoices, select them in the list and choose **Actions, Download PINT AE XML**: all files come in one
ZIP.

Transaction types
-----------------

The **UAE E-Invoicing** tab of the invoice holds the transaction types. Tick those that apply before making the
file; they cannot be changed afterwards.

========================  ================================================================
Type                      What it needs
========================  ================================================================
Free Trade Zone           The Beneficiary ID
Deemed Supply             Nothing more: the buyer's endpoint is the predefined one
Summary Invoice           The invoicing period
Continuous Supply         Nothing more
Disclosed Agent Billing   The Principal TRN
Supply through E-commerce The delivery address (street, city, state)
Export                    The delivery address; ticked by itself for a customer abroad
========================  ================================================================

Credit notes
------------

Choose the **Credit Note Reason** of the credit note. The preceding invoice is given in the file, except for a
volume discount, which has none.

Other currencies
----------------

An invoice in US dollars or another currency gets the exchange rate of the invoice, the VAT total and the invoice
total in AED.

4. Supplier files
=================

Drop the PINT AE file on the list of the vendor bills, or use Upload. The bill is created with the supplier, the
lines and the taxes of the file.

5. Limits
=========

* The file is not sent: hand it to your ASP.
* Profit margin scheme, self-billing and sales under the reverse charge are refused.
* The checks in Odoo cover the main PINT AE rules; your ASP validates the file against all of them.
