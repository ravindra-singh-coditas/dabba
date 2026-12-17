# Plan: Cooks, menu and capacity

**Purpose.** Let cooks run their own business, and never overload them.

**Tasks:** T-05, T-06, T-07, T-11 in `tasks.md`

## In scope

- Sign-up and approval
- Weekly menu with diet tags
- Price
- Daily meal limit and standby meals
- Can't-cook reporting

## Out of scope

- Recipe or ingredient management
- Dabba setting or capping prices

## Requirements

- REQ-COOK-01: A cook publishes a menu for the week. (Stated)
- REQ-COOK-02: A cook declares how many meals they can make each day. (Stated)
- REQ-COOK-03: The system never assigns a cook more meals than their declared limit, including when orders arrive at the same moment. (Stated)
- REQ-COOK-04: A cook sets and changes their own prices. Dabba does not control them. (Stated)
- REQ-COOK-05: A price change does not alter a month the customer has already paid for. (Open)
- REQ-COOK-06: Every dish is tagged with its allergens and whether it is Jain. (Inferred)
- REQ-COOK-07: A cook can report, in one step, that they cannot cook on a day. (Inferred)
- REQ-COOK-08: Operations approves a cook before they become visible to customers. (Inferred)

## Main data

Cook, MenuWeek, Dish, PriceVersion, CookDay (limit, reserved, standby)

## Rules

- Reserved plus standby never exceeds the limit.
- Reservation is a single database operation, so two buyers cannot both take the last meal.
- Lowering a limit below what is booked sends the excess to the backup process.
- Prices are versioned; an order keeps the price it was sold at.

## Build order

1. Approval
2. Menu and tags
3. Price versions
4. Limits and reservation
5. Can't-cook button

## Risks

- Cooks may overstate their limit. Compare it with what they actually deliver.
- Wrong allergen tags are a safety risk that software cannot detect alone.

## Waiting on the client

- Q3: When the lunch guarantee and a cook's limit collide, which wins? Assuming: The cook's limit always wins. Standby capacity makes a miss rare; if one happens, the meal is not charged. The poster wording may need to change.
- Q5: When does a cook's new price reach existing subscribers? Assuming: At their next renewal, with notice before they pay.
- Q16: What do Dabba's legal and tax advisers require on food licensing (FSSAI), GST and personal data (DPDP Act)? Assuming: Store a licence number and expiry for each cook, and collect the minimum personal data. Tax treatment is not modelled until advised.

## Test cases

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
