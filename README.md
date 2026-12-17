# Fair Taxi 9 · Kerala return rides

Fair Taxi matches a client with the empty part of a driver's planned journey. This local website runs a FastAPI backend with PostgreSQL and a responsive browser interface. The role-based API also provides a foundation for a future mobile client.

## What changed in v9

If v8.1 already runs on PostgreSQL, back it up and keep the same connection settings. Run the new folder’s `.\start.bat`. An unexpected request to import data means you should stop and check your database settings. See [the upgrade guide](UPGRADE.md) and [the scorecard and test results](TEST-REPORT.md).

- **Before an existing pickup** a driver leaving Nilambur between 11:50 AM and noon can reach Thrissur at 2:20 PM at the earliest. For a 4:00 PM Kochi Airport booking with a 15-minute buffer and 80 minutes of driving remaining, the last estimated boarding time is 2:25 PM. A 2:35 PM passenger would miss this cutoff.
- **Returning after drop-off** a driver leaving Kochi Airport between 2:00 and 2:30 PM for Nilambur can pick up a Thrissur passenger at the airport from 2:10 to 2:25 PM if those are the passenger's requested times. The driver’s window applies to departure from the starting point. A stop farther along the route can happen later.
- **Alternate pickup** can appear when a Thrissur East detour exceeds the driver's limit and Thrissur fits. Accepting the change archives the old request and closes pending offers. The passenger must still request a ride. These are illustrative stops. No exact meeting point or walking route has been verified.
- **New match alerts** reach the owner of an existing compatible post when the other party publishes. Check current availability before making an offer. On a confirmed trip the passenger can share baggage, walking or ready status. Updates are in-app only.
- **Fare comparison** uses the illustrative regular fare before tips. The example ₹1,120 offer is ₹440 below ₹1,560, or 28.2%. A supplement on a short ride can make it more expensive than the regular fare. The difference is labelled accordingly.

## Managing posts

In either traveller portal, open My posts to edit or withdraw an open, unexpired listing. Saving an edit publishes a replacement and archives the original. Pending offers close so both travellers can agree to the revised details. Once confirmed, either traveller can select Cancel booking directly in My posts or My trips. Choose whether to keep your own post open or withdraw it. The other traveller gets an alert. Posts can match again while their time window is valid. Google Maps directions appear on confirmed and ongoing trips.

PostgreSQL stores the pilot data independently of the application folder. Start with [the PostgreSQL setup and v8 migration guide](UPGRADE.md). The launcher writes a daily custom-format PostgreSQL backup. Keep a separate copy on another drive.

## Local pilot

Fair Taxi runs locally without subscriptions, paid APIs, Google Cloud credentials or payment processing. Internet is needed to install the dependencies on first run and when opening external directions.

- **Notifications.** A driver signup creates an admin alert with the registered contact and taxi details. Open View driver for the current profile and approval controls. Approval creates a saved driver alert. The unread count refreshes while the portal is visible. Alerts remain available after signing in again.
- **Trip contact.** The assigned client and driver can see and call each other after agreement and during the trip. A starter or older account without a phone can add it in Profile.
- **Places.** Both planners search the bundled Kerala directory by name, district or PIN. Pick a suggestion to distinguish places with the same name. The list covers all 14 districts and includes postal localities and selected transport hubs. Automatic matches and sample fares use the seven supported corridor stops. Outside-corridor posts can be saved. Directions are linked on confirmed and ongoing trips.
- **Before a pickup.** Set the next booked pickup time and the number of minutes to arrive early. The form displays the resulting arrival deadline in IST.
- **My posts and History.** An unmatched vacancy expires after its latest departure. Confirmed and ongoing trips stay active. A completed booking stays under My posts for 15 minutes, then moves to History with its receipt and review. Older completed trips without a completion timestamp appear in History immediately.
- **Earnings.** Drivers see fares, supplements and tips for completed trips, including all-time, today and this-week totals in IST. Enter the collected amount and select Cash or UPI. The client can see the same entries and outstanding balance in Payments. A later tip appears as an additional amount to collect. Payment entries acknowledge money collected by the driver. The website does not transfer money.
- **Location data.** The bundled data contains names, districts and PINs adapted from GeoNames via zauberware’s postal code CSV export. See PLACES-LICENSE.txt for attribution, changes and the CC BY 4.0 license. Directions links open Google Maps on demand.

## Run on Windows

1. Stop the old server, extract v9 into a new folder, and follow UPGRADE.md. Reuse your existing PostgreSQL target if you already run v8.1.
2. Open the folder containing start.bat in VS Code or Antigravity. Run `.\start.bat` in PowerShell.
3. Only when migrating from SQLite, import your v8 file when prompted. Choose NEW only for a fresh installation. Existing passwords are preserved. Fresh starter accounts receive passwords in the terminal.
4. Open http://127.0.0.1:8000. Keep the terminal open. Stop it with Ctrl+C.

| Portal | Starter usernames | Direct address |
| --- | --- | --- |
| Client | maya, anu | http://127.0.0.1:8000/client |
| Driver | devan | http://127.0.0.1:8000/driver |
| Admin | admin | http://127.0.0.1:8000/operations |

## Test both sides in one browser

