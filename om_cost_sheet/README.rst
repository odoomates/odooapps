===========================
Cost Sheet and Job Estimate
===========================

Works out what a job costs and its selling price before the quotation: the
materials, the labour, the machines, the subcontracting, the overheads and the
margin. Sales > Orders > Cost Sheets.

Configuration
=============

* **Users** (Settings > Users, section Cost Sheets): *User* sees the costs and
  prepares the cost sheets; *Administrator* also approves the low margins and
  edits the templates. Other salespeople see the quotations only.
* **Minimum margin** (Sales > Configuration > Settings, Cost Sheets): a cost
  sheet or a quantity break with a lower margin waits for an administrator. The
  *Approver* gets an activity. With 0, only a sale at a loss is asked.
* **Templates** (Sales > Configuration > Cost Sheet Templates): the usual lines,
  overheads and margin of a kind of job. *Save as Template* is in the actions of
  a cost sheet.

Calculation
===========

* **Lines**: the quantity is *Per Unit*, *Per Job* (once, whatever the quantity)
  or *Per Batch* (for each batch started: 100 units by 8 are 13 batches). The
  wastage is added to it: 5% on 100 is 105. The cost is this quantity by the unit
  cost, rounded to the currency.
* **Unit cost**: the cost of the product when it is chosen. *Update Costs* takes
  the costs of the products again, on a draft.
* **Overheads**, in their order: a percentage of the direct cost, of one kind of
  cost, or of the direct cost and the overheads above; an amount per labour or
  machine hour (the lines of that type in a unit of time); per unit; or fixed.
* **Price**: *Markup on Cost* is cost x (1 + rate), *Margin on Price* is
  cost / (1 - rate), *Fixed Price* is the one you enter. The price per unit is
  rounded to the decimals of *Product Price*, without taxes.
* **Quantity breaks** do the same for other quantities.

The costs are in the currency of the company.

Status
======

*Confirm* approves the cost sheet, or asks for the approval. An approved cost
sheet cannot be changed: *Set to Draft* before it has a quotation, *New Revision*
after. The earlier revision is archived and kept.

*Create Quotation* makes a quotation, or adds a line to one of the customer that
is not confirmed, for the quantity of the cost sheet or one of its breaks. The
price is converted to the currency of the quotation and includes the taxes its
prices include. With the margins of Odoo, the estimated cost is the unit cost of
the line.

Nothing is written on the products, the stock or the accounts.
