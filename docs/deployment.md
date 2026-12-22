# Deployment notes

## Current setup

The public app runs on Streamlit Community Cloud from the `main` branch. It keeps no database: each visitor's list lives in their own session and in the CSV they download. Any host that runs Python 3.12 or the Dockerfile works.

## Which job boards work from a cloud server

Tested on 22 December 2026 with JobSpy 1.5.0 from a GitHub Actions server:

| Board | Result |
|---|---|
| Indeed Indonesia | Works, with descriptions and many salaries |
| LinkedIn | Works, but can stop early with HTTP 429 |
| JobStreet (SEEK) | Blocked with HTTP 403 |
| Glassdoor | Indonesia is not supported |
| Google Jobs | Unavailable in JobSpy |

The live app on Streamlit Community Cloud gave the same picture on the same day: Indeed worked in both searches, LinkedIn returned 20 jobs and was then rate-limited on the next search, and JobStreet was blocked.

## Container

    docker build -t teman-cari-kerja .
    docker run --rm -p 8501:8080 -e PORT=8080 teman-cari-kerja

Then open http://localhost:8501.
