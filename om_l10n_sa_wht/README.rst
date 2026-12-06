===================================
Saudi Arabia - Withholding Tax
===================================

Withholding tax on payments to non-residents, on top of the withholding taxes
of the Saudi localization of Odoo Community (``l10n_sa``,
``l10n_account_withholding_tax``); no new tax engine:

* **monthly WHT return** per company and month of payment, one line per payee
  and category (rent, air tickets and freight, technical and consulting
  services, dividends, interest and insurance, royalties, management fees,
  other payments) from the tax grids of the Withholding Return of ``l10n_sa``:
  taxes withheld from the payment and grossed-up taxes borne by the payer
  (due when paid); due the 10th of the next month; figures changed by hand
  are kept when the return is computed again;
* the payment to ZATCA linked to the return, with an **estimate of the late
  payment fine** (1 % of the unpaid tax per 30 days or part, for information);
* **checks**: payee in Saudi Arabia, payee without country or tax number, the
  same product under two categories, withholding on bills not paid yet, a
  treaty certificate expired at payment;
* **annual WHT statement** per payee and category, compared with the filed
  monthly returns, due 120 days after the year end (60 for a partnership);
* **certificates** for the payees, per month or per payment, in PDF;
* **treaty (DTA) rates** per country and category, applied on the bills of a
  payee with a valid tax residency certificate (number and validity on the
  partner): the amount withheld is reduced, the tax is unchanged.

Where
=====

Accounting > Reporting > Saudi Arabia > WHT Returns, Annual WHT Statements,
WHT Certificates; Accounting > Configuration > Saudi Arabia > WHT Treaty
Rates.

Limits and points not confirmed
===============================

* Rates are those of the taxes of ``l10n_sa`` (ZATCA General WHT Guideline,
  May 2026). Land transport inside the Kingdom has no tax of its own in
  ``l10n_sa`` (it falls in "other payments").
* The treaty rates are entered by you per country and category: check the
  agreement and the ZATCA circular on treaty relief.
* The fine is an estimate; ZATCA computes the fine.

Credits
=======

Odoo Mates, odoomates@gmail.com
