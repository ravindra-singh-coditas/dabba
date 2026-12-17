# Plan: Ops console

**Purpose.** Show Rahul's team what is about to go wrong while there is still time to fix it.

**Tasks:** T-21, T-22 in `tasks.md`

## In scope

- Live view of the day
- Alerts ordered by time left to act
- Manual reassign, credit and notes
- Finance view and export

## Out of scope

- Custom report builder
- A staff chat tool

## Requirements

- REQ-OPS-01: Operations learns about a problem before the customer calls. (Stated)
- REQ-OPS-02: One live view of the day replaces the WhatsApp groups. (Inferred)
- REQ-OPS-03: Operations can step in manually, for example to reassign a meal, without breaking a cook's limit or a diet rule. (Inferred)
- REQ-OPS-04: Every manual action records who did it, when and why. (Inferred)
- REQ-OPS-05: Finance can view and export the month's books. (Inferred)

## Main data

Alert, OpsAction, AuditLog

## Rules

- One cause creates one alert, however many customers it affects.
- Each alert states the deadline, who is affected and the next action.
- Staff cannot exceed a cook's limit or break a diet rule.
- Every manual action needs a reason.

## Build order

1. Live view
2. Alert rules
3. Manual actions and audit
4. Finance view

## Risks

- Too many alerts will push the team back to WhatsApp. Review the rules weekly at first.

## Test cases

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
