# Plan: Trials, referrals and compensation

**Purpose.** Attract customers without being gamed, and put mistakes right fairly.

**Tasks:** T-19, T-20 in `tasks.md`

## In scope

- Trial, once per person
- Referral credit
- Compensation
- Fault and disputes

## Out of scope

- Coupons and discount codes
- Automatic penalties beyond the cost of the mistake

## Requirements

- REQ-PROMO-01: New customers get a free trial. (Stated)
- REQ-PROMO-02: A person can use the free trial only once. (Stated)
- REQ-PROMO-03: A customer who brings a friend gets a reward. (Open)
- REQ-PROMO-04: A customer is compensated fairly for a late, wrong or missing meal. (Stated)
- REQ-PROMO-05: Whoever caused the problem bears the cost. (Stated)
- REQ-PROMO-06: Fault is decided from recorded times, and the party charged can dispute it. (Inferred)

## Main data

TrialClaim, Referral, Incident, FaultDecision, Dispute

## Rules

- A trial is blocked by the same phone or payment method. A shared address only triggers a review.
- Kitchen delay is ready time minus slot. Rider delay is arrival minus slot, plus any extra travel time. The cost is split by minutes.
- If times are missing, Dabba bears the cost.
- A charge can be disputed for 48 hours and is reversed if upheld.

## Build order

1. Incident and compensation
2. Fault calculation
3. Disputes
4. Trial checks
5. Referrals, switched off

## Risks

- Charging individual riders may raise labour issues (Q8).
- Payment-method matching can miss someone using a new UPI ID.

## Waiting on the client

- Q7: How much compensation for late, wrong and missing meals? Assuming: Up to 45 minutes late: 25% of the meal price. Later than that, wrong or missing: 100%.
- Q8: Can riders be charged for mistakes? Are they employees, contractors or a partner company? Assuming: Record the rider's share but deduct nothing until Dabba confirms the terms. Cook charges come off the weekly payout.
- Q9: How long is the free trial? Assuming: One meal, for one person, once.
- Q10: What is the referral reward, and when is it earned? Assuming: Built but switched off. Examples use Rs 100 credit each, after the friend's fifth paid meal.

## Test cases

### TC-PROMO-01: Repeat trial is blocked

- Covers: REQ-PROMO-02
- Type and priority: Integration, P0
- Given: A person who used the trial
- When: They sign up with a new phone number but the same payment method
- Then: The trial is refused and a paid plan is offered

### TC-PROMO-02: Honest flatmate is not blocked

- Covers: REQ-PROMO-02
- Type and priority: Integration, P1
- Given: One flatmate has used the trial
- When: Another, with their own phone and payment method, asks at the same address
- Then: It goes to operations for review, not automatic refusal

### TC-PROMO-03: Trial is paid for by Dabba

- Covers: REQ-PROMO-01
- Type and priority: Integration, P1
- Given: A trial meal priced Rs 120
- When: It is delivered
- Then: The customer pays nothing, the cook earns Rs 102, and Dabba records Rs 102 as a promotion cost

### TC-PROMO-04: Referral is earned once

- Covers: REQ-PROMO-03
- Type and priority: Integration, P2
- Given: Referrals switched on; a friend joins by referral
- When: The friend receives their fifth paid meal, then a sixth
- Then: Each gets Rs 100 credit once; self-referral is refused

### TC-PROMO-05: Kitchen caused the delay

- Covers: REQ-PROMO-04, REQ-PROMO-05
- Type and priority: Integration, P0
- Given: Slot 11:30; rider arrived 11:28; food ready 12:05; travel took the planned 75 minutes; delivered 13:20; price Rs 120
- When: The meal is assessed
- Then: The customer gets Rs 30 credit, charged to the cook

### TC-PROMO-06: Both were late

- Covers: REQ-PROMO-05
- Type and priority: Unit, P0
- Given: Kitchen 10 minutes late, rider 30 minutes late, meal late, credit Rs 30
- When: Fault is calculated
- Then: The cook bears Rs 7.50 and the rider's share is Rs 22.50

### TC-PROMO-07: Times are missing

- Covers: REQ-PROMO-06
- Type and priority: Integration, P1
- Given: A late meal with no handover time
- When: Fault is calculated
- Then: Dabba bears the cost; nobody is blamed without evidence

### TC-PROMO-08: Cook disputes a charge

- Covers: REQ-PROMO-06
- Type and priority: Integration, P1
- Given: A Rs 30 charge raised yesterday
- When: The cook disputes it and operations agrees
- Then: A reversing entry restores Rs 30; the original entry stays

### TC-PROMO-09: Wrong meal

- Covers: REQ-PROMO-04
- Type and priority: Integration, P0
- Given: A Jain customer receives a non-Jain meal
- When: They report it
- Then: 100% credit, and a critical incident opens for operations
