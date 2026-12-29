===================
Production Schedule
===================

Plan the work orders and the manufacturing orders on a Gantt, on the working
hours of the work centers.

Schedule
========

*Manufacturing > Planning > Work Order Schedule* shows the planned work orders by
work center, by manufacturing order or by product, from a day to a month. Closed
hours, time off and blocked periods are greyed, and the bar under each work center
shows its planned hours against its open hours.

* Drag a bar to move it in time, or to another work center: the one of the
  operation or one of its alternatives. The expected duration is kept, or computed
  again for the new work center. Drag its edges to change the expected duration.
* When other planned work orders come after the moved one, they can move with it.
* Started and finished work orders cannot move.
* Ctrl + click on several bars to replan or unplan them at once.
* *Orders to Plan* lists the orders that are not planned yet. Plan them in one
  click, backwards from their deadline if needed, or drag an order or one of its
  operations to the schedule.

Scheduling conflicts, broken dependencies, components missing at the planned start
and late orders are shown on the bars and are available as filters.

*Manufacturing > Planning > Manufacturing Order Schedule* shows the orders
themselves.

If somebody else planned a work order differently since the schedule was opened, it
is not overwritten: the schedule is refreshed and asks to check again.

Work Center Load
================

*Manufacturing > Planning > Work Center Load* shows the planned and the available
hours of each work center by day or by week, the overloaded periods, the late work
orders, and for the last month the OEE and the time lost by reason.

Configuration
=============

Enable *Work Orders* in the settings of Manufacturing. The working hours and the
alternative work centers are those of the work centers.