Open /client in one tab and sign in as maya. Open /driver in another tab and sign in as devan. The footer link opens the opposite portal in a new tab. Post a request from the client tab, then open My trips in the driver tab and accept the offer. Both roles stay signed in when you switch tabs or refresh. My trips checks for updates every 15 seconds. Clicking My trips refreshes immediately. Two tabs opened to the same role share that role's session.

Staff sign in directly at /operations with a provisioned admin account. The public login presents Client and Driver only. The old admin query-string link opens the client page. Per-role authentication is checked by the server.

## Registration and profiles

New clients and drivers enter username, password, phone number and email, then finish their profile with full name, town and a profile photo. Drivers enter a vehicle registration number at signup and may add public pickup remarks, such as the taxi colour or a roof rack. Both appear in separate fields on client match and trip cards. Profile lets drivers choose or type a car make and model and update these details. Accepts JPEG, PNG and WebP photos up to 2 MB. The app resizes the photo for profile display. Phone and email are contact fields and do not use OTP or email verification in this release. Click your photo or initial at the top right to open My profile. Sign out is on the same page.

New accounts complete the profile before posting a journey or fare offer. New drivers also require staff approval. Existing accounts can keep using their saved trips and complete Profile when convenient. Upgrading renames the original desk staff account to admin and retains its existing password. Existing client and driver credentials are retained. Sign in once per role after upgrading.

To recover a local starter or registered user's password, use the operator terminal:

    .\.venv\Scripts\python.exe setup_accounts.py --reset admin

Replace admin with the username. The new password is printed once and the old sessions are revoked. Ordinary site users cannot run this operation through the website.

## Driver and taxi reviews

After a trip is completed, its client can open **My trips → Review this trip**, give separate 1–5 ratings to the driver and the taxi, and optionally comment on each. Tips remain separate. Each trip allows one review. The driver sees the review on the trip receipt.

Matching listings and the driver’s Profile show separate averages, review counts and the three most recent written comments per subject. A driver rating follows the account. A taxi rating follows its registration number. Each new offer saves the vehicle and pickup remarks shown at booking, even if the driver edits their profile later. Older offers without a saved number support a driver review only.

The offline make/model picker includes Indian-market cars, older taxis and international options. Type any missing make or model directly. The international list incorporates the MIT-licensed 2019 car-makes-models-data catalogue by Sergiy Meschanchuk. See CATALOG-LICENSE.txt and https://github.com/Savage3D/car-makes-models-data.

## Try a complete trip

- Sign in as Maya and request the sample airport-to-Thrissur taxi. A fresh database seeds the sample journey for tomorrow. On an upgraded database, publish new legs and requests if their dates have passed.
- Sign in as Devan. In My trips, either agree to the base fare or open Edit fare before agreement. Choose a supplement and send the price to the client. On a new driver-initiated offer, the editor is on the match card.
- The base is one-third of the sample regular fare for the client's segment, rounded up to the next whole rupee. Devan can choose zero supplement or any whole-rupee amount from ₹500 through ₹700. For the seeded ₹1,560 segment the base is ₹520. Choosing ₹600 extra makes the offer ₹1,120.
- Maya reviews the breakdown and agrees to the displayed amount. A changed quote requires a fresh acceptance. As soon as the booking is confirmed its fare is locked.
- Devan starts and completes the trip. Maya may leave the tip blank or record an optional whole-rupee tip. A ₹50 tip brings the receipt total to ₹1,170. The tip belongs to the driver. This pilot records the amount for direct settlement and does not charge a payment method.
- All pickup, departure and original-booking deadline inputs use a date plus an hour, minute and explicit AM/PM selector. Travel times use India Standard Time regardless of browser time zone. 12 AM is midnight and 12 PM is noon.

## Other platforms and development

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements-dev.txt
    .venv/bin/python launch_postgres.py

Run python -m unittest discover -s tests -v using the virtual environment. API documentation is available at /docs. PGHOST, PGPORT, PGDATABASE and PGUSER select the PostgreSQL target. See UPGRADE.md for passwords and backups. FAIRTAXI_DB selects the source SQLite path or the optional SQLite backend.

- accounts.py implements registration, role-specific login, logout and expiring sessions. Administrative credentials are provisioned locally.
- app.py manages individual driver approvals, offers and their revisions, bookings and tips. Updates are transactional.
- matching.py implements corridor route and time checks. Distances, travel times and fares are illustrative.
- web/ contains the UI, login forms, AM/PM date controls and route schematic.

Use the website locally for this pilot. Public hosting, identity verification, live road routing, payment collection and an Android release are separate milestones.


## Admin trip monitor and account lists

Open /operations. The Trip monitor opens on Ongoing, which means the driver has started the confirmed trip. Awaiting pickup shows confirmed bookings. Pending offers are waiting for the other party to agree. Suggested matches shows compatible open legs and requests without a pending offer for that pair. Completed includes the receipt and any recorded tip. Closed includes cancelled, declined, expired and superseded offers.

The monitor refreshes every 15 seconds while visible. Each trip lists its driver and client, route, pickup time in IST, group size and fare. New booking transitions record their timestamps. Older trips retain their saved status and show any available check-ins.

Open Clients or Drivers to see the corresponding registered accounts, including accounts still completing a profile. The Drivers list shows approval and vehicle details when supplied. Staff approve each driver once. Publishing an eligible trip then makes it available to matching clients automatically.

Pending offers identify the participant who must respond. An unapproved driver sees their approval status on My route and can refresh it there.
