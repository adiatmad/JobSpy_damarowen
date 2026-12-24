# Teman Cari Kerja

**Search several job boards at once, compare salaries with the official minimum wage, and track your applications.** The app is in Indonesian: [jobspydamarowen.streamlit.app](https://jobspydamarowen.streamlit.app/)

![Search results in the app, with one card per job. The jobs shown are made up.](docs/images/search-results.png)

*The jobs in this picture are made up.*

## What it does

- Searches Indeed and LinkedIn together, with JobStreet and boards for work abroad as options.
- Lists open jobs from company career pages on BambooHR in a tab of its own, including NGOs and climate organisations. Search by place, keyword or both, or repeat a normal search there with one press. BambooHR keeps these pages out of Google, so a Google search cannot find them. You can also paste a BambooHR link to read that company or job directly.
- Removes old and duplicate listings, and puts the closest matches first. You can also sort by date or salary, and show only remote, hybrid or on-site jobs.
- Matches common Indonesian and English job words. "Admin" also finds "Administrasi".
- Shows each job as a card with its salary, a link to the original page and your status, such as *Dilamar* (applied) or *Wawancara* (interview).
- Reads the salary from the job board or the description, and compares it with this year's minimum wage (UMK) of that city. A range that starts below the minimum says *Mulai di bawah UMK*. Daily and weekly wages are shown, but not compared.
- Says so when a board blocks or limits the search. No results and a failed search are different things.
- Gives direct links to the same search on JobStreet, Glints, Kalibrr and Google.
- Keeps your list in a CSV file that you download and open again later, also after you saved it in Excel.

## Your data

The app has no accounts and no database. Your list and applications are not saved on the server and other visitors cannot see them. **Download your list before you close the page.**

## Limits

- Indeed is the most reliable source. LinkedIn works but sometimes limits searches. JobStreet blocked the live app when tested on 22 December 2026.
- Job boards can change this at any time. See the [test results](docs/deployment.md#which-job-boards-work-from-a-cloud-server).
- LinkedIn search results have no description, so salary is usually missing there.
- The same search within 15 minutes shows the same results again. This keeps the number of requests low. A search where a board failed is always repeated.
- BambooHR jobs come from a free public file that someone else refreshes once a day. A job may have closed since then, and a company missing from that file is missing here too. If the file goes offline, only that tab stops working.
- Automated searching may be against a job board's terms. Keep searches small and personal.
- A listing in the results is not proof that the job is real or still open. Check the original page.
- From 1 January 2027 the app uses the minimum wages in `umk_2027.csv`. It has 130 places: Jakarta, Java, Banten, Bali, Batam and Makassar, as announced by 24 December 2026. For other places it then shows no comparison. To add one, copy its line from `umk_2026.csv` and change the number. Each year needs its own file.

## Run it yourself

Python 3.12 is recommended.

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows, you can double-click `bootstrap-jobspy.vbs` instead. It needs Python 3.12, and it downloads the newest version each time.

Tests:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Files

| File | Job |
|---|---|
| `app.py` | The screen |
| `scraper.py` | One job board at a time, through [JobSpy](https://github.com/speedyapply/JobSpy) |
| `search_engine.py` | All chosen boards together, and what went wrong |
| `pipeline.py` | Dates, links, duplicates, work type |
| `bamboohr.py` | Jobs from company career pages on BambooHR |
| `intelligence.py` | Match score, from the words in the listing only. No AI |
| `salary.py`, `umk_2026.csv`, `umk_2027.csv` | Salary reading and minimum wages |
| `saved_jobs.py` | The visitor's list and its CSV file |
| `opportunity.py` | Research notes for one job |
| `guide.py` | The guide tab |
| `discovery.py` | Optional SearXNG search. Off unless `SEARXNG_URL` is set |

### Optional discovery

Set `SEARXNG_URL` to add results from a SearXNG server. `JOBSPY_SCRAPLING=1` or `JOBSPY_CRAWL4AI=1` reads a few of those pages in full; install `requirements-discovery.txt` first.

## Credits

- Job board scraping: [JobSpy](https://github.com/speedyapply/JobSpy) (MIT)
- BambooHR jobs: [Stapply's open dataset](https://github.com/kalil0321/ats-scrapers), CC0
- Minimum wages: [Nafkah](https://nafkah.adenaufal.com/), CC-BY-4.0, from the 2026 governors' decrees. 2027: governors' decrees, read from [InfoLoker](https://infoloker.co.id/info-ump) and checked against news reports for West Java, Central Java, Banten and Bali. Batam: [ICB Data](https://www.icbdata.com/blog/ump-umk-2027)

## AI-assisted development

AI tools supported the design, code and documentation. The human maintainer reviews and approves the changes.
