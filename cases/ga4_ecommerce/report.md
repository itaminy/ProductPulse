# GA4 ecommerce analysis report

The 12 aggregates manually exported from BigQuery Studio cover **4,295,584 events, 270,154 observed users and 360,129 sessions** over 92 daily tables, from **2020-11-01 through 2021-01-31**. The order analysis found **4,436 eligible purchases**, **3,692 buyers** and **USD 306,678 in covered gross purchase revenue**.

## Export validation

All 12 files decoded as UTF-8. CSV row widths and header order matched the current rendered GoogleSQL. Dates, timestamps, booleans and nonblank numeric fields parsed successfully. The exported grains had no duplicate keys. The project owner reported executing the 12 queries manually. The CSVs carry neither job IDs nor job texts, so the checks establish schema and result consistency. The local verification command records SHA-256 hashes of the current rendered SQL and the received CSVs.

| Export | Rows | Export | Rows |
| --- | ---: | --- | ---: |
| inventory | 92 | quality | 1 |
| distribution | 407 | activity | 92 |
| funnel | 60 | retention | 424 |
| revenue | 93 | products | 955 |
| segments | 134 | session_channels | 249 |
| buyer_segments | 9 | order_values | 333 |

- Event counts reconcile between event-type distributions, daily activity and quality. First-observed daily users and daily cohort denominators reconcile to 270,154. Every user segmentation dimension reconciles to 270,154 users and 4,436 orders. Device, country and first-user channel partitions also reconcile to 360,129 sessions, 3,692 buyers and USD 306,678.
- Daily order and USD totals, weighted order-value distribution, session-channel totals and RFM buyer totals reconcile with the window roll-up. The 360,974 sum of daily session counts is 845 above the 360,129 distinct session total because the daily series counts a session on each day it touches. Channel-level distinct users in the session-attribution export are also non-additive.
- Quality recorded no date mismatches, missing pseudonymous user IDs, missing timestamps, unusable session keys or collisions on the diagnostic event signature. There were 32,208 events with missing country, 1,131,019 with incomplete first-user attribution and 2,944,937 without observed session attribution parameters. The 61 immature retention cells remain blank, along with initial rolling activity windows, undefined ratios and missing attributes.
- The source recorded 5,692 purchase events, all in USD, including 906 missing transaction IDs, 326 repeated transaction IDs, 15 IDs with owner anomalies and 15 with conflicting USD amounts. These diagnostics have different grains and may overlap. All 4,436 eligible orders have usable USD amounts.
- Item and category totals reconcile at 13,176 priced lines and USD 306,599. This leaves **USD 79 (0.026%)** between item and order revenue, which use different monetary fields. The aggregates do not identify the orders or adjustments behind the difference. There were no eligible orders from November 1–10 or on January 31 despite recorded activity. The daily export cannot distinguish an absence of purchase events from exclusion by order eligibility rules. A diagnostic by property day and exclusion reason would distinguish them.

## User activity and funnel

Mean DAU was **3,468**. The peak was **6,689** on December 8, including 5,659 first-observed and 1,030 returning users. January 31 closed at 2,546 DAU, 21,596 trailing WAU and 92,825 trailing MAU. First appearance in the export can include earlier customers.

| Stage | Sessions | From prior stage | Lost from prior stage |
| --- | ---: | ---: | ---: |
| Product view | 76,450 | — | — |
| Add to cart | 14,143 | 18.50% | 62,307 |
| Begin checkout | 4,666 | 32.99% | 9,477 |
| Purchase event | 2,228 | 47.75% | 2,438 |

Overall conversion was **2.91%**. The product-view to cart step accounted for the largest loss, **81.50%** of entrants. Mobile view-to-purchase conversion was **3.07%** (930 / 30,273), versus **2.81%** on desktop (1,248 / 44,487). The 30-minute sequential funnel excludes incomplete windows and uses purchase events for the final stage. Its purchase-session count and the order export measure different populations.

