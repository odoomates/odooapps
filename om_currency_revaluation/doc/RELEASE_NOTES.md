## Module <om_currency_revaluation>

#### 29.11.2026
#### Version 1.0.5
##### FIX
- a revaluation date in a locked period is refused: the adjustment and its reversal would not follow each other

#### 29.11.2026
#### Version 1.0.4
##### FIX
- the revaluation opens and shows the gains and losses without any setup: the journal and the accounts are
  only needed to post the entry, and default to the exchange difference journal and accounts of the company

#### 17.09.2026
#### Version 1.0.0
##### ADD
- initial release: revalue the open foreign currency balances at the rate of a chosen date, post the
  unrealized gain or loss as one adjustment entry and reverse it in the next period
