# Implementation Plan

This plan follows the requested phased rollout. Features are not considered
complete until implemented and verified; unavailable workflows must be labeled
as such in the application.

## Phase status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Audit, implementation plan, and technical architecture | Complete |
| 2 | Desktop foundation, navigation, and data-backed dashboard | Complete (dashboard now reads the database; visual refinement remains) |
| 3 | SQLite/SQLAlchemy database and product management | Complete (incl. listing templates and renewal tracking; lightweight column migration for older databases) |
| 4 | Image library, selection, and product image assignment | Implemented in basic form (register, exists check, assign; no previews/ordering yet) |
| 5 | CSV/XLSX import, mapping, validation, and results | CSV import implemented (legacy schemas, validation, per-row errors, batch history); XLSX and column mapping pending |
| 6 | Publishing queue and job lifecycle | Implemented as a manual checklist only (add / mark done / cancel); no posting automation |
| 7 | Account/session and supported group workflows | Account labels and group management implemented; no login, session, or group-posting workflows |
| 8 | History, settings, and diagnostics | Activity history, settings, and Commerce Manager catalogue feed export implemented; diagnostics/backup/restore pending |
| 9 | Tests, performance, and security review | Backend test suite added; full review pending |
| 10 | Windows packaging and distribution documentation | Spec + build scripts ready and Linux-verified; Windows build must be run on Windows (no cross-compile) |

## Phase 1 — Audit and architecture

Document the current entry point, imports, CSV schemas, browser flow, session
handling, and risks. Establish boundaries for the future UI, application
services, persistence, browser integration, and local file handling.

**Acceptance:** the three requested planning documents accurately distinguish
existing functionality from planned functionality.

## Phase 2 — Desktop foundation

Create a separate CustomTkinter entry point with the requested navigation,
design palette, page headers, and initial dashboard. Dashboard values must come
from existing CSV rows or later persistent application data. Until those
features exist, show explicit unavailable/empty states instead of invented
queue, history, or account-security data.

**Acceptance:** the dashboard starts without opening a browser, reports actual
CSV row counts, remains usable at 1366x768, and labels unfinished screens.

**Current delivery:** the sidebar, navigation, and dashboard are implemented;
the dashboard now reports live database counts (products, vehicles, groups,
pending checklist items) and recent activity. Remaining Phase 2 work is
visual refinement.

## Phase 3 — Data and products

Add a local SQLite database, SQLAlchemy models, migrations, and CRUD services.
Implement product validation and list/search/filter workflows with tests.

**Current delivery:** `marketplace_manager/database.py` defines the SQLAlchemy
2.0 models (products, vehicles, groups, images, import batches, queue jobs,
activity log, account labels, settings) stored in a per-user data directory
(`%LOCALAPPDATA%\Listora` on Windows, `~/.listora` elsewhere, overridable via
`LISTORA_DATA_DIR`). `marketplace_manager/services.py` provides validated CRUD,
search, and status filtering for products and vehicles, wired into the
Products page. Listing templates (placeholder title/description text, seeded
defaults, apply/preview in the UI) and renewal tracking (published/renewed
dates, stale-listing detection, Dashboard Renewals due panel) are
implemented. `init_db` creates missing tables and adds post-release
columns (`published_at`, `last_renewed_at`) to existing databases via a
lightweight SQLite migration; a full migration framework is not used.

## Phase 4 — Image library

Add native multi-file/folder selection, local references, image validation,
preview metadata, ordering, and product assignments. Missing image paths must
be reported rather than silently substituted.

**Current delivery (basic form):** multi-file selection, extension/existence
validation, local file references with a found/missing indicator, and
assignment to a product or vehicle. Removing an image deletes only the
library record, never the file. Previews, ordering, and folder import are
pending.

## Phase 5 — Bulk import

Preserve both legacy CSV schemas, add CSV/XLSX preview and column mapping,
validate rows before insertion, and provide clear import summaries.

