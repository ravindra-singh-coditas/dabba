# Plan: Subscriptions

**Purpose.** Make a prepaid month feel flexible without hurting the cook.

**Tasks:** T-08, T-09 in `tasks.md`

## In scope

- Monthly plan and advance payment
- Skip, partial skip and pause
- One-day redirect
- Cutoff and late-skip allowance
- Working-day calendar

## Out of scope

- Weekly or pay-per-meal plans
- Dinner or weekend meals

## Requirements

- REQ-SUB-01: A customer subscribes monthly and pays in advance. (Stated)
- REQ-SUB-02: A customer can skip a day. In a shared subscription, they can skip some of the meals. (Stated)
- REQ-SUB-03: A customer can pause for a date range. (Stated)
- REQ-SUB-04: A customer can send one day's meal to another saved address. (Stated)
- REQ-SUB-05: Changes are free up to a clear cutoff set before cooks go to market. (Open)
- REQ-SUB-06: Late skips are handled leniently, and the cook is not left paying for the ingredients. (Open)
- REQ-SUB-07: Meals are planned only on working days. (Inferred)

## Main data

Subscription, SubscriptionCycle, MealChange, HolidayCalendar

## Rules

- All times are in IST and decided by the server, not the phone.
- The invoice is working days x meals x price, minus available credit.
- Up to the cutoff, changes are free.
- From the cutoff to 08:00, a late skip uses the monthly allowance.
- After 08:00, or with no allowance left, the meal is sent and charged.

## Build order

1. Plan and checkout with a 10-minute capacity hold
2. Calendar
3. Skip, pause and redirect
4. Cutoff and allowance
5. Renewal

## Risks

- A redirect to a far address may break the rider's route; recheck the service area.
- The cutoff is the most visible rule in the product, so Q1 and Q2 should be settled first.

## Waiting on the client

- Q1: What is the cutoff for free changes? Assuming: 20:00 the evening before.
- Q2: How many late skips do we allow, and who pays the cook? Assuming: Two per subscription per calendar month, until 08:00 on the day. Dabba pays the cook. After that the meal is still sent, or redirected, and charged.
- Q12: Which days are working days? Which holidays apply? Assuming: Monday to Friday, minus a holiday list that operations maintains.

## Test cases

### TC-SUB-01: Either side of the cutoff

- Covers: REQ-SUB-05, REQ-SUB-02
- Type and priority: Unit, P0
- Given: Cutoff 20:00 IST
- When: Skips arrive at 19:59:59, 20:00:00 and 20:00:01
- Then: The first two are free; the third follows the late-skip rule

### TC-SUB-02: Late skip within the allowance

- Covers: REQ-SUB-06, REQ-MON-02
- Type and priority: Integration, P0
- Given: No late skips used; meal price Rs 120
- When: The customer skips at 06:30 the same day
- Then: The customer is not charged, the cook earns Rs 102, and Dabba bears Rs 102

### TC-SUB-03: Late skip allowance used up

- Covers: REQ-SUB-06
- Type and priority: Integration, P0
- Given: Two late skips used this month
- When: The customer tries a third at 06:30
- Then: It is refused with the reason, and redirecting the meal is offered instead

### TC-SUB-04: Pause across a weekend

- Covers: REQ-SUB-03
- Type and priority: Integration, P1
- Given: An active weekday subscription
- When: The customer pauses Thursday to the next Tuesday
- Then: 4 meals are credited; Saturday and Sunday are not counted

### TC-SUB-05: Redirect for one day only

- Covers: REQ-SUB-04
- Type and priority: Integration, P1
- Given: Home office A, other office B
- When: The customer redirects Wednesday to B before the cutoff
- Then: Wednesday goes to B; Thursday goes to A

### TC-SUB-06: Skip one meal of three

- Covers: REQ-SUB-02, REQ-ACC-03
- Type and priority: Integration, P1
- Given: A household of 3
- When: One member skips tomorrow
- Then: 2 meals are cooked, the correct person's diet is dropped, and 1 meal is credited

### TC-SUB-07: Payment confirmation arrives twice

- Covers: REQ-SUB-01, REQ-NFR-03
- Type and priority: Integration, P0
- Given: A pending subscription
- When: The provider sends the same confirmation twice
- Then: The subscription starts once and the advance is recorded once

### TC-SUB-08: Payment fails

- Covers: REQ-SUB-01
- Type and priority: Integration, P0
- Given: Capacity held for 10 minutes during checkout
- When: Payment fails or times out
- Then: No subscription starts and the held capacity is released

### TC-SUB-09: Holiday added after payment

- Covers: REQ-SUB-07
- Type and priority: Unit, P1
- Given: A paid month with 22 working days
- When: Operations marks one future day a holiday
- Then: 21 meals are planned and 1 is credited
