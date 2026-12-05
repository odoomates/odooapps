==========================================
India - MSME Payments and Section 43B(h)
==========================================

Payments to micro, small and medium suppliers (MSMED Act 2006) and the year-end disallowance of section 43B(h)
of the Income-tax Act, for Odoo 20 Community with the Indian localization.

Vendors
=======

The Udyam data belongs to the enterprise, so it is kept on the PAN entity of the supplier (Indian - Accounting:
the PAN field of the vendor form, or Accounting, PAN Entity), next to the MSME/Udyam registration type and number
of Indian - Accounting:

* Udyam registration number checked (``UDYAM-XX-00-0000000``, upper case), activity (manufacturing, services,
  trading), registration date, valid from, Udyam certificate.

On the Invoicing tab of the supplier: the payment days agreed in writing with it (at most 45; 0 without a written
agreement). A supplier without a PAN entity is not an MSME.

Micro and small enterprises that are not traders are covered by the MSMED Act. Traders may register on Udyam, but
the Ministry of MSME limits their benefits to priority sector lending (office memorandum of 2 July 2021), so the
payment limit, the interest and section 43B(h) are not applied to them. Medium enterprises are not suppliers in
the sense of the Act either.

Vendor bills
============

* MSME due date (section 15): acceptance date + agreed days, at most 45 days; without agreement 15 days. The
  acceptance date is the bill date unless set on the bill (Other Info, MSME).
* Days overdue, paid on, paid within the limit or late.
* Warnings on the bill (due soon, overdue, payment terms beyond the limit) and in the payment window when the
  payment date is after the limit.
* Accounting, Reporting, MSME (India), MSME Dues: the open bills sorted by MSME due date.

Section 43B(h)
==============

One report per financial year (April-March). For each bill of the year still owed at 31 March: the part paid
after the year end within the limit stays deductible, the rest is disallowed and deducted in the year it is paid.
Payment before the due date of the return does not help (the first proviso of section 43B leaves out clause (h)).
Bills of earlier years disallowed then and paid in the year are listed as allowed this year. Excel export.

Interest on late payment
========================

Section 16: three times the RBI bank rate, compound interest with monthly rests from the day after the limit, on the
principal still unpaid each day. The bank rates are kept per period (Accounting settings, RBI Bank Rates). The
report computes the interest per bill up to a date; a draft journal entry can book what is not booked yet
(interest account and journal in the settings). The interest is not deductible for income tax (section 23).

MSME Form 1
===========

Half-yearly data (April-September, October-March) for the MCA return: dues to micro and small enterprises
outstanding more than 45 days after acceptance at the end of the period, with supplier, PAN, Udyam number, amount,
date due and the reason of the delay (kept on the bill for the next period). Excel export.

Notes to the accounts
=====================

``res.company._om_msme_schedule3_dues(date_to, date_from=None)`` returns the dues to micro and small enterprises
(read as the trade payables of the Schedule III statements of ``om_l10n_in_reports``) and the interest figures of section
22 of the MSMED Act.

Credits
=======

* Odoo Mates
