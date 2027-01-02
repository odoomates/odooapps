============================
Preventive Maintenance Plans
============================

Plans that create the preventive maintenance requests of one equipment or of
all the equipment of a category, in time and only once.

Features
========

* **By date, by counter, or whichever comes first**: every number of days,
  weeks, months or years, or every number of hours, cycles or km. Counted from
  the last maintenance or on a fixed schedule.
* **Counters** per equipment, with readings by date and user. A counter that
  was replaced or reset goes on counting. The next due date is estimated from
  the average use of the last 90 days.
* **Requests** are created by a daily job some days before the due date, with
  the team, the technicians, the instructions, the checklist and the parts of
  the plan. There is never more than one open request per plan and equipment.
* **Warning** for the responsible, as an activity, before a maintenance is due.
* **Checklist** with ticks, values with limits and photos. A required step
  must be done before the request is done.
* **Schedule** as a list and a calendar, overdue list, history per equipment.
* **Work sheet** as PDF, to fill in by hand or with the results.

The other maintenance requests, and those that repeat, work as before.

Usage
=====

Create the plans in Maintenance > Maintenance > Maintenance Plans. The counters
are on the equipment form. To record a maintenance done before the plan was
used, open the line in Maintenance Schedule and enter it under Before This Plan.

Limits
======

* Done is the state Done of the request. Moving it to the stage Repaired does
  not close it for the plan.
* Cancelling a request skips its due date: the next one follows.
* Values out of limits are shown in red and do not block the request.
* Due dates that passed while a request was open are skipped.

Depends
=======
[maintenance] addons Odoo

Installation
============
- www.odoo.com/documentation/20.0/setup/install.html
- Install our custom addon

Credits
=======

Odoo Mates, odoomates@gmail.com
