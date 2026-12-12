# KIG final integration audit

Audit date: 12 December 2026

No secret values were printed or copied into this report.

## Configuration audit

| Integration | Configuration observed | Verification |
| --- | --- | --- |
| Neon PostgreSQL | `DATABASE_URL` is configured as a Neon URL | Connected; current revision was `78a751ac30bb`. Applied migration `c47c200e739a`, verified it is head, and confirmed new schema columns with read-only `information_schema` queries. |
| data.gov.in | Existing `DATA_GOV_API_KEY` and `DATA_GOV_RESOURCE_ID` are configured; resource ID matches the AGMARKNET resource used by KIG | Read-only Karnataka requests returned the expected fields: `arrival_date`, `commodity`, `district`, `grade`, `market`, `max_price`, `min_price`, `modal_price`, `state`, `variety`. A Ragi row returned Chamarajanagar APMC, dated 12/12/2026, modal ₹3,150. No arrivals quantity field was present in the inspected response. |
| Gemini | No Gemini API variable was configured in the existing `.env` | Optional Gemini-compatible provider support is implemented. No external request was made. |
| Open-Meteo | No API key is required | Live request returned HTTP 200 with requested current fields, 72 hourly rows, and three daily rows. |
| Claim file storage | Existing local `storage/claims` path is used | File access remains authenticated through claim ownership routes. This is local filesystem storage, not a configured cloud object store. |

## Reused functionality

- Existing React, TypeScript, Vite, FastAPI, SQLAlchemy async and Alembic structure.
- Existing Neon configuration, data.gov.in API key/resource settings, user language preference, farmer authentication, role checks, insurance claim API, claim document API, officer claim review, commodity and market models, scheme service and price forecast service.
- Existing browser speech recognition/synthesis adapter and shared farmer language provider.

## Changes in this integration pass

- Added shared one-shot GPS location capture with high accuracy, accuracy radius and timestamp; no continuous location tracking.
- Made dashboard weather requests authenticated and added current, hourly and daily Open-Meteo fields, ten-minute in-process caching, profile-location geocoding fallback, freshness metadata and source attribution.
- Made data.gov.in use configured `DATA_GOV_RESOURCE_ID`; fixed commodity fallback so a missing commodity never displays unrelated market rows; added district/market filters, date ordering and unconverted arrival quantity as reported by the resource.
- Populated the mandi commodity list from actual AGMARKNET rows and added a live commodity search for names outside the latest page. The latest 500 rows returned 87 distinct names; searching the feed for Ragi returned the actual `Ragi(Finger Millet)` option.
- Fixed a misplaced `_to_float` parser body in the live-price router that had caused valid price rows to be discarded. Verified the actual endpoint now returns dated Ragi and Amaranthus prices. Added explicit empty-state text and source/field explanations, and corrected the directory label to use the currently selected commodity.
- Removed fabricated sample market-price snapshots from the farmer mandi screen. Without live API results, it displays an empty state instead of sample prices.
- Added authenticated, farmer-scoped PostgreSQL conversational claim drafts and Alembic migration `c47c200e739a`.
- Added consent-gated upload GPS metadata to existing claim documents. Metadata records current upload GPS and is not represented as photo EXIF/capture location.
- Added optional Gemini OpenAI-compatible provider configuration. Tool results containing claim/profile data bypass external model calls.
- Enabled document-level Urdu direction (`dir=rtl`).

## Remaining gaps

- Migration `c47c200e739a` has been applied to Neon. A successful revision and column check does not replace farmer-authenticated workflow tests.
- data.gov.in returned actual prices and fields. This spot check does not verify quota behavior, full pagination under load, or long date-window completeness. The inspected dataset does not include arrival quantity, so KIG displays it as unavailable.
- Gemini was not configured. Optional provider support is present, but Gemini function-calling tools are not implemented; KIG currently selects bounded backend tools using deterministic server-side routing.
- Tool result answers and no-provider assistant responses are not fully localized. Twelve language catalogs exist, but full-page translation coverage, translated dynamic data, and polished RTL page layouts remain incomplete.
- Voice capture/output depends on browser Web Speech support and has not been exercised in a live browser here. Voice selection controls are not implemented.
- The claim UI supports camera-captured image evidence and existing PDF/JPEG/PNG API upload, but does not yet provide complete gallery/PDF selection, upload progress, server-side resumable-draft recovery across devices, or EXIF inspection. Draft persistence stores one active draft per farmer.
- Claim fields remain those in the existing schema (registered crop, incident type/description and optional estimated loss). Separate incident-date, insured-area and policy-specific fields do not exist in the current claim schema and were not added without an existing source of truth.
- Cloud document storage, API rate limiting and duplicate-submission idempotency are not configured by this integration.

## Environment additions

Optional names are documented in `.env.example`: `KIG_LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_BASE_URL`, `GEMINI_MODEL`, and `DATA_GOV_RESOURCE_ID`. Existing `.env` values were not changed. Gemini remains inactive unless explicitly configured.

## Verification performed

- TypeScript check, ESLint, Vite build, Python compileall and the existing backend unit suite.
- Alembic head and offline SQL generation, including the new non-destructive claim-draft and claim-document metadata migration.
- OpenAPI route checks were performed in the previous integration pass; current routes compile and the migration graph has a single head.
- Live Neon schema and migration, data.gov.in price feed, and Open-Meteo forecast were verified with read-only requests; the additive migration was applied. No paid AI request, claim submission, or document upload was performed.
