# Dabba: test cases

73 module and system tests, plus 6 end-to-end journeys. The same module tests appear in each file under `plans/`.

- **P0** (42): money, food safety, cook limits, privacy or lost meals. Any failure blocks release.
- **P1** (30): needed for launch.
- **P2** (1): can follow launch.

Examples use a Rs 120 meal and 15% commission, so the cook earns Rs 102 and Dabba Rs 18. The rate is for arithmetic only (Q6). Times are IST. Expected results that rest on an open question will change if the client answers differently.

## End-to-end journeys

### E2E-01: A normal month

A household of 3, one of them Jain, finds a cook, pays, skips one day, redirects another and renews. The renewal invoice is reduced by exactly the skipped meals.

Roles: Customer, cook, rider, finance

### E2E-02: The bad morning

At 07:00 a cook with 40 orders falls ill. 37 meals move to backups; 3 have no safe match. Operations sees one alert, the 3 customers are told and not charged, and every backup cook stays within their limit.

Roles: Cook, operations, customer

### E2E-03: The basement

A rider delivers 12 meals in an IT park with no signal, the phone restarts, and all 12 drops sync once when signal returns.

Roles: Rider, customer

### E2E-04: Who was late?

Two meals arrive late, one because of the kitchen and one because of the rider. Both customers are credited, each cost lands on the right party, and the cook wins a dispute over a third.

Roles: Customer, cook, rider, operations

### E2E-05: Closing the books

A month with every transaction type closes with a zero difference, and a deliberately missing payment blocks the close until it is resolved.

Roles: Finance

### E2E-06: The trial hunter

One person tries four sign-ups for a free trial. Only the first succeeds, while a real flatmate can still get theirs after review.

Roles: Customer, operations

## Accounts and households

### TC-ACC-01: Shared subscription has one payer

- Covers: REQ-ACC-03
- Type and priority: Integration, P1
- Given: Three flatmates in one household, A is the payer
- When: The monthly invoice is raised
- Then: A gets one invoice for 3 meals a day; B and C get none

### TC-ACC-02: One member's allergy protects the household

- Covers: REQ-ACC-04, REQ-COOK-06
- Type and priority: Integration, P0
- Given: B is allergic to peanuts; A and C are not
- When: The household picks a cook whose Tuesday dish contains peanuts
- Then: Tuesday is flagged unsafe for B and cannot be confirmed for B

### TC-ACC-03: Allergy added mid-month

- Covers: REQ-ACC-04
- Type and priority: Integration, P0
- Given: An active subscription with 10 future meals, 2 containing peanuts
- When: A member adds a peanut allergy
- Then: Both meals are flagged and replaced or credited; the other 8 do not change

### TC-ACC-04: Address outside the service area

- Covers: REQ-ACC-02
- Type and priority: Integration, P1
- Given: A customer with one valid address
- When: They save an address outside the service area
- Then: It is saved as not deliverable and cannot be chosen for a meal

### TC-ACC-05: Roles cannot read each other's data

- Covers: REQ-ACC-05
- Type and priority: Security, P0
- Given: A signed-in rider
- When: The rider requests a customer's wallet or another rider's route
- Then: The server returns 403 and no data

### TC-ACC-06: Each role lands in its own app

- Covers: REQ-ACC-01
- Type and priority: E2E, P1
- Given: One account per role
- When: Each signs in with a phone code
- Then: Each sees only their own home screen

## Cooks, menu and capacity

### TC-COOK-01: Last meal, two buyers

- Covers: REQ-COOK-03
- Type and priority: Concurrency, P0
- Given: A cook with limit 40 and 39 reserved
- When: Two customers confirm at the same instant
- Then: Exactly one succeeds; reserved is 40, never 41

### TC-COOK-02: Whole household or nothing

- Covers: REQ-COOK-03
- Type and priority: Concurrency, P0
- Given: A cook with 2 meals left
- When: A household of 3 subscribes
- Then: It is refused in full; reserved is unchanged

### TC-COOK-03: Cook lowers the limit below what is booked

- Covers: REQ-COOK-02
- Type and priority: Integration, P0
- Given: 30 meals booked for Thursday
- When: The cook sets Thursday's limit to 25
- Then: 5 meals go to the backup process; the cook's count becomes 25

### TC-COOK-04: Price rises mid-month

- Covers: REQ-COOK-05
- Type and priority: Integration, P0
- Given: A customer prepaid at Rs 120; the cook changes to Rs 140 on the 10th
- When: The remaining meals are delivered and the month renews
- Then: Remaining meals cost Rs 120; the renewal quote shows Rs 140 before payment

### TC-COOK-05: Untagged dish cannot be published

