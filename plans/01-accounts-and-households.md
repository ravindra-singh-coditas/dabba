# Plan: Accounts and households

**Purpose.** Know who is eating, what they cannot eat, and where the food goes.

**Tasks:** T-02, T-03 in `tasks.md`

## In scope

- Phone sign-in and four roles
- Households with one payer and several members
- A diet profile for each member
- Saved addresses with a service-area check

## Out of scope

- Splitting the bill between flatmates
- Corporate accounts

## Requirements

- REQ-ACC-01: Provide separate experiences for customers, cooks, riders and Rahul's operations team. (Stated)
- REQ-ACC-02: A customer can save more than one delivery address. (Inferred)
- REQ-ACC-03: Flatmates or a family can share one subscription, with one person paying. (Stated)
- REQ-ACC-04: Record allergies and Jain preference for each person eating, not once per account. (Inferred)
- REQ-ACC-05: Each role sees only the data it needs. Riders never see payment data; cooks never see customer phone numbers. (Inferred)

## Main data

User, Household, Member, DietProfile, Address

## Rules

- Diet belongs to the member, not the account.
- Adding an allergy rechecks every future meal at once.
- A diet rule can never be overridden by staff.

## Build order

1. Sign-in and roles
2. Household and members
3. Diet profile and the recheck of future meals
4. Addresses and service area

## Risks

- Customers may skip the allergy question. Require an explicit "none".
- A household with mixed diets may need different dishes from one cook.

## Waiting on the client

- Q16: What do Dabba's legal and tax advisers require on food licensing (FSSAI), GST and personal data (DPDP Act)? Assuming: Store a licence number and expiry for each cook, and collect the minimum personal data. Tax treatment is not modelled until advised.

## Test cases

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
