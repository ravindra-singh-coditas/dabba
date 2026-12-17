# Dabba: tasks

Building started on 17 December 2026 using the working assumptions. A ticked task is built and its tests pass. Tasks are in dependency order. There are no dates or estimates, because team size and launch date are unknown (Q17).

A task is done when its "Done when" line is true and all the tests on its "Tests" line pass. A few tests need features from later tasks, so they are listed where they can first run.

## Phase 0: Decide

- [ ] **T-00: Get answers to the open questions and sign-off on the documents**
  - Depends on: nothing
  - Done when: Q1 to Q7 are answered by the client; the rest are answered or accepted as assumptions

## Phase 1: Foundation

- [x] **T-01: Project skeleton, environments, scheduled-job framework and CI**
  - Depends on: T-00
  - Requirements: REQ-NFR-03
  - Tested later, once the features exist: TC-NFR-03 (in T-23)
  - Done when: Any job can be run twice for a date with the same result

- [ ] **T-02: Sign-in, four roles and access rules**
  - Depends on: T-01
  - Requirements: REQ-ACC-01, REQ-ACC-05
  - Tests: TC-ACC-06
  - Tested later, once the features exist: TC-ACC-05 (in T-15)
  - Done when: Every endpoint has a role check, denied by default
  - Built and tested. Still needs: an SMS provider; until then sign-in codes work only in test mode

- [x] **T-03: Households, members, diets and addresses**
  - Depends on: T-02
  - Requirements: REQ-ACC-02, REQ-ACC-03, REQ-ACC-04
  - Tests: TC-ACC-04
  - Tested later, once the features exist: TC-ACC-01 (in T-08), TC-ACC-02 (in T-08), TC-ACC-03 (in T-11)
  - Done when: A household with mixed diets can be created and edited

- [x] **T-04: Ledger core**
  - Depends on: T-01
  - Requirements: REQ-MON-01
  - Tests: TC-MON-01
  - Done when: Unbalanced or edited entries are rejected by the database itself

## Phase 2: Cooks

- [x] **T-05: Cook sign-up and approval**
  - Depends on: T-02
  - Requirements: REQ-COOK-08
  - Tested later, once the features exist: TC-COOK-08 (in T-18)
  - Done when: Only approved cooks are visible

- [x] **T-06: Weekly menu, allergen tags and prices**
  - Depends on: T-05
  - Requirements: REQ-COOK-01, REQ-COOK-04, REQ-COOK-05, REQ-COOK-06
  - Tests: TC-COOK-05
  - Tested later, once the features exist: TC-COOK-04 (in T-15), TC-COOK-06 (in T-21), TC-COOK-09 (in T-08)
  - Done when: A menu cannot be published with an untagged dish

- [x] **T-07: Daily limits and safe meal reservation**
  - Depends on: T-05
  - Requirements: REQ-COOK-02, REQ-COOK-03
  - Tests: TC-COOK-01, TC-COOK-02
  - Tested later, once the features exist: TC-COOK-03 (in T-11)
  - Done when: The concurrency tests pass 1,000 times in a row

## Phase 3: Subscriptions and daily orders

- [ ] **T-08: Subscribe and pay in advance**
  - Depends on: T-03, T-04, T-06, T-07
  - Requirements: REQ-SUB-01, REQ-SUB-07
  - Tests: TC-ACC-01, TC-ACC-02, TC-COOK-09, TC-SUB-07, TC-SUB-08, TC-SUB-09
  - Done when: A test payment starts exactly one subscription
  - Built and tested. Still needs: a payment provider (Q21); until then payments are simulated

- [x] **T-09: Skip, pause, redirect and the cutoff**
  - Depends on: T-08
  - Requirements: REQ-SUB-02, REQ-SUB-03, REQ-SUB-04, REQ-SUB-05, REQ-SUB-06
  - Tests: TC-SUB-01, TC-SUB-02, TC-SUB-03, TC-SUB-04, TC-SUB-05, TC-SUB-06
  - Done when: The cutoff and the allowance can be changed without a release

- [x] **T-10: Daily orders and the coverage check**
  - Depends on: T-09
  - Requirements: REQ-ORD-01, REQ-ORD-02
  - Tests: TC-ORD-01, TC-ORD-08
  - Tested later, once the features exist: TC-ORD-06 (in T-11)
  - Done when: No active subscriber is ever unaccounted for

- [x] **T-11: Can't-cook reporting, standby and automatic backup**
  - Depends on: T-10
  - Requirements: REQ-COOK-07, REQ-ORD-03, REQ-ORD-04, REQ-ORD-05, REQ-ORD-06
  - Tests: TC-ACC-03, TC-COOK-03, TC-COOK-07, TC-ORD-02, TC-ORD-05, TC-ORD-06, TC-ORD-07
  - Tested later, once the features exist: TC-ORD-03 (in T-21), TC-ORD-04 (in T-21)
  - Done when: A simulated 40-order dropout is fully reassigned or flagged, with no limit exceeded

