====================================================
France - Intrastat (EMEBI and VAT Summary Statement)
====================================================

User guide of the French Intrastat module (``om_l10n_fr_intrastat``) for Odoo 20. It adds the French rules
and the DEBWEB2 files to the Intrastat Reports module (``om_account_intrastat``); read the guide of that
module first for the commodity codes, products and invoices.

What France asks
================

Since 2022 the DEB (déclaration d'échanges de biens) is replaced by two declarations, both filed monthly on
DEBWEB2 (douane.gouv.fr):

* the **statistical survey** (EMEBI): only the companies the customs selected for the year answer it. They
  receive a letter (lettre-avis) saying for which flow (arrivals, dispatches or both). The answer is due every
  month, also for a month without trade ("mois sans réponse statistique", entered on DEBWEB2);
* the **VAT summary statement** (état récapitulatif TVA): every company with intra-EU supplies of goods to
  businesses files it for the month, from the first euro, with the VAT number of each customer.

Set up
======

1. Invoicing, Configuration, Settings, block **Intrastat**, **France: EMEBI and VAT summary on DEBWEB2**:

   * **Approval Number**: the number (4 letters or digits) your collection centre (CISD or DNSCE) gives when it
     allows you to send DTI+ files;
   * **SIRET** of the company (its first 9 digits must be the SIREN of the VAT number) and **EORI**;
   * **Declarant**: the company itself, or an agent filing for it; the agent needs its French VAT number and
     SIRET on its contact.

2. Same block, **Survey Years and Thresholds** (also Configuration, Intrastat, French EMEBI Years): one line per
   year. Tick **Survey of Arrivals** and/or **Survey of Dispatches** as in your lettre-avis. The thresholds
   (460,000 euros by default) are compared with the values of the year in your declarations: above one while
   the survey is not ticked, the declarations remind you to check your mail.

3. Set the **Mode of Transport** and, if your goods do not leave from the address of the company, the
   **Region** (the department) in the Intrastat defaults.

On the invoices
===============

Other Info, Intrastat group, for a company in France:

* **Régime (EMEBI / VAT Summary)**: leave empty to let the module choose; force it for special cases (26 for an
  invoice that only raises the value of earlier supplies, 19/29 for movements that are not acquisitions or
  supplies);
* **EMEBI Department**: the department the goods left or arrived at, when it is not the usual one;
* **Triangular Operation** (customer invoices): goods sent directly from another member state to your
  customer in a third member state; declared with régime 31 in the VAT summary statement only.

How the régime is chosen
========================

========== ================================================================ ======
Flow       Case                                                             Régime
========== ================================================================ ======
Arrivals   Nature 11, 12, 31, 32, 33 or 71 (acquisitions, transfers)         11
Arrivals   Other natures (returns, processing, building works, gifts...)    19
Dispatches Nature 11, 31, 32, 33 or 71 to a customer with a VAT number       21
Dispatches Nature 12 (distance sales), other natures, no VAT number          29
Dispatches Credit note deducted in the same flow                             25
Dispatches Invoice marked as a triangular operation                          31
========== ================================================================ ======

With the credit note choice "Deduct in the same flow", a vendor credit note is not declared (commercial
adjustments are not part of the survey and arrivals have no VAT summary statement). A dispatch of régime 29
with nature 12 to a customer without VAT number gets QN999999999999. For other customers without a VAT number
write QT999999999999 (a business not registered for VAT) or QV999999999999 (unknown) on the line.

Declarations
============

Invoicing, Reporting, Intrastat Declarations: compute the month for the dispatches and for the arrivals. The
lines show the **Régime** and the department in the **Region** column. A blue box says which French files are
due for the declaration; the warnings list what is missing (department, régime, lines under one euro, the
year and its survey).

Choose the format and **Export**:

* **France: DEBWEB2 XML, statistical survey (EMEBI)**: when the company is in the survey of the flow;
* **France: DEBWEB2 XML, VAT summary statement**: for the dispatches with régimes 21, 25, 26 or 31.

The file is checked first (company identifiers, codes, countries, origin, nature, transport, department,
customer VAT numbers, values); every problem is listed. The file is kept in the chatter. Upload it on DEBWEB2
in DTI+ mode, then **Mark as Done**.

Rounding
========

Values in whole euros, net mass in whole kilograms rounded to the nearest (0 under 500 g, 1 from 500 g to
1,499 g), supplementary units in whole units (1 between 0 and 1), as the notice of the customs says. Lines
that differ only by their incoterm are added up in the file.

Limits
======

* Stock transfers under a consignment contract (régimes 10 and 20 of the VAT summary statement) are not made
  from invoices: add such lines by hand in a manual file on DEBWEB2.
* The file holds original declarations only: corrections, replacements and months without trade are entered
  on DEBWEB2.
* Overseas departments are outside the survey; a company in Monaco is not handled.
