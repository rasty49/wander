# Data you can trust

## "Unknown" is a value

A missing opening time could be read as "closed", "open" or an error. Wander has a third state, `unknown`, and treats it differently from both. An unknown place is never planned, but it is shown with the reason. The same holds for prices and tickets.

The alternative, a default such as "probably open", would be invisible in the result. A traveller would find out at a locked door.

## Make wrong data hard to write

The catalogue is checked when it is loaded:

- An opening time or price without a source is rejected.
- A paid place without a price is rejected, and so is a free place with one.
- A period that closes before it opens is rejected.
- Unknown fields are rejected, so a typo cannot silently disappear.

Some rules follow from this. If a source is silent about public holidays, those days become `unknown`, not "normal hours".

## Checking data that people or models collected

The catalogue was researched by AI agents on official pages. That needs its own test:

1. Ten places with prices were drawn at random.
2. A second reader got only the addresses and questions, not our values. This avoids simple agreement.
3. Result: 10 of 10 opening times, 10 of 10 Mondays and 10 of 10 full prices matched. One student price was not clearly supported and was removed.

Ten correct answers out of ten do not prove that all 120 are right. With an error rate of 25 %, ten correct in a row would still happen in about 6 % of cases. So the catalogue shows its sources in the app, and every entry has a date.

## Separate facts from estimates

`visit_minutes` and walking times are our estimates. Opening times and prices are facts from a source. The code, the data format and the app keep them apart.
