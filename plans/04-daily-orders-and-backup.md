# Plan: Daily orders and backup cooks

**Purpose.** Turn subscriptions into tomorrow's meals, and cover for a cook who drops out.

**Tasks:** T-10, T-11 in `tasks.md`

## In scope

- Nightly order creation
- Final count for each cook
- Automatic backup
- Coverage check

## Out of scope

- Customers choosing their own backup cook
- Predicting dropouts

## Requirements

- REQ-ORD-01: Every active subscriber is guaranteed lunch every working day. (Stated)
- REQ-ORD-02: After the cutoff, each cook gets one final meal count for the next day. (Inferred)
- REQ-ORD-03: When a cook cannot cook, the system finds another cook automatically. (Stated)
- REQ-ORD-04: A backup meal must meet the diet of every person eating it and stay within the backup cook's limit. (Inferred)
- REQ-ORD-05: If no suitable backup exists, operations is alerted, the customer is told, and the meal is not charged. (Open)
- REQ-ORD-06: Keep standby capacity that cooks have agreed to in advance. (Open)

## Main data

MealOrder, Assignment, CoverageException

## Rules

- One order per member per day, enforced by the database.
- Backup selection checks, in order: diet, standby room, distance, then rating.
- A diet match is never relaxed.
- The customer pays the lower of the two cooks' prices. Dabba covers any difference.
- If no match exists, operations is alerted and the meal is not charged.

## Build order

1. Order job
2. Cook's final count
3. Standby and backup matching
4. Coverage check

## Risks

- A dropout after about 10:00 may be too late for any cook. Those go straight to operations.
- Standby is only as good as the number of cooks who agree to it, which depends on Q4.

## Waiting on the client

- Q3: When the lunch guarantee and a cook's limit collide, which wins? Assuming: The cook's limit always wins. Standby capacity makes a miss rare; if one happens, the meal is not charged. The poster wording may need to change.

## Test cases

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