## Phase 4: Delivery

- [x] **T-12: Routes, pickups, drops and delivery times**
  - Depends on: T-10
  - Requirements: REQ-DEL-01, REQ-DEL-02, REQ-DEL-03, REQ-DEL-08
  - Tests: TC-DEL-04, TC-DEL-05, TC-DEL-08
  - Tested later, once the features exist: TC-DEL-09 (in T-21)
  - Done when: A two-kitchen route can be completed end to end

- [ ] **T-13: Offline rider app**
  - Depends on: T-12
  - Requirements: REQ-DEL-04, REQ-DEL-05
  - Tests: TC-DEL-01, TC-DEL-03
  - Tested later, once the features exist: TC-DEL-02 (in T-15)
  - Done when: E2E-03 passes on a real low-cost Android phone
  - Built and tested. Still needs: a test on a real low-cost Android phone

- [x] **T-14: Box tracking**
  - Depends on: T-12
  - Requirements: REQ-DEL-06, REQ-DEL-07
  - Tests: TC-DEL-06
  - Tested later, once the features exist: TC-DEL-07 (in T-21)
  - Done when: Every box has a known last holder

## Phase 5: Money

- [x] **T-15: Meal charging and commission**
  - Depends on: T-04, T-12
  - Requirements: REQ-MON-02, REQ-MON-03
  - Tests: TC-ACC-05, TC-COOK-04, TC-DEL-02, TC-MON-02, TC-MON-03
  - Done when: Only delivered meals are charged

- [x] **T-16: Weekly cook payouts**
  - Depends on: T-15
  - Requirements: REQ-MON-04
  - Tests: TC-MON-04, TC-MON-05
  - Done when: A repeated run never pays twice

- [ ] **T-17: Refunds, provider matching and month-end close**
  - Depends on: T-16
  - Requirements: REQ-MON-05, REQ-MON-06, REQ-MON-07
  - Tests: TC-MON-07, TC-MON-08
  - Tested later, once the features exist: TC-MON-06 (in T-23)
  - Done when: Shatakshi signs off a sample month
  - Built and tested. Still needs: Shatakshi's sign-off on a sample month

## Phase 6: Growth and fairness

- [x] **T-18: Search, ratings and fair ranking**
  - Depends on: T-07, T-12
  - Requirements: REQ-DISC-01, REQ-DISC-02, REQ-DISC-03, REQ-DISC-04, REQ-DISC-05
  - Tests: TC-COOK-08, TC-DISC-01, TC-DISC-02, TC-DISC-03, TC-DISC-04, TC-DISC-05
  - Tested later, once the features exist: TC-DISC-06 (in T-19)
  - Done when: Ranking settings can be changed without a release

- [x] **T-19: Compensation, fault and disputes**
  - Depends on: T-15
  - Requirements: REQ-PROMO-04, REQ-PROMO-05, REQ-PROMO-06
  - Tests: TC-DISC-06, TC-PROMO-05, TC-PROMO-06, TC-PROMO-07, TC-PROMO-08, TC-PROMO-09
  - Done when: E2E-04 passes

- [x] **T-20: Free trial and referrals**
  - Depends on: T-15
  - Requirements: REQ-PROMO-01, REQ-PROMO-02, REQ-PROMO-03
  - Tests: TC-PROMO-01, TC-PROMO-03, TC-PROMO-04
  - Tested later, once the features exist: TC-PROMO-02 (in T-21)
  - Done when: A repeat trial is refused; referrals stay off until Q10 is answered

## Phase 7: Operations

- [ ] **T-21: Ops live view, alerts and manual actions**
  - Depends on: T-11, T-12
  - Requirements: REQ-OPS-01, REQ-OPS-02, REQ-OPS-03, REQ-OPS-04
  - Tests: TC-COOK-06, TC-ORD-03, TC-ORD-04, TC-DEL-07, TC-DEL-09, TC-PROMO-02, TC-OPS-01, TC-OPS-02, TC-OPS-03, TC-OPS-04, TC-OPS-06
  - Done when: E2E-02 and E2E-06 pass, and Rahul's team runs a simulated day without WhatsApp
  - Built and tested. Still needs: a simulated day with Rahul's team

- [x] **T-22: Finance view and export**
  - Depends on: T-17
  - Requirements: REQ-OPS-05
  - Tests: TC-OPS-05
  - Done when: The export ties to the closed month

## Phase 8: Launch readiness

- [ ] **T-23: Load, privacy and launch readiness**
  - Depends on: T-13, T-14, T-17, T-18, T-19, T-20, T-21, T-22
  - Requirements: REQ-NFR-01, REQ-NFR-02
  - Tests: TC-MON-06, TC-NFR-01, TC-NFR-02, TC-NFR-03
  - Done when: All P0 and P1 tests and all six end-to-end journeys pass, and pilot data is imported with agreed opening balances

  - Built and tested. Still needs: the pilot data import and agreed opening balances (Q20)