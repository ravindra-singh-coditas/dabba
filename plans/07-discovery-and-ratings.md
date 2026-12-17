# Plan: Discovery and ratings

**Purpose.** Help customers find a good cook nearby, and give new cooks a fair start.

**Tasks:** T-18 in `tasks.md`

## In scope

- Nearby search
- Diet and room filters
- Ratings
- Ranking with places for new cooks

## Out of scope

- Paid promotion
- Written public reviews at launch

## Requirements

- REQ-DISC-01: A customer can find cooks near their delivery address. (Stated)
- REQ-DISC-02: Results show only cooks who can meet the household's diets and have room for the whole order. (Inferred)
- REQ-DISC-03: A customer can rate a meal they received. (Stated)
- REQ-DISC-04: Well-rated cooks appear higher and so get more orders. (Stated)
- REQ-DISC-05: New cooks get a fair share of visibility. (Stated)

## Main data

CookListing, Rating, CookScore

## Rules

- Filter first by area, diet and room; rank second.
- A score blends the cook's ratings with the platform average, so a few ratings cannot dominate.
- 2 of every 10 results go to new cooks, when eligible.
- Food and delivery are rated separately.

## Build order

1. Search and filters
2. Ratings
3. Scoring
4. New-cook places

## Risks

- Good cooks fill up, so ranking them higher has limits.
- With few cooks per area, filters may return nothing; offer a waitlist.

## Waiting on the client

- Q15: How much visibility should new cooks get? Assuming: 2 of every 10 results go to cooks with fewer than 20 ratings, when eligible ones exist.

## Test cases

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
