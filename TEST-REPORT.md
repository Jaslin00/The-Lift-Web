# Fair Taxi v9 · Pilot scorecard

**Overall 8.0/10 for a local pilot.** This is the equal-weight average of the ten engineering judgments below, rounded to one decimal. The ratings reflect the tested scope. The project still needs a controlled field trial before public use.

| Area | /10 | Evidence and remaining gap |
|---|---:|---|
| Matching and scheduling | 8 | Direction, capacity, waiting, detours, boarding cutoffs and deadline checks. No live traffic. |
| Booking reliability | 9 | Competing acceptances, retries, offer revisions and cancellation choices tested. No sustained concurrent load test. |
| Pricing and payments | 8 | Fare lock, optional supplement, tips, partial receipts and balances. Drivers record payments manually. |
| Profiles and reviews | 8 | Photos, vehicle snapshots and separate completed-trip ratings. No document verification or moderation workflow. |
| Administration | 8 | Separate directories, approval alerts, trip monitor and admin startup tested. No full operator audit trail. |
| Privacy and access | 8 | Role sessions, stale-tab rejection and booking-scoped contacts tested. No independent security assessment. |
| Database and recovery | 9 | PostgreSQL reuse, SQLite import, rollback and backup restoration tested on synthetic records. Windows recovery drill still needed. |
| Interface and accessibility | 8 | Chromium workflows passed at two widths. Keyboard focus and reduced motion supported. Screen readers and physical phones untested. |
| Performance and maintainability | 8 | Batched history queries and snapshot reads. Long histories still need pagination. |
| Routing and coverage | 6 | Kerala directory and seven simulated stops. No statewide road matching or verified boarding points. |

## Verification

Tests used temporary databases and generated credentials on Linux. No personal database was inspected, migrated or overwritten.

- Python 3.12 and SQLite passed 24 of 24 tests.
- PostgreSQL 16 passed 20 of 20 applicable tests. The one skipped legacy SQLite case passed in the SQLite suite. Both suites share booking tests.
- SQLite to PostgreSQL import checks covered invalid data rollback, duplicate import refusal, profile photos, a review, payment history and ID sequences. A separate v8.1 PostgreSQL upgrade preserved a modified account and closed post after repeated v9 initialization.
- A PostgreSQL custom backup restored into another empty database with all 501 synthetic offers. Only the count was checked in this restore exercise.
- The Node admin startup test passed. All shipped web scripts passed syntax checks. Python sources compiled.
- Playwright Chromium passed at 360 × 820 and 1440 × 820 using SQLite. The flow included three simultaneous portals, registrations, avatar uploads, approval, offer revision, contact access, cancellation and withdrawal, readiness, completion, tip, review, split UPI and cash receipts, history and repeat listings.
- The original browser flow failed during profile entry in v8.1. Reopening an already open profile no longer replaces the form while typing.
- Starlette emitted a test-client deprecation warning for httpx. Plan a dependency update before the current adapter is removed.

## Local performance sample

One signed-in client requested /api/state with 501 synthetic cancelled offers for a single pair. Each measurement used the median of seven sequential TestClient requests after one warmup. These figures include local response construction. They do not measure phone rendering or real network latency.

| Measure | v8.1 | v9 |
|---|---:|---:|
| PostgreSQL median | 72.9 ms | 36.4 ms |
| SQLite median | 25.6 ms | 26.4 ms |
| SQLite traced statements per request | 1,016 | 16 |

PostgreSQL improved by about 50% in this sample. SQLite showed no latency improvement. The 500-ID batch limit keeps queries within the binding budget, but the complete history still travels to the browser.

## Recheck locally

Run from the extracted folder in a virtual environment. For the PostgreSQL suite use a disposable local test server and a test role with CREATEDB. It creates and drops a unique test database. The optional browser suite needs Playwright and Chromium. Set CHROMIUM_PATH to a local browser executable if needed. Set FAIRTAXI_TEST_WIDTH to 1440 to repeat at desktop width.

    python -m pip install -r requirements-dev.txt
    python -m unittest discover -s tests -v
    python tests/postgres_flow.py
    node --test tests/admin-startup.cjs
    python -m pip install playwright
    python -m playwright install chromium
    python tests/browser_flow.py

## Before a public release

1. Validate the Kochi Airport–Thrissur corridor with local drivers. Record actual waits, road times, pickup permissions and confirmed meeting points. Compare estimated boarding deadlines against observed arrivals.
2. Verify driver credentials and vehicle documents, add reporting and incident handling, and independently review privacy, access controls, retention and local operator requirements.
3. Test Windows setup and recovery, physical Android devices, keyboard and screen reader access, concurrent booking load and connection loss. Add pagination and monitoring before growing the pilot.
4. Keep direct cash and UPI clearly marked as manual records. Add client acknowledgement and a dispute process before relying on these records for settlement.
