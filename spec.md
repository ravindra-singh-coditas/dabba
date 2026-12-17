# Dabba: specification

Status: draft. It describes how the system behaves; `requirement.md` says why, and `design.html` shows the structure. A value marked with a question number, such as (Q1), is a working assumption. Those values are settings that can change without a release.

## 1. The day's schedule

All times are IST and decided by the server.

| Time | What happens |
|---|---|
| 20:00, day before | Cutoff. A request received at exactly 20:00:00 still counts as on time (Q1). |
| 20:05 | Orders are created for the next working day. |
| 20:15 | Cooks see their final count. The first coverage check runs. |
| 08:00 | Late skips close (Q2). |
| 08:30 | Cooks must have confirmed they are cooking. If not, operations is alerted. |
| 09:00 | Second coverage check. |
| 11:45 | Last pickup (Q13). |
| 12:00 to 13:00 | Delivery. After 13:00 a meal is late (Q13). |

## 2. Settings

| Setting | Assumed value | Question |
|---|---|---|
| Free-change cutoff | 20:00, day before | Q1 |
| Late skips per subscription per calendar month | 2 | Q2 |
| Late-skip deadline | 08:00, same day | Q2 |
| Commission | 15%, for examples only | Q6 |
| Credit, up to 45 minutes late | 25% | Q7 |
| Credit, over 45 minutes late, wrong or missing | 100% | Q7 |
| Dispute window | 48 hours | Q8 |
| Referral reward | Off | Q10 |
| Box reminder / operations alert | 3 / 5 outstanding | Q11 |
| Working days | Monday to Friday, minus holidays | Q12 |
| New-cook places | 2 in every 10 results, under 20 ratings | Q15 |
| Payout | Monday to Sunday, paid Tuesday | Q18 |
| Checkout capacity hold | 10 minutes | Our choice |
| Service radius | 5 km | Our choice |

## 3. States

### Subscription

`pending_payment` → `active` → `ended`

- `pending_payment` → `expired` if payment fails or the 10-minute hold runs out. Held capacity is released.
- `active` ↔ `paused` for a date range. Pausing credits only working days.
- `active` or `paused` → `cancelled`. Unused advance is refunded (Q14).

### Meal order

`planned` → `confirmed` → `ready` → `picked_up` → `delivered`

| From | To | When |
|---|---|---|
| `planned`, `confirmed` | `skipped` | Skip accepted |
| `planned`, `confirmed` | `needs_backup` | Cook drops out or lowers their limit |
| `needs_backup` | `confirmed` | Backup found |
| `needs_backup` | `unfulfilled` | No safe match; not charged |
| `ready`, `picked_up` | `missing` | Never arrived; not charged |

`delivered`, `skipped`, `unfulfilled` and `missing` are final. A wrong or late meal stays `delivered` and gets an incident.

## 4. Rules

### 4.1 Cook limit

- `reserved + standby <= limit`, enforced by the database.
- One statement reserves seats: raise `reserved` only if there is room for the whole order. If no row changes, the order is refused.
- A subscription reserves every working day in its month, in one transaction.
- Skipped and paused meals free room that only same-day backup can use. It is not sold to new subscribers, because the customer will return.
- Standby is capacity the cook has agreed to in advance. Using it moves meals from `standby` to `reserved`.
- Operations cannot exceed a limit. Only the cook can raise it.

### 4.2 Diet

- Each dish declares its allergens or an explicit "none", and whether it is Jain.
- A meal is allowed only if the dish has none of the person's allergens, and is Jain when the person requires it.
- This is checked when subscribing, when a menu or diet changes, when orders are created, and when a backup is chosen.
- Nobody can override it. Dabba cannot guarantee that a home kitchen is free from traces, and the customer must see that clearly.

### 4.3 Skips

1. Up to 20:00 the day before: accepted, credited, no cost to the cook.
2. After that and before 08:00, with allowance left: accepted and credited. Dabba pays the cook's share and earns no commission.
3. Otherwise: refused with the reason. The customer can redirect the meal if the rider has not set out, and it is charged as normal.

A partial skip uses one allowance, however many meals it covers.

### 4.4 Backup

For each affected meal, hardest diets first:

1. Keep cooks who pass the diet rule.
2. Keep those with standby or freed room.
3. Keep those close enough to meet the delivery window.
4. Choose the nearest, then the best rated.

Seats are matched across all affected meals together, so someone with many options never takes the only seat that suits someone else.

Cooks who already dropped out that day are excluded. If nobody is left, the meal becomes `unfulfilled`, operations is alerted within a minute, and the customer is told.

The customer pays the lower of the original and backup price. The backup cook earns their own price minus commission. Dabba covers any difference.

### 4.5 Offline drops

