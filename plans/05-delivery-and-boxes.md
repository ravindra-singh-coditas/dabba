# Plan: Delivery and boxes

**Purpose.** Get lunch there on time, prove it arrived, and get the box back.

**Tasks:** T-12, T-13, T-14 in `tasks.md`

## In scope

- Multi-kitchen routes
- Pickup and drop recording
- Reception drops
- Full offline use
- Box tracking

## Out of scope

- Automatic route optimisation at launch; operations assigns routes
- Live map for customers

## Requirements

- REQ-DEL-01: A rider's route can include pickups from several kitchens. (Stated)
- REQ-DEL-02: Meals arrive before lunch. (Stated)
- REQ-DEL-03: A rider can complete a drop at reception when an office does not allow them further. (Stated)
- REQ-DEL-04: A rider can mark a drop with no network. It syncs later and counts once. (Stated)
- REQ-DEL-05: The rider can always see whether a drop is saved on the phone or received by the server. (Stated)
- REQ-DEL-06: Track every steel box from kitchen to customer and back. (Stated)
- REQ-DEL-07: Follow up on boxes that are not returned. (Open)
- REQ-DEL-08: Record when the meal was ready, when the rider arrived, and when it was handed over. (Inferred)

## Main data

Route, Stop, DeliveryEvent, Box, BoxMovement

## Rules

- Every action is saved on the phone first, then sent.
- Each action has its own ID, so repeats count once.
- The screen shows either "Saved on phone" or "Received".
- Kitchen-ready, rider-arrived and handover times are all recorded.
- A box always has exactly one current holder.

## Build order

1. Routes and stops
2. Events and times
3. Offline queue and sync
4. Box scanning

## Risks

- Low-cost phones may stop background sync. Test on real devices.
- Scanning adds seconds to each stop, so allow a manual count too.

## Waiting on the client

- Q11: Do customers pay a deposit or a charge for lost boxes? Assuming: No charge. Remind at 3 boxes outstanding and alert operations at 5.
- Q13: What exactly does "before lunch" mean? Assuming: Pickups by 11:45, delivery between 12:00 and 13:00. Late means after 13:00.

## Test cases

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
