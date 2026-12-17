# Dabba: requirements

Status: draft for client review. Source: discovery call transcript (`inputs/transcripts/Dabba discovery call.docx`).

## Summary

Dabba connects home cooks with office workers and students who want home-cooked lunch every working day. Customers subscribe monthly and pay in advance. Cooks set their own menu, price and daily limit. Riders collect from several kitchens, deliver before lunch and bring the steel boxes back. Rahul's team of three runs the day.

The hard part is three promises that pull against each other:

1. The customer gets lunch every working day.
2. A cook is never given more meals than they agreed to.
3. A customer pays only for meals they receive, while the cook has already bought the ingredients.

Most of the open questions below come from these three.

## Who was on the call

Roles are inferred from what each person said.

- Aniruddha: founder, product and pricing
- Rahul: day-to-day operations and cooks
- Mitul: delivery
- Shatakshi: finance
- Vandith: led the discovery

## How to read this

- **Stated**: someone said it on the call (31 requirements).
- **Inferred**: nobody said it, but the product needs it (20).
- **Open**: people disagreed or left it undecided, so we are working on an assumption (9).

A Stated requirement can still have an open detail; its question number is shown.
The transcript is auto-generated. We read "permission on every meal" as commission, "jane" as Jain, "energies" as allergies, and "writers" as riders.

## Requirements

### Accounts and households

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-ACC-01 | Provide separate experiences for customers, cooks, riders and Rahul's operations team. | Stated | Aniruddha 00:04:37 |  |
| REQ-ACC-02 | A customer can save more than one delivery address. | Inferred | Aniruddha 00:00:44 ("send it to my other office") |  |
| REQ-ACC-03 | Flatmates or a family can share one subscription, with one person paying. | Stated | Aniruddha 00:01:29 |  |
| REQ-ACC-04 | Record allergies and Jain preference for each person eating, not once per account. | Inferred | Aniruddha 00:01:29 |  |
| REQ-ACC-05 | Each role sees only the data it needs. Riders never see payment data; cooks never see customer phone numbers. | Inferred | Follows from four separate roles | Q16 |

### Cooks, menu and capacity

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-COOK-01 | A cook publishes a menu for the week. | Stated | Rahul 00:01:51 |  |
| REQ-COOK-02 | A cook declares how many meals they can make each day. | Stated | Rahul 00:01:51 |  |
| REQ-COOK-03 | The system never assigns a cook more meals than their declared limit, including when orders arrive at the same moment. | Stated | Rahul 00:01:51 (two pilot cooks were lost over this) | Q3 |
| REQ-COOK-04 | A cook sets and changes their own prices. Dabba does not control them. | Stated | Aniruddha 00:02:27 |  |
| REQ-COOK-05 | A price change does not alter a month the customer has already paid for. | Open | Aniruddha 00:00:44 and 00:02:27 conflict | Q5 |
| REQ-COOK-06 | Every dish is tagged with its allergens and whether it is Jain. | Inferred | Aniruddha 00:01:29 |  |
| REQ-COOK-07 | A cook can report, in one step, that they cannot cook on a day. | Inferred | Rahul 00:02:14 |  |
| REQ-COOK-08 | Operations approves a cook before they become visible to customers. | Inferred | Food safety; not discussed on the call | Q16 |

### Subscriptions

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-SUB-01 | A customer subscribes monthly and pays in advance. | Stated | Aniruddha 00:00:44 |  |
| REQ-SUB-02 | A customer can skip a day. In a shared subscription, they can skip some of the meals. | Stated | Aniruddha 00:00:44; partial skip is inferred |  |
| REQ-SUB-03 | A customer can pause for a date range. | Stated | Aniruddha 00:00:44 |  |
| REQ-SUB-04 | A customer can send one day's meal to another saved address. | Stated | Aniruddha 00:00:44 |  |
| REQ-SUB-05 | Changes are free up to a clear cutoff set before cooks go to market. | Open | Aniruddha 00:00:44, Rahul 00:01:06 | Q1 |
| REQ-SUB-06 | Late skips are handled leniently, and the cook is not left paying for the ingredients. | Open | Aniruddha 00:01:09 vs Rahul 00:01:17 | Q2 |
| REQ-SUB-07 | Meals are planned only on working days. | Inferred | Aniruddha 00:02:04 ("every working day") | Q12 |

