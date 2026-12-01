# University Portal Accessibility Audit

Automated accessibility and interaction-cost audit of Brazilian university websites (USP, Unicamp, UFMG, UFRGS, UFV). The script uses [Playwright](https://playwright.dev/python/) to walk through two typical user journeys on each portal and runs [axe-core](https://github.com/dequelabs/axe-core) on every page it visits.

## Flows

- **Candidate flow** — from the university homepage to the admissions page and then to the current admission notice (*edital*). For USP it also opens the final resolution.
- **Researcher flow** — on the library catalog: submits an empty search (to capture the validation/error state), searches for `Human-Computer Interaction`, opens the results and then the first record's details.

For each flow the script records how long it took and how many clicks and keystrokes it needed.

## Setup

Requires Python 3.10+.

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## Usage

```bash
python main.py
```

Options:

| Flag | Default | Description |
|------|---------|-------------|
| `--urls` | `urls.json` | JSON file with each university's `homepage` and `library_url` |
| `--results` | `./audit_results` | Directory where the CSV files are written |
| `--headed` | off | Show the Chromium window instead of running headless |
| `--delay` | `0` (or `$AUDIT_DELAY`) | Pause in seconds before each interaction |

Example: `python main.py --headed --delay 1`

## Output

Each run overwrites the files in the results directory:

- `interaction_metrics.csv` — `university, flow, duration_seconds, clicks, keystrokes`
- `axe_violations.csv` — `university, flow, step, violation_id, impact, description`
- `flow_errors.csv` — `university, flow, step, error_type, error` (steps that could not be completed)

## Adding or fixing a university

1. Add an entry to `urls.json` with `homepage` and `library_url`.
2. Add a matching key to `selectors_map` in `main.py` with the CSS selectors for that site. Universities without selectors are skipped.

The selectors depend on each site's current layout, so they break when a portal is redesigned. Check `flow_errors.csv` after a run to find which ones need updating.
