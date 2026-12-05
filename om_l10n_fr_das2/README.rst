=========================================================
France - DAS2 Declaration (Fees, Commissions, Royalties)
=========================================================

The yearly DAS2 declaration of France ("déclaration des honoraires",
articles 240 and 241 of the French tax code): the fees, commissions,
brokerage, rebates, attendance fees, copyright and inventor royalties paid to
third parties during the calendar year, per beneficiary, on top of the French
localization of Odoo Community (``l10n_fr_account``).

* **Partners**: a DAS2 type (column of the declaration), the profession and
  an option to leave a partner out; the SIRET is the one of the French
  localization.
* **Declaration per year**: the sums paid in the year on the chosen expense
  accounts (622100, 622200, 622600, 622800 and 651600 proposed), with VAT:
  the payments of the vendor bills booked on these accounts (only the share of
  the fee lines of a bill), payments registered without a journal entry, and
  the expenses paid directly from a bank or cash journal. Credit notes are not
  payments; refunds received from a beneficiary reduce its sums.
* **Threshold**: a beneficiary is declared when the sums paid to it are above
  the threshold (2,400 euros per year and per beneficiary in the notice of the
  DGFiP, editable on the declaration). The beneficiaries left out are counted.
* **Editable**: every beneficiary can be changed or added by hand
  (allowances and refunds, benefits in kind, withholding tax, net VAT on
  copyright); edited lines are kept when the declaration is computed again.
* **Checks**: SIRET of the company and of the beneficiaries (14 digits, check
  digit), names, postal code and city, street, profession, negative or missing
  amounts; errors block the file, warnings are listed.
* **File**: the fixed-width text file of the TD/bilateral procedure of the
  DGFiP (records 010, 020, 210, 300, 310 of 672 characters, fees only, type 1
  or 4), with the name ``DSAL_<year>_<SIREN>_<order>_<timestamp>.txt``.
  Compress (gzip) and encrypt it with the key of the DGFiP as its guide
  explains, then send it from the professional space on impots.gouv.fr
  (Tiers déclarants).
* **Summary**: a PDF of the beneficiaries and the totals as declared, in
  whole euros.

Where
=====

Accounting > Reporting > DAS2 France (DGFiP): Declarations, Beneficiaries.
The partner fields are on the Invoicing tab of the partner form.

Notes
=====

* The year is the calendar year of the payments, also for a company whose
  fiscal year ends on another date.
* The fees paid by the branches of the company are declared under the SIRET
  of the company.
* Foreign beneficiaries get the default country code 99999 (Monaco 99138,
  Andorra 99130) and their address as given; French addresses are split into
  number, repetition index, street type (FANTOIR codes) and street name.

Credits
=======

Odoo Mates, odoomates@gmail.com