### Daily orders and backup cooks

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-ORD-01 | Every active subscriber is guaranteed lunch every working day. | Stated | Aniruddha 00:02:04 (printed on the poster) | Q3 |
| REQ-ORD-02 | After the cutoff, each cook gets one final meal count for the next day. | Inferred | Rahul 00:01:06 |  |
| REQ-ORD-03 | When a cook cannot cook, the system finds another cook automatically. | Stated | Rahul 00:02:14, Aniruddha 00:02:27 |  |
| REQ-ORD-04 | A backup meal must meet the diet of every person eating it and stay within the backup cook's limit. | Inferred | Aniruddha 00:01:29, Rahul 00:01:51 |  |
| REQ-ORD-05 | If no suitable backup exists, operations is alerted, the customer is told, and the meal is not charged. | Open | Aniruddha 00:01:19 and 00:02:04 | Q3 |
| REQ-ORD-06 | Keep standby capacity that cooks have agreed to in advance. | Open | Needed to honour 00:02:04 and 00:01:51 together | Q3 |

### Delivery and boxes

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-DEL-01 | A rider's route can include pickups from several kitchens. | Stated | Mitul 00:02:44 |  |
| REQ-DEL-02 | Meals arrive before lunch. | Stated | Mitul 00:02:44 | Q13 |
| REQ-DEL-03 | A rider can complete a drop at reception when an office does not allow them further. | Stated | Mitul 00:02:44 |  |
| REQ-DEL-04 | A rider can mark a drop with no network. It syncs later and counts once. | Stated | Mitul 00:02:44 and 00:03:12 |  |
| REQ-DEL-05 | The rider can always see whether a drop is saved on the phone or received by the server. | Stated | Mitul 00:03:12 |  |
| REQ-DEL-06 | Track every steel box from kitchen to customer and back. | Stated | Mitul 00:02:44 |  |
| REQ-DEL-07 | Follow up on boxes that are not returned. | Open | Mitul 00:02:44 | Q11 |
| REQ-DEL-08 | Record when the meal was ready, when the rider arrived, and when it was handed over. | Inferred | Mitul 00:03:49 |  |

### Money

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-MON-01 | Every rupee that moves is recorded in a balanced ledger that is never edited. | Inferred | Shatakshi 00:04:17 |  |
| REQ-MON-02 | A customer pays only for meals they actually receive. | Stated | Aniruddha 00:01:19 |  |
| REQ-MON-03 | Dabba earns a commission on every meal. | Stated | Aniruddha 00:03:21 (transcribed as "permission") | Q6 |
| REQ-MON-04 | Cooks are paid weekly. | Stated | Aniruddha 00:02:27 | Q18 |
| REQ-MON-05 | The books tally at month end with no unexplained difference. | Stated | Shatakshi 00:04:17 |  |
| REQ-MON-06 | Payment provider records are matched to the ledger daily. | Inferred | Shatakshi 00:04:17 | Q21 |
| REQ-MON-07 | Unused advance is refunded when a customer cancels. | Open | Aniruddha 00:01:19, Shatakshi 00:04:17 | Q14 |

### Discovery and ratings

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-DISC-01 | A customer can find cooks near their delivery address. | Stated | Aniruddha 00:00:44 |  |
| REQ-DISC-02 | Results show only cooks who can meet the household's diets and have room for the whole order. | Inferred | Aniruddha 00:01:29, Rahul 00:01:51 |  |
| REQ-DISC-03 | A customer can rate a meal they received. | Stated | Aniruddha 00:03:53 |  |
| REQ-DISC-04 | Well-rated cooks appear higher and so get more orders. | Stated | Aniruddha 00:03:53 |  |
| REQ-DISC-05 | New cooks get a fair share of visibility. | Stated | Aniruddha 00:03:53 | Q15 |

### Trials, referrals and compensation

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-PROMO-01 | New customers get a free trial. | Stated | Aniruddha 00:03:21 | Q9 |
| REQ-PROMO-02 | A person can use the free trial only once. | Stated | Shatakshi 00:03:33, Aniruddha 00:03:36 | Q9 |
| REQ-PROMO-03 | A customer who brings a friend gets a reward. | Open | Aniruddha 00:03:21 ("we haven't decided") | Q10 |
| REQ-PROMO-04 | A customer is compensated fairly for a late, wrong or missing meal. | Stated | Aniruddha 00:03:36 | Q7 |
| REQ-PROMO-05 | Whoever caused the problem bears the cost. | Stated | Aniruddha 00:03:36 | Q8 |
| REQ-PROMO-06 | Fault is decided from recorded times, and the party charged can dispute it. | Inferred | Mitul 00:03:49, Aniruddha 00:03:53 | Q8 |

### Ops console

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-OPS-01 | Operations learns about a problem before the customer calls. | Stated | Rahul 00:04:08 |  |
| REQ-OPS-02 | One live view of the day replaces the WhatsApp groups. | Inferred | Rahul 00:04:08 |  |
| REQ-OPS-03 | Operations can step in manually, for example to reassign a meal, without breaking a cook's limit or a diet rule. | Inferred | Rahul 00:02:14 |  |
| REQ-OPS-04 | Every manual action records who did it, when and why. | Inferred | Shatakshi 00:04:17 |  |
| REQ-OPS-05 | Finance can view and export the month's books. | Inferred | Shatakshi 00:04:17 |  |

