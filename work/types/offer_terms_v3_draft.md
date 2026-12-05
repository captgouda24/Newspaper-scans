# Draft for ads v3: what kind of offer an item is, then type-specific terms

Status: DRAFT (2026-12-05), not yet in any instruction file. To be folded into ads_transcribe v3 and ads_page v3 with the pilot rule conflicts.

## Why
v2 has one item shape: a product with a price per quantity. That fits "sugar 5c lb" but not loans, installment sales, rents, wages, subscriptions or deposits, where the economics are a stream of payments over time. Example: Mutual Finance Co., Perth Amboy, 1922-06-12 (ADP011, sn85035720_19220612_e2_p899_006): "$25.00 Ten Monthly Payments of $2.50 and Three Per Cent. Interest". v2 recorded the $2.50 monthly payment as the price and put the loan in size_text: not wrong, but the principal, number of payments and interest rate are lost as fields.

## Level 1: `offer_type` on every item (choose one)
- `goods_sale`: a good sold for a price (default; all v2 fields apply)
- `installment_sale`: a good sold on payments ("$1 down, $1 a week")
- `service`: work or professional service for a fee (repair, dentist, laundry, livery)
- `rental`: use of property for a period (house, room, storage, safe deposit box, piano rental)
- `loan`: money lent (personal, chattel, mortgage, pawn)
- `deposit_or_investment`: money taken in (savings interest, certificates, stocks and bonds offered)
- `insurance`: premium for cover
- `subscription`: periodicals, memberships, courses, by period or issue count
- `employment`: wages or salaries offered or sought
- `admission`: tickets, fares to events
- `real_estate_sale`: land or buildings sold
- `transport`: fares and freight (these stay in `rates`; listed for completeness)

## Level 2: `terms` object, by type (all fields verbatim-derived; null when not printed; never inferred)
- goods_sale: the v2 price fields (price_cents, qty_for_price, unit, size_text, regular_price_cents, ...)
- installment_sale: `cash_price_cents`, `down_payment_cents`, `payment_cents`, `n_payments`, `payment_period` (day|week|month|year|other), `total_price_cents`
- service: `fee_cents`, `fee_basis` (per job|hour|day|visit|other), plus unit fields where relevant
- rental: `rent_cents`, `rent_period`, `n_periods_min`, `deposit_cents`
- loan: `principal_cents` (or `principal_min_cents`/`principal_max_cents` for "up to $300"), `payment_cents`, `n_payments`, `payment_period`, `interest_rate_pct`, `interest_period` (month|year|null when not printed), `interest_basis_text` (e.g. "on unpaid balance"), `fees_text`, `collateral_text` ("household goods, pianos and all personal property"), `legal_basis_text` ("N. J. Egan Law of 1914")
- deposit_or_investment: `interest_rate_pct`, `interest_period`, `compounding_text`, `min_amount_cents`, `security_text`, `price_cents` for securities with `par_text`
- insurance: `premium_cents`, `premium_period`, `coverage_cents`, `coverage_text`
- subscription: `price_cents`, `period` or `n_issues`, `start_text`/`end_text`
- employment: `wage_cents`, `wage_period` (hour|day|week|month|year|piece), `job_text`, `board_included` (true|false|null)
- admission: `price_cents`, `seat_class_text`
- real_estate_sale: `price_cents`, `area` and `area_unit` (acre|sq ft|lot), `rooms`, `features_text`, `rent_offer_cents`/`rent_period` if printed

The Mutual Finance line becomes:
`offer_type: loan, principal_cents: 2500, payment_cents: 250, n_payments: 10, payment_period: month, interest_rate_pct: 3, interest_period: null, collateral_text: "household goods, pianos and all personal property", legal_basis_text: "N. J. Egan Law of 1914"`, plus an ad-level `principal_max_cents: 30000` item for "Other amounts up to $300.00".

## Derived after transcription (scripts, like normalize_units.py), never by transcribers
- Loans and installment sales: implied interest rate per period and annual rate (APR) from principal, payments and stated interest, under explicit, flagged assumptions where the ad is silent (e.g. interest period; flat vs declining balance).
- Rentals and wages: per-month and per-day equivalents.
- Real estate: price per acre or room; price-to-rent ratio when both are printed.

## Validator (v3)
- `offer_type` required and in the list; `terms` keys must belong to that type; at least one money field when `priced` is true.
- Loans: payment_cents x n_payments >= principal_cents when all three are present (warning otherwise).
