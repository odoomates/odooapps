==============
CRM Reply Time
==============

Sets how fast leads get an answer, tells the salesperson before the limit and
the team leader after it, and reports the reply time by team and salesperson.

Features
========

* **Targets**: the first answer within so many working hours, and the next
  ones within so many. For every lead, or for some sales teams, tags, sources
  or priorities. The first target of the list that fits a lead counts.
* **Working hours** and timezone of the sales team, or of the company, without
  the public holidays.
* **Answers**: an email to the customer, written in Odoo or from the mailbox of
  the salesperson, and a call or a meeting marked as done. An internal note, a
  message to a colleague and an automatic message are no answers.
* **Pause**: the clock stops in the stages you choose, and when the lead is won,
  lost or archived. It goes on when the lead comes back.
* **Notices**: a message or an activity to the salesperson before the limit, and
  to the team leader after it, once each.
* **On the lead**: the due time and To Answer, Answer Soon, Late or Paused, in
  the pipeline, the lists and the filters.
* **Report**: average reply time and share in time, by team, salesperson,
  target and month.

Usage
=====

Create the targets in CRM > Configuration > Reply-time Targets. The working
hours are on the sales team. The leads that wait are in CRM > Sales > Waiting
for an Answer, the report in CRM > Reporting > Reply Times.

Good to know
============

* Leads imported from a file have no target, and neither have the leads that
  existed before the module was installed, until the customer writes again.
* An absence message of the customer starts no clock.
* For answers from a mailbox, the lead has to be among the recipients, as in a
  reply to an email of Odoo.

Credits
=======

Odoo Mates <odoomates@gmail.com>