### Across the whole system

| ID | Requirement | Status | Source | Question |
|---|---|---|---|---|
| REQ-NFR-01 | Support 50 cooks and 2,000 subscribers at launch. | Open | Aniruddha 00:04:33 said 15 cooks, Rahul 00:04:36 said 50 | Q4 |
| REQ-NFR-02 | Protect addresses, phone numbers and allergy data in storage, in transit and in logs. | Inferred | Personal data is collected | Q16 |
| REQ-NFR-03 | A failed or repeated scheduled job never creates duplicate orders, charges or payouts. | Inferred | Shatakshi 00:04:17 |  |

## Not in the first release

Nobody asked for these, so they are left out unless the client says otherwise: dinner or weekend meals, weekly plans, corporate accounts, automatic route optimisation, a live rider map for customers, and discount codes.

## Questions for the client

Q1 to Q7 change how the core of the product works. Please settle them before building starts. Until then, every document uses the assumption shown.

| # | Question | Who to ask | Working assumption |
|---|---|---|---|
| Q1 | What is the cutoff for free changes? | Rahul | 20:00 the evening before. |
| Q2 | How many late skips do we allow, and who pays the cook? | Aniruddha, Rahul | Two per subscription per calendar month, until 08:00 on the day. Dabba pays the cook. After that the meal is still sent, or redirected, and charged. |
| Q3 | When the lunch guarantee and a cook's limit collide, which wins? | Aniruddha, Rahul | The cook's limit always wins. Standby capacity makes a miss rare; if one happens, the meal is not charged. The poster wording may need to change. |
| Q4 | Is launch 15 cooks or 50? | Aniruddha, Rahul | 50. At one meal per subscriber, 2,000 subscribers need 40 meals per cook per day with 50 cooks, or about 133 with 15. Shared subscriptions push both higher. |
| Q5 | When does a cook's new price reach existing subscribers? | Aniruddha | At their next renewal, with notice before they pay. |
| Q6 | What is the commission rate, and is it taken from the cook's price or added on top? | Aniruddha | A percentage taken from the cook's price. Examples use 15% for arithmetic only. |
| Q7 | How much compensation for late, wrong and missing meals? | Aniruddha | Up to 45 minutes late: 25% of the meal price. Later than that, wrong or missing: 100%. |
| Q8 | Can riders be charged for mistakes? Are they employees, contractors or a partner company? | Aniruddha, Mitul | Record the rider's share but deduct nothing until Dabba confirms the terms. Cook charges come off the weekly payout. |
| Q9 | How long is the free trial? | Aniruddha | One meal, for one person, once. |
| Q10 | What is the referral reward, and when is it earned? | Aniruddha | Built but switched off. Examples use Rs 100 credit each, after the friend's fifth paid meal. |
| Q11 | Do customers pay a deposit or a charge for lost boxes? | Mitul | No charge. Remind at 3 boxes outstanding and alert operations at 5. |
| Q12 | Which days are working days? Which holidays apply? | Aniruddha, Rahul | Monday to Friday, minus a holiday list that operations maintains. |
| Q13 | What exactly does "before lunch" mean? | Mitul | Pickups by 11:45, delivery between 12:00 and 13:00. Late means after 13:00. |
| Q14 | Are refunds paid in cash or kept as credit? | Shatakshi | Skipped meals become credit against the next renewal. On cancellation, the unused balance returns to the original payment method. |
| Q15 | How much visibility should new cooks get? | Aniruddha | 2 of every 10 results go to cooks with fewer than 20 ratings, when eligible ones exist. |
| Q16 | What do Dabba's legal and tax advisers require on food licensing (FSSAI), GST and personal data (DPDP Act)? | Aniruddha, Shatakshi | Store a licence number and expiry for each cook, and collect the minimum personal data. Tax treatment is not modelled until advised. |
| Q17 | What are the launch date, budget, cities and number of riders? | Aniruddha, Mitul | None assumed. The call ended before these came up, so `tasks.md` has an order but no dates. |
| Q18 | Which day are cooks paid, and for which week? | Shatakshi, Rahul | Monday to Sunday, paid the following Tuesday. |
| Q19 | Which languages do cooks and riders need? | Rahul, Mitul | English and Hindi, with all text kept ready for translation. |
| Q20 | Do pilot customers, cooks and balances need to move across? | Rahul, Shatakshi | A one-time import, with opening balances signed off by Shatakshi. Include pilot trial users so they cannot claim again. |
| Q21 | Which payment provider will Dabba use? | Shatakshi | Not chosen. The design needs UPI, refunds, signed webhooks and settlement reports. |
