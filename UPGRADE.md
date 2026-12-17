# Start Fair Taxi with PostgreSQL on Windows

## Already using v8.1 with PostgreSQL

1. Stop the old server. Keep the old folder and a separate backup of the database.
2. Extract FairTaxi-v9 into a new folder. Open that folder in VS Code and use the same PGHOST, PGPORT, PGUSER and PGDATABASE settings as before.
3. Run `.\start.bat` and verify the target printed in the terminal. The existing v8.1 schema marker is intentional. Startup adds query indexes without replacing accounts or trips.
4. If asked to create a fresh dataset or import SQLite, stop and check the target. No reimport is necessary for a working v8.1 PostgreSQL installation. Confirm your account, trip history and payment records before retiring the old folder.

## First installation or migration from SQLite

1. Stop v8 in VS Code with Ctrl+C. Keep your v8 folder and SQLite file. Extract v9 into a new folder.
2. Install PostgreSQL locally using the Windows installer at https://www.postgresql.org/download/windows/. Include the server and command-line tools. Remember the administrator password selected in the installer. The local pilot requires no hosting subscription.
3. Open **SQL Shell (psql)** from the Windows Start menu and connect to the local server as its administrator. Run these lines individually. The middle command prompts privately for the new Fair Taxi database role password.

```sql
CREATE ROLE fairtaxi_app LOGIN;
\password fairtaxi_app
CREATE DATABASE fairtaxi OWNER fairtaxi_app;
```

If this database and role already exist, reuse them. The application works inside its own schema named fairtaxi. The role must be able to create a schema in the selected database.

## Import and run in VS Code

1. Open the extracted folder containing start.bat. Install Python 3.12 with the Windows Python launcher if needed.
2. Open a PowerShell terminal in VS Code and run `.\start.bat`. The launcher installs dependencies, connects to localhost port 5432, and asks for the PostgreSQL role password if required.
3. **For your existing v8 records, press Enter at the first database import prompt** to use the displayed file, normally `%LOCALAPPDATA%\FairTaxi\fairtaxi.sqlite3`. If you previously used a custom path, enter that full path. Use NEW only if you want fresh accounts and sample journeys.
4. Wait for the verified row counts and the commit message. Open http://127.0.0.1:8000. The client, driver and admin paths are /client, /driver and /operations. Use your existing Fair Taxi logins. The PostgreSQL role password is for the launcher.
5. Check an existing profile, trip and receipt. Subsequent starts reuse the same PostgreSQL schema. Run one version of the pilot at a time during the switch.

The import opens SQLite read-only and compares every imported row across all twelve tables, including photos, credentials, reviews and payments. An error rolls back the new schema and data together. Explicit imports into an existing Fair Taxi schema are refused. Automatic imports target v8 format. Upgrade earlier databases with v8 first.

## Connection settings and backups

Set PGHOST, PGPORT, PGDATABASE and PGUSER in PowerShell to override the defaults. For instance, `$env:PGPORT = "5433"` selects port 5433. A per-user PostgreSQL password file can supply credentials to the launcher and operator commands. On Windows this is `%APPDATA%\postgresql\pgpass.conf`. Keep local passwords outside the project.

The launcher looks for pg_dump and pg_restore in the matching PostgreSQL version's standard Windows bin folder and on PATH. For a custom installation set `$env:FAIRTAXI_PG_BIN` to its bin folder. Each day at startup it creates a custom-format archive under the SQLite data directory's backups/postgres folder, typically `%LOCALAPPDATA%\FairTaxi\backups\postgres`. It reads the archive through pg_restore before publishing it. Copy archives to another drive for protection against disk loss. To test restoration, create a separate empty database owned by fairtaxi_app, then run the command below with your own database name and backup path.

```powershell
pg_restore --exit-on-error --single-transaction --no-owner -h 127.0.0.1 -U fairtaxi_app -d fairtaxi_restore_test "C:\path\to\backup.dump"
```

For v8 SQLite compatibility, `.\start-sqlite.bat` opens the SQLite copy. Changes made after migration are stored in the selected backend. The two copies do not synchronize. The normal PostgreSQL launcher binds the website to this PC's loopback address.

## How matching works in the pilot

**Returning after a drop-off.** Devan drops off his original passenger at Kochi Airport. He posts Kochi Airport to Nilambur with departure between 2:00 PM and 2:30 PM IST. A client at the airport who can board at 2:10 PM and needs Thrissur fits the direction and time window, subject to passenger and bag capacity. A client leaving Thrissur for the airport is travelling in the opposite direction.

**On my way to a booked pickup.** Devan can leave Nilambur between 11:50 AM and 12:00 PM IST. His original passenger has a 4:00 PM pickup at Kochi Airport. With a 15-minute buffer, Devan must reach the airport by 3:45 PM. In the pilot model, leaving at 11:50 AM puts him at Thrissur around 2:20 PM and the airport around 3:40 PM. A Thrissur client ready at 2:20 PM can fit. Waiting until 2:40 PM would move airport arrival to around 4:00 PM and the match is excluded. Travel times are illustrative.

Earliest and latest departure always refer to leaving the driver's starting point. The client enters a boarding window at their own pickup point. Ready now fills the next 30 minutes. Schedule lets the client choose the window.

## Example receipt

On a ₹1,560 regular segment the base is ₹520. A ₹600 supplement agreed before confirmation brings the fare to ₹1,120. A ₹50 tip after completion brings the total to ₹1,170. If the driver records ₹1,120 by UPI, both portals show ₹50 outstanding. After the driver records ₹50 in cash, both show Paid in full.
