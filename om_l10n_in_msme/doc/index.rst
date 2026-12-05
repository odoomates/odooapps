==========================================
India - MSME Payments and Section 43B(h)
==========================================

Setup
=====

1. Install the module (it needs Indian - Accounting and the Schedule III statements, ``om_l10n_in_reports``).
2. Accounting, Configuration, Settings, Indian Integration, MSME Payments: warning days, interest account and
   journal, RBI bank rates.
3. On the PAN entity of each MSME supplier (PAN field of the vendor form, or Accounting, PAN Entity): MSME/Udyam
   registration type and number, activity, registration date, valid from, certificate. A supplier without a PAN
   entity is not an MSME. On the supplier (Invoicing tab): agreed payment days.

Daily use
=========

* Vendor bills show the MSME due date (Other Info, MSME); set the acceptance date when the goods or services were
  accepted after the bill date.
* A red banner shows an overdue MSME bill, a yellow one a bill due within the warning days or payment terms beyond
  the limit. The payment window warns when the payment date is after the limit.
* Accounting, Reporting, MSME (India), MSME Dues lists the open bills by due date.

Year end and returns
====================

* Section 43B(h): New, financial year ending (2026 = FY 2025-26), Compute. Compute again after the payments of
  April and May; Mark as Done when the return is prepared. "List Excluded Suppliers" shows the dues to medium
  enterprises and traders for the auditor.
* Interest on Late Payment: New, interest up to, Compute; Create Journal Entry books the interest not booked yet
  against the payables of the suppliers (draft entry).
* MSME Form 1: New, year and half, Compute, type the reasons of the delay, Excel.

Rules used
==========

* Payment limit (MSMED Act s.15 and s.2(b)): agreed days counted from acceptance, never more than 45; without a
  written agreement, payment is due before the day following 15 days from acceptance (acceptance + 15 days is
  the last day).
* Interest (s.16): from the day after the limit to the day of payment, on the unpaid principal; each monthly rest
  carries the monthly rate (annual rate / 12, pro rata of the days of a rest still running), and the interest of
  a completed rest is added to the base of the next.
* Section 43B(h) applies from the financial year 2023-24 to micro and small enterprises that are not traders.
* Form 1 (order of 22 January 2019): dues outstanding beyond 45 days from acceptance at the end of the half year.

Check with your tax adviser: amounts are the bill totals with GST (the deductible part is yours to determine),
the exclusion of traders rests on the Ministry of MSME office memorandum of 2 July 2021, and the RBI bank rates
shipped with the module must be completed at each change of the rate.