- Covers: REQ-COOK-06
- Type and priority: Unit, P0
- Given: A dish with no allergen declaration
- When: The cook publishes the menu
- Then: Publishing is blocked and the dish is named; "no allergens" must be chosen explicitly

### TC-COOK-06: Menu missing for next week

- Covers: REQ-COOK-01
- Type and priority: Integration, P1
- Given: No menu for next week by Friday 18:00
- When: The reminder job runs
- Then: The cook is reminded and operations gets a warning

### TC-COOK-07: Cook reports they cannot cook

- Covers: REQ-COOK-07
- Type and priority: E2E, P0
- Given: A cook with 30 orders today
- When: They tap "Can't cook today" at 07:00 and confirm
- Then: All 30 orders enter the backup process within 1 minute

### TC-COOK-08: Unapproved cook is hidden

- Covers: REQ-COOK-08
- Type and priority: Integration, P1
- Given: A cook awaiting approval
- When: A nearby customer searches
- Then: The cook does not appear and cannot be ordered from by direct link

### TC-COOK-09: Cook sets their own price

- Covers: REQ-COOK-04
- Type and priority: Integration, P1
- Given: An approved cook
- When: They set a new price
- Then: It is saved without approval and applies to new subscribers at once

## Subscriptions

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

## Daily orders and backup cooks

### TC-ORD-01: Order job runs twice

- Covers: REQ-ORD-02, REQ-NFR-03
- Type and priority: Integration, P0
- Given: 100 active meals for tomorrow
- When: The 20:05 job runs, crashes halfway and runs again
- Then: Exactly 100 orders exist

### TC-ORD-02: Backup respects diet and limit

- Covers: REQ-ORD-03, REQ-ORD-04
- Type and priority: Integration, P0
- Given: A cook drops out with 10 orders, 2 of them Jain; nearby standby is 8 regular and 2 Jain
- When: Reassignment runs
- Then: All 10 are placed, both Jain meals go to the Jain cook, and no limit is exceeded

### TC-ORD-03: No suitable backup

- Covers: REQ-ORD-05
- Type and priority: E2E, P0
- Given: A nut-allergic customer and no safe standby nearby
- When: Their cook drops out
- Then: Operations is alerted within 1 minute, the customer is told, and no charge is made

### TC-ORD-04: Never trade safety for the guarantee

- Covers: REQ-ORD-04
- Type and priority: Integration, P0
- Given: The only free cook has a peanut dish; the customer is allergic
- When: Reassignment runs
- Then: That cook is not used, even by an operations override

### TC-ORD-05: Backup cook also drops out

- Covers: REQ-ORD-03
- Type and priority: Integration, P0
- Given: Orders already moved from cook A to cook B
- When: B reports they cannot cook
- Then: The orders move again, never back to A, and the history shows both moves

### TC-ORD-06: Nobody is forgotten

- Covers: REQ-ORD-01
- Type and priority: Integration, P0
- Given: Every active subscription for the day
- When: The daily coverage check runs at 20:15 and 09:00
- Then: Each one has an order, a skip, a pause or an open alert; none has nothing

### TC-ORD-07: Standby is never double-used

- Covers: REQ-ORD-06
- Type and priority: Concurrency, P0
- Given: A cook with 5 standby meals
- When: Two dropouts each need 4 meals at the same time
- Then: At most 5 are taken from this cook; the rest go elsewhere or raise an alert

### TC-ORD-08: Cook sees the final count

- Covers: REQ-ORD-02
- Type and priority: E2E, P1
- Given: 28 meals after skips, 3 of them Jain
- When: The cook opens the app at 20:15
- Then: It shows 28 meals, 3 Jain, with allergy notes and no customer phone numbers

## Delivery and boxes

### TC-DEL-01: Drop marked with no network

- Covers: REQ-DEL-04
- Type and priority: Offline, P0
- Given: A rider in a basement, offline
- When: They mark 3 drops, the app is killed, and the phone reconnects an hour later
- Then: All 3 reach the server once each, with the original times

### TC-DEL-02: Reply lost after the server saved

- Covers: REQ-DEL-04, REQ-NFR-03
- Type and priority: Offline, P0
- Given: The server saved a drop but the reply never arrived
- When: The app retries 5 times
- Then: One delivery, one charge

### TC-DEL-03: Rider always knows the state

- Covers: REQ-DEL-05
- Type and priority: Offline, P0
- Given: The app is offline
- When: The rider marks a drop
- Then: Within 1 second it shows "Saved on phone", then "Received" after sync; the screen never blocks

### TC-DEL-04: Reception drop

- Covers: REQ-DEL-03
- Type and priority: E2E, P1
- Given: An office that stops riders at reception
- When: The rider chooses "Left at reception" and adds a photo or a name
- Then: The drop completes and the customer is told where it is