**Current delivery (CSV):** both legacy schemas import from the bundled files
or a user-chosen CSV. Rows are validated (title required, numeric price,
integer year/mileage); invalid rows are skipped with per-row error messages,
groups are created/linked from the `Groups` column, and each import is
recorded as a batch shown on the Bulk Import page. XLSX support, preview, and
column mapping are pending.

## Phase 6 — Queue

Implement a database-backed job lifecycle and user-confirmed queue controls.
Use safe defaults and simulated results in tests. Do not implement repetitive
reposting, artificial engagement, rate-limit evasion, or automatic deletion
for visibility manipulation.

**Current delivery:** the queue is a manual publishing checklist. The user
adds a product/vehicle, posts it themselves on Facebook, then marks it done
(or cancels). The app never posts, reposts, renews, or deletes listings; marking a
checklist item done records the listing as published locally so renewal
tracking can remind the user to refresh it themselves.

## Phase 7 — Account and group workflows

Only implement user-controlled visible login and supported group selection.
Never collect passwords, bypass authentication challenges, or circumvent group
moderation. Session storage requires a threat review before use.

**Current delivery:** account *labels* only (no passwords, cookies, or
sessions stored or checked) and group-name management with usage counts. No
login or group-posting workflow is implemented.

## Phase 8 — History, settings, and diagnostics

Implement persistent activity, local diagnostics with sensitive data redaction,
settings, backup/restore, and export.

**Current delivery:** a persistent activity log (Publishing History page),
settings (currency symbol, renewal reminder window; data
directory/database path display), and a
Facebook Shops / Meta Commerce Manager catalogue feed export
(`marketplace_manager/catalogue.py`, Catalogue Export page): items and
vehicles feed CSVs generated locally for the user to upload themselves
through Commerce Manager. Rows missing a price or a publicly reachable
image URL are skipped and reported; archived listings are excluded.
Diagnostics and backup/restore are pending.

## Phase 9 — Verification and security

Run focused tests after each feature, then the full test suite. Mock browser
automation. Do not publish to real accounts in tests. Review session handling,
file access, logging, database restore, and UI thread safety.

**Current delivery:** `tests/test_backend.py` covers product/vehicle CRUD and
validation, groups, CSV import (including skipped invalid rows), image
registration, queue lifecycle, settings, account labels, dashboard stats, and
activity logging against a temporary database; `tests/test_catalogue.py`
covers the Commerce Manager feed export (row format, condition mapping,
skipped rows, image URL resolution); `tests/test_templates_renewals.py`
covers template CRUD/rendering/apply, seeded defaults, renewal staleness,
queue-completion publishing, and migration of a pre-existing database. The legacy dashboard-data
tests still pass. A full security review is pending.

## Phase 10 — Windows distribution

Add a PyInstaller configuration, first-run initialization, user-data paths,
and installation/build/security documentation. Verify a clean Windows build.

**Current delivery:** `listora.spec` (onedir, windowed, UPX off, legacy
Selenium automation excluded from the bundle), `build_windows.bat`, and
`build_linux.sh` are in place, and `desktop_app.py` resolves bundled
resources (the example CSVs) both from source and when frozen. The spec was
verified by building and smoke-running the Linux binary; PyInstaller does
not cross-compile, so `dist\Listora\Listora.exe` itself is produced by
running `build_windows.bat` on Windows. User data already lives in
`%LOCALAPPDATA%\Listora`, outside the app folder, so upgrades keep data.
Still pending: a verified clean Windows build, code signing (unsigned
builds trigger a SmartScreen "unknown publisher" warning), a custom icon,
and an installer.

## Current limitations

The desktop app does not post to Facebook or automate a browser in any way;
publishing is a manual checklist, and the catalogue export only generates a
feed file for the user to upload through Meta Commerce Manager. XLSX import,
column mapping, image
previews/ordering, diagnostics, and backup/restore
are not implemented. Windows packaging is ready to build
(`build_windows.bat` + `listora.spec`, Linux-verified) but the .exe itself
must be built on Windows and is unsigned. The existing `main.py` automation
remains separate and can still affect live accounts if explicitly run; the
desktop UI must not invoke it.
