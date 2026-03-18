# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This is a home directory, not a single codebase. It contains many independent projects, primarily Python learning/practice projects from a 100 Days of Code bootcamp, located in `PycharmProjects/`.

## Project Locations

- `PycharmProjects/` — Python projects (Flask web apps, Tkinter GUIs, web scraping, APIs)
- `Development/` — contains chromedriver.exe for Selenium-based projects
- `davidcar84.github.io/` — personal portfolio/GitHub Pages site
- `MyFirstApp/` — simple HTML app

## Common Tech Stack (PycharmProjects)

**Web apps:** Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Bootstrap, Jinja2, SQLite/PostgreSQL
**GUIs:** Tkinter
**Web scraping:** BeautifulSoup4, Selenium (uses `Development/chromedriver.exe`)
**APIs:** requests, various third-party APIs (Sheety, Twilio, SendGrid, OpenWeatherMap, etc.)

## Running Projects

Each project is self-contained. Most Python projects run with:
```bash
python main.py
```

Flask projects typically require setting environment variables before running:
```bash
export FLASK_APP=main.py
flask run
```

Install dependencies per project:
```bash
pip install -r requirements.txt
```

Some projects use virtual environments (`venv/`) — activate before running:
```bash
source venv/Scripts/activate  # Windows
```

## Selenium Projects

Selenium projects require `chromedriver.exe` from `Development/`. Ensure the Chrome browser version matches the chromedriver version.
