======================
Germany - DATEV Export
======================

User guide of ``om_l10n_de_datev`` for Odoo 20.

1. Settings
===========

Accounting, Settings, **DATEV**:

* **Consultant number** (Beraternummer) and **client number** (Mandantennummer) given by the tax adviser.
* **Account length** (Sachkontenlänge): 4 for the standard SKR03 / SKR04; personal accounts have one digit more.
* **Personal accounts for customers and vendors**: one DATEV account per partner for the open item list.
* **Lock exported batches** (Festschreibung): used for locked periods only.
* **DATEV automatic accounts** (Automatikkonten): the accounts that compute the tax by themselves in the client's
  chart at DATEV; ask the tax adviser.

2. Export
=========

1. Lock the period in Odoo (lock date), as GoBD asks before the transfer.
2. Accounting, Reporting, Germany, **DATEV Export**: choose the company, the period and the content (bookings,
   customers and vendors, account labels, or all), the character set.
3. **Export**: the checks are listed (errors stop the export, warnings are for review), then download the CSV
   file or the ZIP and send it to the tax adviser.

An open period can be exported for a preview with **Export an Open Period**; such batches are never locked in
DATEV.

3. Personal accounts
====================

The first export gives every customer and vendor of the period the next free DATEV personal account (customers
from 10000, vendors from 70000 for a four-digit chart). The numbers stay on the partner (Accounting tab) and can
be changed there, for example to take over the numbers already used at the tax adviser.
