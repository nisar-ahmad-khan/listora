# Implementation Plan

This plan follows the requested phased rollout. Features are not considered
complete until implemented and verified; unavailable workflows must be labeled
as such in the application.

## Phase status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Audit, implementation plan, and technical architecture | Complete |
| 2 | Desktop foundation, navigation, and data-backed dashboard | Foundation implemented; visual refinement remains |
| 3 | SQLite/SQLAlchemy database and product management | Pending |
| 4 | Image library, selection, and product image assignment | Pending |
| 5 | CSV/XLSX import, mapping, validation, and results | Pending |
| 6 | Publishing queue and job lifecycle | Pending |
| 7 | Account/session and supported group workflows | Pending |
| 8 | History, settings, and diagnostics | Pending |
| 9 | Tests, performance, and security review | Pending |
| 10 | Windows packaging and distribution documentation | Pending |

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

**Current delivery:** the sidebar, navigation, data-backed dashboard,
account-session disclaimer, CSV error state, and explicit placeholder screens
are implemented. Automated startup/navigation smoke checks and CSV unit tests
pass. The remaining Phase 2 work is visual refinement; later product workflows
are not represented as working features.

## Phase 3 — Data and products

Add a local SQLite database, SQLAlchemy models, migrations, and CRUD services.
Implement product validation and list/search/filter workflows with tests.

## Phase 4 — Image library

Add native multi-file/folder selection, local references, image validation,
preview metadata, ordering, and product assignments. Missing image paths must
be reported rather than silently substituted.

## Phase 5 — Bulk import

Preserve both legacy CSV schemas, add CSV/XLSX preview and column mapping,
validate rows before insertion, and provide clear import summaries.

## Phase 6 — Queue

Implement a database-backed job lifecycle and user-confirmed queue controls.
Use safe defaults and simulated results in tests. Do not implement repetitive
reposting, artificial engagement, rate-limit evasion, or automatic deletion
for visibility manipulation.

## Phase 7 — Account and group workflows

Only implement user-controlled visible login and supported group selection.
Never collect passwords, bypass authentication challenges, or circumvent group
moderation. Session storage requires a threat review before use.

## Phase 8 — History, settings, and diagnostics

Implement persistent activity, local diagnostics with sensitive data redaction,
settings, backup/restore, and export.

## Phase 9 — Verification and security

Run focused tests after each feature, then the full test suite. Mock browser
automation. Do not publish to real accounts in tests. Review session handling,
file access, logging, database restore, and UI thread safety.

## Phase 10 — Windows distribution

Add a PyInstaller configuration, first-run initialization, user-data paths,
and installation/build/security documentation. Verify a clean Windows build.

## Current limitations

The first desktop increment does not yet edit products, import Excel, manage
images, store database records, manage accounts/groups, or publish listings.
The existing `main.py` automation remains separate and can still affect live
accounts if explicitly run; the new desktop UI must not invoke it.
