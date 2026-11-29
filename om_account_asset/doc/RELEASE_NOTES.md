## Module <om_account_asset>

#### 29.11.2026
#### Version 17.0.1.5.0
##### FIX
- A year of the degressive method is a fiscal year of the company: the factor
  depreciates the value left on the first day of each fiscal year, spread over
  its periods. A line weighs its months (its days with the computation based
  on days), a first prorata line its part of the month, and a line running over
  the end of a fiscal year takes its share of each year. A first or last fiscal
  year shorter than twelve months depreciates for its months only. Years used
  to run twelve months from the start of the depreciation.
- Degressive Year on the categories and the assets: Fiscal Year (the default)
  or 12 Months from the Asset Date, the way it was computed before.
- Periods of a year or more work as before.
- Upgrade: back up the database, then upgrade the module
  (`odoo-bin -c <your config> -d <your database> -u om_account_asset --stop-after-init`).
  Existing assets are not recomputed: each running degressive asset with
  periods shorter than a year gets a note. To compute its lines not posted yet
  by fiscal year, press Compute Depreciation: the posted lines stay as they are
  and what the current fiscal year has left is spread evenly over its remaining
  periods. A change of the value or of the duration computes the lines again
  too. To keep the twelve months, set Degressive Year to 12 Months from the
  Asset Date.

#### 15.11.2023
#### Version 17.0.1.0
##### ADD
- initial release