### TC-DEL-05: Several kitchens, one route

- Covers: REQ-DEL-01
- Type and priority: Integration, P1
- Given: 4 meals from 2 kitchens on one route
- When: The rider opens the route
- Then: Both pickups come before their own drops, with the right box count at each

### TC-DEL-06: Box goes out and comes back

- Covers: REQ-DEL-06
- Type and priority: Integration, P1
- Given: Box 118 is delivered on Monday
- When: The rider scans it back on Tuesday
- Then: It leaves the customer's outstanding list and shows as with the rider

### TC-DEL-07: Boxes pile up

- Covers: REQ-DEL-07
- Type and priority: Integration, P1
- Given: A customer holding 2 boxes
- When: A third is delivered with none returned, then a fourth and a fifth
- Then: A reminder is sent at 3 and operations is alerted at 5; nothing is charged

### TC-DEL-08: Phone clock is wrong

- Covers: REQ-DEL-08
- Type and priority: Unit, P1
- Given: A rider's phone runs 20 minutes fast
- When: They mark a drop offline
- Then: The time is corrected from the last known offset and labelled adjusted

### TC-DEL-09: Route at risk

- Covers: REQ-DEL-02, REQ-OPS-01
- Type and priority: Integration, P0
- Given: A route whose expected last drop is 13:10
- When: The estimate passes 13:00
- Then: Operations is alerted before 13:00

## Money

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

## Discovery and ratings

### TC-DISC-01: Nearby cooks only

- Covers: REQ-DISC-01
- Type and priority: Integration, P1
- Given: Cooks at 2 km and 30 km; service radius 5 km
- When: The customer searches
- Then: Only the 2 km cook appears

### TC-DISC-02: Diet and room are both required

- Covers: REQ-DISC-02
- Type and priority: Integration, P0
- Given: A household of 3 with one Jain member; one cook has no Jain option, another has 2 meals left
- When: They search
- Then: Neither cook is offered

### TC-DISC-03: New cook is visible

- Covers: REQ-DISC-05
- Type and priority: Integration, P1
- Given: 12 eligible cooks, 3 with no ratings
- When: The customer views the first 10 results
- Then: 2 of the 10 are new cooks, labelled as new

### TC-DISC-04: One perfect rating does not win

- Covers: REQ-DISC-04
- Type and priority: Unit, P1
- Given: Cook A has one 5-star rating; cook B averages 4.7 over 200
- When: Results are ranked
- Then: B ranks above A

### TC-DISC-05: Only real meals are rated

- Covers: REQ-DISC-03
- Type and priority: Integration, P1
- Given: A customer whose meal was skipped
- When: They try to rate it
- Then: It is refused; a delivered meal can be rated once

### TC-DISC-06: Rider delay does not hurt the cook

- Covers: REQ-DISC-03, REQ-PROMO-05
- Type and priority: Integration, P1
- Given: A late meal where the rider was at fault
- When: The customer gives 1 star for lateness
- Then: It counts towards delivery, not the cook's food score

## Trials, referrals and compensation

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

## Ops console

### TC-OPS-01: Cook has not confirmed

- Covers: REQ-OPS-01
- Type and priority: Integration, P0
- Given: A cook with 30 orders
- When: 08:30 passes with no confirmation
- Then: Operations is alerted by 08:31 with a call button and a reassign button

### TC-OPS-02: Late pickup

- Covers: REQ-OPS-01
- Type and priority: Integration, P0
- Given: A pickup due by 11:45
- When: 11:45 passes with no handover
- Then: An alert lists the affected customers and the expected delay

### TC-OPS-03: Override cannot break a limit

- Covers: REQ-OPS-03
- Type and priority: Security, P0
- Given: A cook at their limit
- When: Operations forces another order onto them
- Then: The server refuses; only the cook can raise the limit

### TC-OPS-04: Manual action is recorded

- Covers: REQ-OPS-04
- Type and priority: Integration, P1
- Given: Operations adds a goodwill credit
- When: They submit it without a reason, then with one
- Then: The first is refused; the second stores who, when, why and the amount

### TC-OPS-05: Finance export

- Covers: REQ-OPS-05
- Type and priority: Integration, P1
- Given: A closed month
- When: Finance exports the books
- Then: File totals equal the on-screen totals, and every row links to its source

### TC-OPS-06: Alerts do not flood the team

- Covers: REQ-OPS-02
- Type and priority: Integration, P1
- Given: One cook drops out, affecting 30 customers
- When: Alerts are raised
- Then: One alert with 30 meals appears, not 30 alerts

## Across the whole system

### TC-NFR-01: Launch load with headroom

