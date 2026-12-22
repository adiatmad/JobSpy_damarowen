# Feature Specification: Reliable Public Search

**Status:** In review
**Replaces:** 003-local-job-memory-retrieval, and the Google source in 004-multi-source-discovery.

## Problem

Checked in the live app and the code on 2026-12-22:
- JobSpy was pinned to 1.1.82. Google Jobs returned nothing, and blocked boards looked like empty ones.
- All visitors shared one SQLite list, so anyone could see and change someone else's applications.
- The Nafkah file address returned 404, and the app silently used older minimum wages.
- "5,5 juta" was read as 55 million, salary fields from job boards were ignored, "not a remote position" became Remote, links were lowercased, and jobs without a company were dropped.
- The results table had 18 columns in two languages.

## Acceptance criteria

1. A board that fails, or stops halfway, is named on the screen with the reason.
2. A blocked board is not asked again in the same search.
3. One visitor never sees another visitor's list. The app writes no list to disk.
4. A list can be downloaded and opened again. Rows with unknown statuses or non-web links are ignored.
5. Salary fields from the board win over the description. A single amount in a description needs a salary word before it.
6. The minimum wage shows its year. A location that cannot be matched shows no number. A range is compared by both ends: one that starts below the minimum says so.
7. The interface is in Indonesian.
8. Each job is a card with its salary, link and status, so nothing is cut off on a phone.
9. After every search the form folds away and the jobs come first.
10. The same search within 15 minutes is answered from memory, unless a board failed or a proxy was used.
11. Common Indonesian and English job words match each other, such as "admin" and "administrasi".
12. Text and buttons have a contrast of at least 4.5:1 in light and dark mode.
13. One press on **Simpan** saves a job, a message confirms it, and the visitor is reminded to download the list.
14. The guide is for job seekers, in plain Indonesian. It starts with how to read the results and names only buttons that exist.

## Decisions

- **No database.** Accounts would be needed to keep lists apart on a server, and that is more than this app needs now.
- **Minimum wages are a file in the repository.** A remote file moved without notice once already.
- **Nafkah's cost-of-living estimates are linked, not shown.** They depend on household and lifestyle, which the app does not know.
- **JobStreet is offered but off by default,** because it blocked the cloud server in testing. A direct link is always shown.