- The app saves each action on the phone before anything else and shows "Saved on phone".
- Each action carries a unique ID made on the phone. The server ignores an ID it has already seen and returns the original result.
- After the server confirms, the app shows "Received".
- The server stores both the phone's time and its own. It corrects the phone's time using the last known clock difference and marks it as adjusted.
- Missing signal never blocks the next drop.
- If operations has marked a meal missing and a saved drop arrives later, the drop wins and the missing-meal entries are reversed.

### 4.6 Fault and compensation

Compensation applies only if the meal reached the customer late, wrong or not at all.

- Kitchen delay **K** = ready time minus pickup slot, or zero.
- Rider delay **R** = arrival at kitchen minus pickup slot, or zero.
- Travel overrun **X** = actual minus planned travel time, or zero.
- Cook's share of the cost = K / (K + R + X). The rider's share is the rest.
- If a needed time is missing, or all three are zero, Dabba pays.
- Operations can mark an outside cause, such as a road closure. Dabba then pays.

Example: K = 10, R = 30, X = 0 and a Rs 30 credit. The cook bears Rs 7.50 and the rider's share is Rs 22.50.

A wrong dish is the kitchen's cost unless box scans show the rider swapped it. The rider's share is recorded but not deducted from pay (Q8).

### 4.7 Free trial

- One meal, once per person (Q9).
- The customer confirms a payment method, but is not charged.
- Refused if the phone number or payment method has been used for a trial.
- Sent to operations for review if only the address matches, because flatmates are genuine customers.

### 4.8 Ranking

A cook's score starts half a star below the platform average and moves to their own average as ratings arrive. One perfect rating therefore cannot beat a long good record. Customers see the plain average. New cooks do not compete on score: they take turns in the places kept for them (Q15).

### 4.9 Late payments

If payment arrives after the 10-minute hold has expired, the booking is gone and the payment is refunded in full.

## 5. Money

Amounts are whole paise. Every event posts one balanced journal entry. Entries are never edited, only reversed.

Accounts: customer advance (owed to customers), cook payable (owed to cooks), rider recoverable, commission, goodwill cost, promotion cost, gateway clearing, gateway fees, bank.

Examples use a Rs 120 meal: commission Rs 18, cook's share Rs 102.

| Event | Debit | Credit |
|---|---|---|
| Customer pays Rs 2,640 for 22 meals | Gateway clearing 2,640 | Customer advance 2,640 |
| Provider settles, keeping a Rs 50 fee | Bank 2,590; gateway fees 50 | Gateway clearing 2,640 |
| Meal delivered | Customer advance 120 | Cook payable 102; commission 18 |
| Skip before cutoff | No entry; the advance stays with the customer | |
| Late skip within allowance | Goodwill cost 102 | Cook payable 102 |
| Late by up to 45 minutes, cook's fault | Cook payable 30 | Customer advance 30 |
| Late by up to 45 minutes, rider's fault | Rider recoverable 30 | Customer advance 30 |
| Wrong meal, cook's fault, 100% credit | Cook payable 102; commission 18 | Customer advance 120 |
| Meal lost by the rider after pickup | Rider recoverable 102 | Cook payable 102 |
| Backup cook charges Rs 140 | Customer advance 120; goodwill cost 20 | Cook payable 119; commission 21 |
| Free trial meal | Promotion cost 102 | Cook payable 102 |
| Cook paid weekly | Cook payable 4,080 | Bank 4,080 |
| Cancelled with 12 meals left | Customer advance 1,440 | Gateway clearing 1,440 |

- When a meal is credited in full, Dabba also gives up its commission.
- A lost meal is never charged, so the customer needs no separate credit.
- Commission is rounded to the nearest paisa, with halves rounded up. The cook receives the remainder.
- A negative cook balance carries forward. The system never sends a negative payout.

### Month-end close

A month can be locked only when all of these are true:

1. Total debits equal total credits.
2. The customer advance account equals the sum of individual customer balances.
3. The cook payable account equals the sum of individual cook balances.
4. Bank and provider records match the ledger, with no open exceptions.
5. Every delivered meal has exactly one charge, or one trial entry.

## 6. API

JSON over HTTPS. Every write needs an `Idempotency-Key` header. Amounts are whole numbers in `*_paise` fields. Times include the time zone offset.