- Covers: REQ-NFR-01
- Type and priority: Load, P1
- Given: 50 cooks and 6,000 meals in a day, 3 times launch volume
- When: The cutoff rush and the lunch peak are replayed
- Then: 95% of requests finish under 500 ms and the order job finishes within 5 minutes

### TC-NFR-02: Nothing sensitive in logs

- Covers: REQ-NFR-02
- Type and priority: Security, P0
- Given: A full subscribe, deliver and refund run
- When: The logs are scanned
- Then: No phone numbers, addresses, allergies or payment details are found

### TC-NFR-03: Every job is safe to repeat

- Covers: REQ-NFR-03
- Type and priority: Integration, P0
- Given: Each scheduled job in turn
- When: It is run twice for the same date
- Then: The database after the second run matches the first

## Coverage

| Requirement | Tests |
|---|---|
| REQ-ACC-01 | TC-ACC-06 |
| REQ-ACC-02 | TC-ACC-04 |
| REQ-ACC-03 | TC-ACC-01, TC-SUB-06 |
| REQ-ACC-04 | TC-ACC-02, TC-ACC-03 |
| REQ-ACC-05 | TC-ACC-05 |
| REQ-COOK-01 | TC-COOK-06 |
| REQ-COOK-02 | TC-COOK-03 |
| REQ-COOK-03 | TC-COOK-01, TC-COOK-02 |
| REQ-COOK-04 | TC-COOK-09 |
| REQ-COOK-05 | TC-COOK-04 |
| REQ-COOK-06 | TC-ACC-02, TC-COOK-05 |
| REQ-COOK-07 | TC-COOK-07 |
| REQ-COOK-08 | TC-COOK-08 |
| REQ-SUB-01 | TC-SUB-07, TC-SUB-08 |
| REQ-SUB-02 | TC-SUB-01, TC-SUB-06 |
| REQ-SUB-03 | TC-SUB-04 |
| REQ-SUB-04 | TC-SUB-05 |
| REQ-SUB-05 | TC-SUB-01 |
| REQ-SUB-06 | TC-SUB-02, TC-SUB-03 |
| REQ-SUB-07 | TC-SUB-09 |
| REQ-ORD-01 | TC-ORD-06 |
| REQ-ORD-02 | TC-ORD-01, TC-ORD-08 |
| REQ-ORD-03 | TC-ORD-02, TC-ORD-05 |
| REQ-ORD-04 | TC-ORD-02, TC-ORD-04 |
| REQ-ORD-05 | TC-ORD-03 |
| REQ-ORD-06 | TC-ORD-07 |
| REQ-DEL-01 | TC-DEL-05 |
| REQ-DEL-02 | TC-DEL-09 |
| REQ-DEL-03 | TC-DEL-04 |
| REQ-DEL-04 | TC-DEL-01, TC-DEL-02 |
| REQ-DEL-05 | TC-DEL-03 |
| REQ-DEL-06 | TC-DEL-06 |
| REQ-DEL-07 | TC-DEL-07 |
| REQ-DEL-08 | TC-DEL-08 |
| REQ-MON-01 | TC-MON-01 |
| REQ-MON-02 | TC-SUB-02, TC-MON-03 |
| REQ-MON-03 | TC-MON-02 |
| REQ-MON-04 | TC-MON-04, TC-MON-05 |
| REQ-MON-05 | TC-MON-06 |
| REQ-MON-06 | TC-MON-07 |
| REQ-MON-07 | TC-MON-08 |
| REQ-DISC-01 | TC-DISC-01 |
| REQ-DISC-02 | TC-DISC-02 |
| REQ-DISC-03 | TC-DISC-05, TC-DISC-06 |
| REQ-DISC-04 | TC-DISC-04 |
| REQ-DISC-05 | TC-DISC-03 |
| REQ-PROMO-01 | TC-PROMO-03 |
| REQ-PROMO-02 | TC-PROMO-01, TC-PROMO-02 |
| REQ-PROMO-03 | TC-PROMO-04 |
| REQ-PROMO-04 | TC-PROMO-05, TC-PROMO-09 |
| REQ-PROMO-05 | TC-DISC-06, TC-PROMO-05, TC-PROMO-06 |
| REQ-PROMO-06 | TC-PROMO-07, TC-PROMO-08 |
| REQ-OPS-01 | TC-DEL-09, TC-OPS-01, TC-OPS-02 |
| REQ-OPS-02 | TC-OPS-06 |
| REQ-OPS-03 | TC-OPS-03 |
| REQ-OPS-04 | TC-OPS-04 |
| REQ-OPS-05 | TC-OPS-05 |
| REQ-NFR-01 | TC-NFR-01 |
| REQ-NFR-02 | TC-NFR-02 |
| REQ-NFR-03 | TC-SUB-07, TC-ORD-01, TC-DEL-02, TC-MON-04, TC-NFR-03 |
