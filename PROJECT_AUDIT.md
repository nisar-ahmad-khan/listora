# Project Audit

## Baseline at the start of this implementation

The tracked baseline consisted of `main.py`, the `helpers` package, two CSV
examples, and project documentation. At that point there was no desktop UI,
database, test suite, packaging configuration, or application settings layer.

The working tree already contains local changes to the Firefox driver setup and
installation instructions. These were preserved during this audit.

## Entry point and dependencies

- `main.py` runs immediately when executed: it creates a Selenium session,
  checks login, loads both CSV files, and calls the listing workflow.
- Pylance import analysis finds Selenium as the only third-party import in the
  current Python source. `csv`, `os`, `pickle`, `random`, and `time` are from
  the standard library.
- The source import audit found Selenium as its only third-party dependency.
  The desktop foundation added CustomTkinter to `requirements.txt`. The
  previous README instructions mentioned `webdriver-manager` and
  `pickle-mixin`, neither of which is imported by the source; Python's `pickle`
  module is built in.
- The available development interpreter is Python 3.14.6 with Tk 8.6. This
  does not verify behavior on the requested Python 3.11 baseline.

## Existing workflows

- `helpers/csv_helper.py` reads a named file from `csvs/` with
  `csv.DictReader`.
- `helpers/listing_helper.py` builds item and vehicle forms, attaches local
  image paths, searches by title, deletes a matching existing listing, then
  publishes a replacement. A failed first publish is retried once.
- The listing workflow also supports posting listings to semicolon-separated
  group names.
- At the time of the initial audit, `helpers/scraper.py` used Firefox. It now
  configures Chrome through Selenium Manager, waits for page elements, and
  stores login cookies in a local pickle file under `cookies/`.

The CSV examples define these legacy schemas:

- Items: `Title`, `Photos Folder`, `Photos Names`, `Price`, `Category`,
  `Condition`, `Brand`, `Description`, `Location`, `Groups`.
- Vehicles: `Photos Folder`, `Photos Names`, `Vehicle Type`, `Year`, `Make`,
  `Model`, `Mileage`, `Fuel Type`, `Price`, `Description`, `Location`,
  `Groups`.

## Risks and gaps

- Running `main.py` can modify live Marketplace listings and group posts; it
  is not a dry-run or user-confirmed queue.
- Replacing a listing to influence visibility is explicitly out of scope for
  the new application. No automated publishing will be exposed in the Phase 2
  UI.
- Selenium selectors depend on Facebook's changing page structure and have no
  automated tests.
- Several scraper methods use broad exception handlers and terminate the
  process with `exit()`, making errors difficult to recover from or explain.
- `pickle.load` must not be used on untrusted or modified session files.
  Cookies are sensitive authentication material; the current implementation
  does not encrypt them or apply explicit Windows ACLs.
- CSV validation is minimal. The CSV helper catches all exceptions and reports
  them as missing files, obscuring parse and permission errors.
- The application has no persistent product model, job history, diagnostics,
  or structured settings.
- The working tree includes a local virtual environment, but the repository
  does not provide a test or build configuration for it.

## Audit conclusion

The safe first increment is a separate desktop entry point that only reads the
legacy CSV files for dashboard counts. Product editing, database-backed
statistics, account/session operations, and any publishing workflow remain
unimplemented until their own phases and safety checks.

## Implementation since the baseline

The Phase 2 foundation adds a CustomTkinter dashboard and navigation shell.
Dashboard listing and group counts are read from the two legacy CSV files.
Other screens show explicit planned-work states, and no browser or cookie
session is opened or inspected. Two unit tests cover CSV count aggregation and
missing-file errors; this is not yet a comprehensive application test suite.
