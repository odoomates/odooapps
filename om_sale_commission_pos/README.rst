=================================
Sales Commissions - Point of Sale
=================================

Commissions on Point of Sale orders in Odoo 20 Community: links Sales
Commissions with Point of Sale and is installed automatically with both.

* **Sales basis**: the paid and posted POS orders count at the order date with
  the sales orders, from the Sales Analysis: untaxed, after discounts, in the
  currency of the company. Refunds count as negative sales, in the period of
  the refund.
* **Invoices and Payments bases**: an invoiced POS order counts with its
  invoice. With **Include POS Orders** on the plan, the orders that are not
  invoiced count too, at the order date: they are paid at the till. An order
  invoiced after its commission was approved is taken back and counts with its
  invoice, so every sale counts once.
* **Salesperson**: when the shop logs in with employees, the user of the
  employee on the order earns the commission, not the user of the till; an
  employee without a user gives no salesperson commission (the order still
  counts for the sales team). Without employees, the user of the order.
* **Sales team**: the sales team of the order.
* **Refunds** of an order already approved or paid take back the commission at
  its original rate, like the credit notes of invoices.
* **Margin**: the cost the Point of Sale stores on each order line when the
  session is closed, or the cost of the product while the session is open.
* A link to the POS order on each commission line.

Credits
=======

* Odoo Mates
