# Fair Taxi development workspace

This project matches one private passenger group to an empty part of a driver's existing journey. Read README.md for setup. Use matching.py for travel rules, app.py for booking state and permissions, and web/ for the mobile interface. The same evaluate function serves driver and passenger search.

When asked to run the pilot, use the project virtual environment, install requirements-dev.txt, run python -m unittest discover -s tests -v and then launch python -m uvicorn app:app --host 127.0.0.1 --port 8000. On Windows use .venv\Scripts\python.exe. Use a separate FAIRTAXI_DB file for manual test data if the user is already running a pilot. Tests use a temporary database.

Preserve these booking rules when editing the project.

- Confirm one passenger request and one driver leg atomically. Retry acceptance returns the original booking.
- Confirm offers only with consent from the other person. Recheck availability, route and time on acceptance.
- Compute fares from the passenger segment. The pilot uses illustrative rupee amounts with zero commission.
- Account for waiting and the arrival buffer before a driver's original pickup. Times entered in the UI use IST.
- Use the authenticated account role for every action. Set up starter credentials with setup_accounts.py before launching.

Version 2 uses web/diagram.js to draw schematic routes from the corridor stops. New check-in state is stored in the checkins table. Trip updates are role-specific. Later-pickup suggestions require explicit passenger consent before extending a request window.

Version 3 saves the one-third base plus an optional driver supplement of ₹500–₹700. Changed offers must be reviewed at the current revision. Tips are optional after completion and stored separately. Display all journey clocks in 12-hour IST.

Version 4 provides independent client, driver and staff portals. For API requests, send X-FairTaxi-Portal for the active portal and authenticate using its matching role cookie. Store profile details and photos privately.

Version 5 shares the vehicle description, registration and pickup remarks with matched clients. Snapshot these on each new offer. Reviews require a completed trip and its client. Driver ratings follow the account and taxi ratings follow the saved registration.

Version 6 runs locally. Keep external navigation optional, automatic matches limited to supported routes, contacts scoped to the active booking, and payment receipts separate from calculated fares. Classification of posts uses server time and preserves booking history.
