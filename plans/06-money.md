# Plan: Money

**Purpose.** Account for every rupee, so the month closes without surprises.

**Tasks:** T-04, T-15, T-16, T-17 in `tasks.md`

## In scope

- Ledger
- Meal charges and commission
- Weekly payouts
- Refunds
- Provider matching and month-end close

## Out of scope

- Tax filing
- Replacing Dabba's accounting software

## Requirements

- REQ-MON-01: Every rupee that moves is recorded in a balanced ledger that is never edited. (Inferred)
- REQ-MON-02: A customer pays only for meals they actually receive. (Stated)
- REQ-MON-03: Dabba earns a commission on every meal. (Stated)
- REQ-MON-04: Cooks are paid weekly. (Stated)
- REQ-MON-05: The books tally at month end with no unexplained difference. (Stated)
- REQ-MON-06: Payment provider records are matched to the ledger daily. (Inferred)
- REQ-MON-07: Unused advance is refunded when a customer cancels. (Open)

## Main data

Account, JournalEntry, JournalLine, Payment, Payout, Refund, Period

## Rules

- Amounts are whole paise, never decimals.
- Entries are never edited; mistakes are reversed.
- An advance is money owed to the customer until the meal is delivered.
- Commission is rounded to the nearest paisa and the cook gets the rest.
- A closed month is locked.

## Build order

1. Ledger core
2. Meal posting
3. Payouts
4. Refunds and matching
5. Close and lock

## Risks

- GST treatment is not modelled (Q16) and could change the accounts.
- Opening balances from the pilot are known to be off, so they need sign-off.

## Waiting on the client

- Q6: What is the commission rate, and is it taken from the cook's price or added on top? Assuming: A percentage taken from the cook's price. Examples use 15% for arithmetic only.
- Q14: Are refunds paid in cash or kept as credit? Assuming: Skipped meals become credit against the next renewal. On cancellation, the unused balance returns to the original payment method.
- Q18: Which day are cooks paid, and for which week? Assuming: Monday to Sunday, paid the following Tuesday.
- Q21: Which payment provider will Dabba use? Assuming: Not chosen. The design needs UPI, refunds, signed webhooks and settlement reports.

## Test cases

### TC-MON-01: Ledger always balances

- Covers: REQ-MON-01
- Type and priority: Property, P0
- Given: 10,000 random sequences of payments, meals, skips, credits and payouts
- When: Each event is posted
- Then: Debits equal credits after every event, in whole paise

### TC-MON-02: Commission split and rounding

- Covers: REQ-MON-03
- Type and priority: Unit, P0
- Given: A price of Rs 99.99 at 15%
- When: The meal is delivered
- Then: Commission is Rs 15.00, the cook gets Rs 84.99, and the total is exactly Rs 99.99

### TC-MON-03: Undelivered meal is not charged

- Covers: REQ-MON-02
- Type and priority: Integration, P0
- Given: A prepaid meal of Rs 120
- When: It is never delivered
- Then: The customer's balance does not change

### TC-MON-04: Payout job runs twice

- Covers: REQ-MON-04, REQ-NFR-03
- Type and priority: Integration, P0
- Given: A cook is owed Rs 4,080
- When: The payout job runs twice
- Then: One payout of Rs 4,080 is sent

### TC-MON-05: Charges exceed earnings

- Covers: REQ-MON-04
- Type and priority: Integration, P1
- Given: A cook earned Rs 200 and owes Rs 300
- When: The weekly payout runs
- Then: Nothing is paid, Rs 100 carries forward, and no negative payout is created

### TC-MON-06: Month-end close

- Covers: REQ-MON-05
- Type and priority: E2E, P0
- Given: A seeded month with every type of transaction
- When: Finance closes the month
- Then: Advances, refunds, payouts, commission and bank totals tie to the paisa; the period is locked

### TC-MON-07: Provider and ledger disagree

- Covers: REQ-MON-06
- Type and priority: Integration, P0
- Given: The settlement report has a payment the ledger lacks
- When: Daily matching runs
- Then: The exact payment is listed as an exception, and the month cannot close until it is resolved

### TC-MON-08: Cancel mid-month

- Covers: REQ-MON-07
- Type and priority: Integration, P0
- Given: Rs 2,640 paid for 22 meals; 10 delivered; 12 left
- When: The customer cancels before the cutoff
- Then: Rs 1,440 is refunded to the original method, once
