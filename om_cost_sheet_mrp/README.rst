============================
Cost Sheet for Manufacturing
============================

Bills of materials for the cost sheets. Installed by itself with *Cost Sheet and
Job Estimate* and the Manufacturing app.

Load Bill of Materials
======================

On a draft cost sheet with a product. The lines loaded before are replaced, those
entered by hand stay.

* Components: their quantity for one unit. Kits are always detailed; the
  sub-assemblies are taken at the cost of their product, or detailed with *Detail
  Sub-assemblies*. A sub-assembly with by-products keeps its product cost.
* Operations: the setup and the cleanup of the work center once per job, and the
  duration for each cycle started, with the capacity and the efficiency of the
  work center.
* The extra cost of the bill of materials, and the cost share of its by-products
  as a negative overhead.

Create Bill of Materials
========================

A new bill of materials for the quantity of the cost sheet:

* the products, with their wastage, as components;
* the lines with a work center (column *Work Center*) as operations;
* the other direct costs as the extra cost per unit.

The overheads and the margin are not part of it. A material without a product has
to get one first.
