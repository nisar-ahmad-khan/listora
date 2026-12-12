# Technical Architecture

## Current architecture

The current application is a script-oriented flow:

1. `main.py` constructs a Selenium scraper and starts the login flow.
2. `helpers/csv_helper.py` reads item and vehicle records.
3. `helpers/listing_helper.py` removes/recreates listings and optionally
   shares them to groups.
4. `helpers/scraper.py` owns Firefox interaction and local pickle cookies.

There is no UI, service boundary, database, queue, or test harness today.

## Target boundaries

### UI layer

CustomTkinter screens own layout, navigation, dialogs, and user feedback only.
They must not contain Selenium calls, database query logic, or long-running
work. Worker results should be delivered through a thread-safe UI event queue.

### Application layer

Use focused services for products, imports, images, jobs, settings, and session
state. Services validate user input and expose meaningful domain errors to the
UI.

### Persistence layer

Use SQLite with SQLAlchemy and migrations. Keep normalized records for products,
images, accounts, groups, jobs, history, settings, and import batches. Database
access must not block the UI thread.

### Automation layer

Keep browser integration behind an explicit adapter invoked only by a user
confirmed workflow. Prefer supported publishing interfaces. Any browser login
must remain visible and user-controlled. Do not bypass challenges, security
controls, platform limits, or group moderation. The existing delete-and-repost
flow is not an acceptable replacement strategy for the new app.

### File and image layer

Store references to user-selected files instead of duplicating originals by
default. Validate readable image files and report stale references. Store
application-managed data under a per-user Windows data directory, not beside
the executable or in a public web directory.

### Security and session layer

Never request or store Facebook passwords. Treat cookies and session tokens as
secrets: redact them from logs, restrict local file access, and provide a clear
local deletion action. Do not unpickle untrusted data. Encryption/Windows
credential protection and session lifecycle checks must be decided before
replacing the legacy pickle mechanism.

## Phase 2 implementation boundary

The initial desktop shell is a separate entry point. Its dashboard can read
legacy CSV files for real item/vehicle row counts. It must not import or call
`main.py`, instantiate Selenium, read cookie contents, or imply that an account
session is valid. Queue and history values remain unavailable until their
database-backed phases are implemented.