**Recommendation.** Validate event tagging and product-page availability before testing a more visible add-to-cart action. Measure cart starts per eligible product-view session with purchase conversion as a guardrail. Stratify by device and inventory status.

## Cohort retention

Rates pool retained users and denominators across mature daily cohorts. They measure exact-day returns with different eligible populations for each horizon.

| Horizon | Mature daily cohorts | Eligible users | Retained | Rate |
| --- | ---: | ---: | ---: | ---: |
| D1 | 91 | 267,942 | 12,538 | 4.68% |
| D7 | 85 | 250,712 | 1,966 | 0.78% |
| D14 | 78 | 230,014 | 934 | 0.41% |
| D30 | 62 | 181,033 | 322 | 0.18% |

The weekly D7 calculation gives the same 1,966 / 250,712. Weekly D30 is 309 / 169,058 (0.18%), with whole-week maturity excluding additional users. The first weekly cohort starts October 26 and is only partially observed.

**Recommendation.** Pilot an opt-in follow-up and predefine both exact D7 and any return during days 1–7. Measure the latter on new data and include purchase conversion as a guardrail.

## Revenue, products and repeat buying

- **USD 306,678** covered gross revenue, **USD 69.13** average priced order, **USD 1.14** per observed user and **USD 83.07** per buyer. The user purchase rate was **1.37%**. The session-channel export contains 4,021 buying sessions out of 360,129 (1.12%).
- November contributed USD 92,422 from 1,249 orders, December USD 157,859 from 2,299, and January USD 56,397 from 888. December represented **51.47%** of covered revenue. November 30 had the highest daily covered revenue, USD 11,932 on 133 orders. One quarter of obfuscated data cannot establish repeatable seasonality.
- Apparel led the item-category view with **USD 143,904**, or **46.93%** of item revenue, in 2,529 orders containing Apparel. The leading individual item by covered line revenue was Google Canteen Bottle Black, USD 4,892. Orders can contain more than one category.
- **436 of 3,692 buyers (11.81%)** placed more than one eligible order. The RFM roll-up contains all 3,692 buyers but every frequency score is F3. The SQL keeps ties together and calculates CEIL(3 × CUME_DIST()). Because 88.19% of buyers placed exactly one order, even that lowest frequency group maps to 3. The output separates recency and monetary bands. It cannot rank purchase frequency with this scoring rule.

**Recommendation.** Inspect stock and product placement for leading items and use margin and stock availability alongside revenue when prioritizing. For retention campaigns, use an explicit once-versus-repeat flag or recency and spend bands. Validate segment response against a holdout.

## Acquisition and device

First-user Google organic had **93,041 users**, **1,218 buyers** and **USD 97,496**. Direct had **64,109 users**, **841 buyers** and **USD 71,369**. Their user purchase rates were nearly equal, **1.31%** each. The session attribution proxy assigns **113,308 sessions (31.46%)** to all-unknown source, medium and campaign. The storefront self-referral label had **56,971 sessions** and **USD 95,393**, compared with **93,506 sessions** and **USD 90,105** for the session Google organic label. Obfuscated labels such as “(data deleted)” remain literal historical groups.

**Recommendation.** Audit tag coverage and self-referral behavior in the live implementation before reallocating acquisition budgets. Verify cross-domain handling with test journeys and track the unknown-session share. Compare first-user and session attribution separately.

## Reproduce and inspect

[Notebook source](ga4_ecommerce.ipynb) · [Run instructions](README.md#verify-and-chart) · [Definitions](methodology.md) · [Nine reviewed figures](figures/README.md)

The analysis uses manual aggregate exports and leaves the source files intact. Coverage, anonymization and the 92-day window constrain inference. None of the observed channel, device or time differences establish causation.

The executed notebook and hash manifest from this run are at `cases/ga4_ecommerce/exports/2026-12-04/ga4-executed.ipynb` and `cases/ga4_ecommerce/exports/2026-12-04/ga4-verified.json` in the local workspace. A fresh kernel executed all nine code cells, and a repeated run produced identical hashes for the nine PNGs.
