=======================================================
United Kingdom - MTD VAT Submission (your own HMRC app)
=======================================================

User guide of ``om_l10n_uk_mtd`` for Odoo 20.

1. Your HMRC application
========================

Making Tax Digital software talks to HMRC with an application registered on the HMRC Developer Hub. This module
uses yours:

1. Create an account on the HMRC Developer Hub and add an application (sandbox first).
2. Subscribe it to the **VAT (MTD)** API.
3. Copy its **client ID** and **client secret**.
4. In Odoo, Accounting, Settings, **HMRC Connection**: the page shows the **Redirect URI** to add to the
   application on the Developer Hub.

Production credentials are given by HMRC after the checks of your application; use the sandbox until then.

2. Connect
==========

In the HMRC Connection of the company, choose **Sandbox** or **Production**, enter the client ID and secret and
click **Connect**. HMRC asks you to sign in with the Government Gateway account of the business and to grant
the access; you come back to Odoo connected. The secret and the tokens are stored encrypted; the access token is
refreshed by itself. **Disconnect** removes them.

3. Obligations
==============

Accounting, Reporting, United Kingdom, **VAT Obligations**, **Retrieve from HMRC**: the open and fulfilled
obligations with their period key and due date. **Create Return** on an open obligation creates the VAT return
of its period with the period key.

4. Submit
=========

On the computed VAT return:

1. Run the checks and review the errors.
2. **Submit to HMRC**: read the legal declaration and accept it. The return is sent only if the checks have no
   unreviewed error and the books did not change since the computation.
3. HMRC answers with a receipt: the form bundle number becomes the reference of the return, which is marked as
   filed. **Close Taxes** posts the tax closing entry as usual.

**View at HMRC** shows the return as HMRC holds it. A refused submission keeps the return in draft with the
answer of HMRC.

5. Liabilities and payments
===========================

**VAT Liabilities and Payments**, **Retrieve from HMRC** for a period: what HMRC says is due and what was paid.

6. Fraud prevention headers
===========================

HMRC requires headers about the device and the connection of the user who submits. They are collected from the
browser when you submit; **Test Headers** in the connection checks them against the HMRC sandbox.