| Call | Role | Purpose |
|---|---|---|
| `POST /auth/otp`, `POST /auth/verify` | Anyone | Sign in by phone |
| `POST /household/members`, `POST /household/addresses` | Customer | Add a person or an address |
| `PUT /household/members/{id}/diet` | Customer | Set allergies and Jain preference |
| `GET /cooks?address_id=&member_ids=&start=` | Customer | Find eligible cooks |
| `POST /subscriptions` | Customer | Reserve meals and start payment |
| `GET /subscriptions/quote` | Customer | Price, credit and diet conflicts before paying |
| `POST /subscriptions/{id}/changes` | Customer | Skip, pause or redirect |
| `POST /subscriptions/{id}/cancel` | Customer | Cancel and refund |
| `POST /trials` | Customer | Ask for the free trial |
| `POST /meals/{id}/rating` | Customer | Rate a delivered meal |
| `POST /meals/{id}/incidents` | Customer | Report late, wrong or missing |
| `PUT /cooks/me/price`, `PUT /cooks/me/limits` | Cook | Set the price and the usual limit |
| `PUT /cooks/me/menus/{week}` | Cook | Publish a menu |
| `PUT /cooks/me/days/{date}` | Cook | Set the limit and standby |
| `POST /cooks/me/days/{date}/confirm` | Cook | Confirm cooking today |
| `POST /cooks/me/days/{date}/ready` | Cook | Food is ready for pickup |
| `POST /cooks/me/days/{date}/cannot-cook` | Cook | Start the backup process |
| `POST /incidents/{id}/dispute` | Cook | Dispute a charge |
| `GET /riders/me/route?date=` | Rider | Download the route for offline use |
| `POST /delivery-events:batch` | Rider | Send saved actions |
| `POST /ops/meals/{id}/reassign` | Operations | Reassign; limits and diet still apply |
| `GET /ops/today` | Operations | Live view and alerts |
| `POST /ops/routes` | Operations | Give kitchens to a rider |
| `POST /ops/meals/{id}/missing` | Operations | Record a meal that never arrived |
| `POST /ops/cooks/{id}/review`, `/ops/trials/{id}/review`, `/ops/disputes/{id}/decide` | Operations | Decisions; reason required |
| `PUT /ops/settings/{key}` | Operations | Change a setting; reason required |
| `POST /ops/credits` | Operations | Give credit; reason required |
| `POST /finance/periods/{month}/close` | Finance | Check and lock a month |
| `GET /finance/periods/{month}`, `/export` | Finance | View or download a month |
| `POST /finance/settlements` | Finance | Match the provider's report |
| `POST /webhooks/payments` | Provider | Signed payment updates |

### Example: skip tomorrow

```json
POST /subscriptions/sub_81/changes
{ "type": "skip", "date": "2027-01-12", "member_ids": ["mem_2"] }

200 OK
{ "status": "accepted", "kind": "free", "credit_paise": 12000, "late_skips_left": 2 }
```

### Example: sync saved drops

```json
POST /delivery-events:batch
{ "events": [ { "event_id": "0b7e...", "type": "dropped", "stop_id": 5521,
  "place": "reception", "recipient": "Leela", "box_codes": ["118"],
  "device_time": "2027-01-12T12:31:08+05:30", "clock_offset_ms": -1200 } ] }

200 OK
{ "results": [ { "event_id": "0b7e...", "status": "received" } ] }
```

A drop covers every meal at that stop, and `missing_meal_ids` lists any not in the bag. Each event succeeds or fails alone, so one bad record cannot block the rest.

### Errors

| Code | HTTP | Meaning |
|---|---|---|
| `CAPACITY_FULL` | 409 | The cook has no room for the whole order |
| `DIET_CONFLICT` | 422 | The dish is unsafe or unsuitable for someone |
| `CUTOFF_PASSED` | 409 | Too late, and no late skips left |
| `OUTSIDE_AREA` | 422 | Address not served |
| `TRIAL_USED` | 409 | Trial already claimed |
| `PERIOD_CLOSED` | 409 | The month is locked |

Every error includes a sentence the app can show and, where possible, what to do next.

## 7. Scheduled jobs

Each run is keyed by job name and date, so repeating it changes nothing.

| Job | When |
|---|---|
| Create orders | 20:05 before each working day |
| Coverage check | 20:15 and 09:00 |
| Confirmation check | 08:30 |
| Late pickup and route risk | Every minute, 11:00 to 13:30 |
| Match provider records | Daily, 06:00 |
| Cook payouts | Tuesday, 10:00 |
| Menu reminder | Friday, 18:00 |

## 8. Scale, security and privacy

- 2,000 subscribers is at least 2,000 meals a day. Shared subscriptions add more, so we test at 6,000.
- 95% of requests finish within 500 ms at that load.
- Allergy data, addresses and phone numbers are encrypted in storage and kept out of logs.
- Cooks see diets and first names. Riders see the address and a masked call button. Neither sees payments.
- How long data is kept, and what consent says, waits for legal advice (Q16).

## 9. AI

Nothing asked for on the call needs a language model. Limits, diet matching, fault and money must be predictable and explainable, so they use fixed rules. Possible later uses, each with a person checking: suggesting allergen tags from a dish description, and sorting customer complaints.
