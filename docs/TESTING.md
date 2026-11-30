# Testing

Run everything from the project root:

```bash
pytest            # 130 tests, about 15 seconds, no API key and no internet needed
pytest tests/test_end_to_end.py -v   # only the end-to-end journeys (Phase 9)
```

No test calls the real Claude API. The Claude engine is tested with a fake client
(`FakeClient` in `tests/test_agent.py`) that plays back prepared responses, so tests are
free, fast and give the same result every time.

## What is tested

| File | Tests | What it proves |
|---|---|---|
| `test_structure.py` | 3 | Packages import, all six pages exist, storage stays inside the project |
| `test_db.py` | 5 | Tables are created; passwords are hashed; one company can't read another's rows |
| `test_data_processing.py` | 12 | File reading (CSV encodings, Excel), type detection, column mapping (English + Vietnamese), cleaning operations |
| `test_dataset_service.py` | 5 | Original file stays unchanged; cleaning creates a new version; every decision is logged |
| `test_analytics.py` | 6 | KPIs, trends, rankings and anomaly detection on small hand-checked data |
| `test_agent_tools.py` | 27 | All 10 agent tools run, return small JSON, match the dashboard numbers, refuse bad input |
| `test_agent.py` | 33 | Tool-calling loop, tool-call limit, refusals, API errors, Demo-mode routing |
| `test_phase8.py` | 20 | Plan and report approval, number verification, chat/report storage and isolation |
| `test_end_to_end.py` | 19 | Full user journeys with the two sample companies, bad uploads, every page renders |

## End-to-end journeys (Phase 9)

Each journey uses the same service functions that the pages call:

sign up → upload → quality report → map columns → approve cleaning → dashboard KPIs →
ask the AI analyst → approve and save a report → history.

| Company | Data | Checked |
|---|---|---|
| A | `company_a_sales.csv`: English headers, 2,020 rows with duplicates, `#VALUE!` numbers, "unknown" dates, negative quantities | Cleaning removes the problems; original file is read-only and unchanged; KPI totals agree with the breakdowns and with the agent's evidence; 8 questions (English and Vietnamese) all cite evidence and every number passes the check |
| B | `company_b_sales.xlsx`: Vietnamese headers, 800 rows, **no cost column** | Headers are mapped automatically; profit shows "—" instead of a wrong number; profit questions answer with revenue and say why |
| A + B | Both in one database | B cannot list, load or write A's datasets, chats or reports; files are in separate company folders |

Bad uploads that must be refused before anything is stored: empty file, `.exe`,
header-only CSV, duplicate column names, a broken Excel file, a file over the size limit,
and a dataset without the required columns.

A browser run (Playwright) of the same journeys for both companies found no errors.

## Bugs found in Phase 9 and fixed

1. **Demo mode on datasets without cost** ran profit tools that failed, so answers showed
   "Could not run" lines. It now switches to revenue analyses and explains that profit
   needs a cost column.
2. **Overview chart title** said "revenue and profit" for datasets with no profit. The title
   now says profit needs a cost column.
3. **Cleaning choices**: approving both "fill empty values" and "remove empty rows" for the
   same column silently made the removal do nothing. The page now warns about it.

## Known limits

- The real Claude API has never been called (no API key yet). Only the request format is
  checked, against the installed SDK, without sending anything.
- The number check catches numbers that are not in any tool result. It cannot tell whether a
  correct number is used in the wrong sentence.
- Demo mode picks tools by keywords, so unusual questions get a general overview.
