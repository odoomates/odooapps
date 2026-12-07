==============================
Kenya - Income Tax Withholding
==============================

The income tax a Kenyan company withholds from its payments, on the
withholding taxes of Odoo 20 Community (``l10n_account_withholding_tax``) and
the Kenyan localization (``l10n_ke``).

Features
========

* **Withholding taxes** at the rates published by KRA, each with the nature
  of the transaction: 5 % management, professional and training fees, 3 %
  contractual fees, 10 % rent of immovable property, 7.5 % residential rental
  income, 20 % management or professional fees paid to non-residents.
* **Withheld on payment**: put the tax on the lines of the vendor bill; when
  the bill is paid, the tax is withheld and credited to Withholding Tax
  Payable.
* **Withholding Register**: the tax withheld per payment, by nature of the
  transaction.
* **iTax withholding sheet** of a period (CSV): PIN and name of the
  withholdee, nature of the transaction, date of payment, invoice number,
  gross amount, rate, tax withheld; the withholdees without a KRA PIN are
  flagged.

The VAT withheld (2 %) stays in the Kenyan localization of Odoo Community.

UNCONFIRMED: the order of the columns of the sheet (not checked against a
bulk upload template of KRA) and the remittance deadline (KRA sources give
the 20th of the next month, and five working days after the deduction for
some payments since the Finance Act 2023).

Credits
=======

Odoo Mates, odoomates@gmail.com
