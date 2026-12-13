=====================================================
France - Intrastat (EMEBI and VAT Summary Statement)
=====================================================

The French layer of the Intrastat Reports module (``om_account_intrastat``) for Odoo 20 Community: the
two monthly declarations filed on the DEBWEB2 online service of the French customs, which replaced the DEB
(déclaration d'échanges de biens) in 2022:

* the answer to the **statistical survey** on intra-EU trade in goods (EMEBI), due by the companies the
  customs selected for the year (letter "lettre-avis"), for their arrivals and/or dispatches, every month;
* the **VAT summary statement** (état récapitulatif TVA) of the intra-EU supplies of goods to businesses,
  due every month with such supplies, from the first euro, with the VAT number of each customer.

It depends on ``om_account_intrastat`` and France - Accounting (``l10n_fr_account``). The French rules apply
to companies in France with a French chart of accounts; other companies keep the generic declaration.

Features
========

* **Régime codes** on every declaration line, from the flow, the nature of transaction, the credit notes and
  the VAT number of the customer:

  * arrivals: 11 (intra-EU acquisition: natures 11, 12, 31, 32, 33, 71) or 19 (other arrivals: returns,
    processing, building works, gifts...);
  * dispatches: 21 (exempt intra-EU supply or transfer of own goods to a customer or branch with a VAT
    number), 29 (other dispatches: distance sales, returns, processing, customers without VAT number), 25 for
    the credit notes deducted from the dispatches (positive value, VAT summary statement only), 31 for an
    invoice marked as a triangular operation (VAT summary statement only);
  * the régime can be forced per invoice (e.g. 26 for an invoice that only raises the value of earlier
    supplies).

* **Credit notes**: with "Deduct in the same flow", a customer credit note is a line of régime 25 of its own
  (not deducted from the survey, as the customs ask for commercial adjustments) and a vendor credit note is
  left out (arrivals have no VAT summary statement). "Declare as a return" gives régimes 19/29 with nature 21.
* **Department** of the goods (Region column): the department set on the invoice, else the warehouse of the
  sale or purchase order (when Sales/Purchase with Inventory are installed), else the Intrastat region of the
  company, else the postal code of the company (Corsica is 20).
* **Private customers**: a dispatch of régime 29 with nature 12 to a customer without VAT number gets the
  code QN999999999999 the customs ask for.
* **Declarant** in the Intrastat settings: the DEBWEB2 approval number for DTI+ files, the SIRET and EORI of
  the company, and an agent (third-party declarant) filing for the company under its own VAT number and SIRET.
* **French EMEBI Years** (Configuration, Intrastat): per company and year, whether the company is in the survey
  of arrivals and of dispatches, and a threshold per flow (460,000 euros by default). The values of the year
  are added up from the declarations; above the threshold without the survey ticked, the declarations warn
  you to check your mail from the customs. The survey file is refused while the survey is not ticked.
* **Checks** before a French file: euro, French VAT number and SIRET of the company (SIREN equal), approval
  number, agent data, 8-digit commodity codes, partner country, country of origin (both flows), nature of
  transaction codes of the survey, mode of transport, mainland department, VAT number of the customer
  (dispatches), supplementary units, positive values. All problems are listed at once.
* **Files**: two new export formats on the declaration, DTI+ XML files of DEBWEB2 (root ``INSTAT``):

  * "France: DEBWEB2 XML, statistical survey (EMEBI)": declaration type 1, the lines of régimes 11/19 or
    21/29 added up by commodity code, country, origin, customer VAT number, régime, nature, transport and
    department; values in whole euros, mass in whole kilograms (0 under 500 g), supplementary units in whole
    units (1 between 0 and 1); lines under one euro are left out;
  * "France: DEBWEB2 XML, VAT summary statement": declaration type 4, flow D, one item per customer VAT number
    and régime (21, 25, 26, 31) with its value.

  Each file gets a new 6-digit declaration number and is kept in the chatter of the declaration. The CSV and
  Excel exports of the generic module get a Régime column.

Format
======

The XML follows the published description "Service en ligne DEBWEB2022 : description des échanges DTI+ en
XML" (v1.3.9, February 2022) and its XSD. Points not shown in an example of the customs and to check with your
collection centre on the first files: the items of a VAT summary statement (type 4) carry only the value, the
customer VAT number and the régime; the supplementary unit code (``SUCode``) and the 9th character of the
nomenclature are not written; a net mass under 500 g is written 0. The file holds original declarations only:
corrections, replacements and months without trade are entered on DEBWEB2 itself.

Usage
=====

* Invoicing, Configuration, Settings, Intrastat: set the approval number, the SIRET and the declarant.
* Configuration, Intrastat, French EMEBI Years: create the year, tick the surveys of your lettre-avis.
* Invoicing, Reporting, Intrastat Declarations: compute the month for each flow, check the warnings, choose
  the French format and Export, then upload the file on DEBWEB2 (DTI+ mode).

Credits
=======

Odoo Mates, odoomates@gmail.com
