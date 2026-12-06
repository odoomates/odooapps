=======================================================
United Kingdom - MTD VAT Submission (your own HMRC app)
=======================================================

Submit the UK VAT returns of **United Kingdom - VAT Return**
(``om_l10n_uk_vat``) to HMRC under Making Tax Digital, through the HMRC VAT
(MTD) API, with the HMRC application that **you** register on the HMRC
Developer Hub. No credentials of Odoo Mates are used or shipped: the client ID
and secret are yours, entered in Odoo, and the secret and the tokens are
stored encrypted.

Features
========

* **Connection** per company, sandbox or production: OAuth 2.0 with the
  redirect back to Odoo, the access token refreshed when it expires or is
  revoked, disconnect at any time.
* **Obligations**: open and fulfilled VAT obligations retrieved from HMRC; a
  return is created from an obligation with its period and period key.
* **Submission**: the 9 boxes sent as HMRC takes them (boxes 6 to 9 in whole
  pounds, box 5 positive) after the legal declaration, the checks and a test
  that the books did not change; the HMRC receipt (form bundle number,
  processing date, payment indicator) is kept and the return is marked as
  filed.
* **View return**: the return as HMRC holds it.
* **Liabilities and payments** of a period.
* **Fraud prevention headers** of a web application via server, collected
  from the browser of the user who submits.
* Only accounting administrators can connect and submit.

Setting up
==========

1. Register an application on the HMRC Developer Hub, subscribe it to the VAT
   (MTD) API and add the Redirect URI shown in Odoo.
2. Accounting > Settings > HMRC Connection: choose sandbox or production,
   enter the client ID and secret, and **Connect**.
3. Production credentials are given by HMRC to each application after its
   checks: use the sandbox until then.

Where
=====

Accounting > Reporting > United Kingdom: VAT Obligations, VAT Liabilities and
Payments; the buttons Submit to HMRC and View at HMRC on the VAT return.

Credits
=======

Odoo Mates, odoomates@gmail.com
