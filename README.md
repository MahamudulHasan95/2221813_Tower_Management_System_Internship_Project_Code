# Tower Management System Internship Project

A local internship demonstration of tower operations, account administration, alarm handling, maintenance workflows, and simulated equipment control. This repository contains source code and fictional demonstration records. It does not connect to live towers, production networks, or remote CCTV systems.

## Live System Demonstration

- [Arknetics Ltd. Administration Portal](https://tower-management-system-tower-security.onrender.com/platform/login/)
- [Customer Organization Portal](https://tower-management-system-tower-security.onrender.com/customer/login/)
- [Virtual Equipment Control Platform](https://tower-management-system-tower-security.onrender.com/controller/)

The live application is hosted on Render's free tier and may take approximately 50 seconds or longer to wake up after inactivity.

## Project Presentation

- [View Tower Management System Presentation](https://docs.google.com/presentation/d/1xhILelDquFf7bt6gCXUqVofdtwA7Y_Ot/edit?usp=sharing&ouid=109261147995534176611&rtpof=true&sd=true)

## Features

- Separate Arknetics platform and customer organization login portals
- Role and organization scoped access for owner, platform administrators, organization administrators, NOC managers, engineers, and technicians
- Tower, equipment, assignment, alarm, maintenance, activity, and reporting workflows
- Virtual controller that changes simulated equipment readings and conditions
- Local monitoring history, map views, alarm presentation, and optional browser audio
- Local webcam capture for the CCTV demonstration, with authenticated media access
- SQLite persistence, session expiration, CSRF checks, and password recovery workflows

## Stack and architecture

The frontend uses HTML, CSS, and JavaScript. The backend uses Python and SQLite. `backend/standalone.py` provides the dependency free local HTTP server; optional Django uses the same service layer and database through `backend/django_urls.py`. `backend/core.py` enforces authentication and scoped permissions. A background worker generates simulated telemetry and alarms. All equipment changes in the controller are virtual.

| Folder | Purpose |
| --- | --- |
| `backend/` | Authentication, authorization, persistence, telemetry, controller, and media service |
| `platform/login/`, `customer/login/` | Separate login entry points |
| `controller/` | Virtual equipment control interface |
| `static/` | Frontend code and approved image assets |
| `tests/` | Disposable database integration checks and optional browser checks |

## Install and start

Use Python 3.10 or newer. Open this folder in VS Code and use its terminal. No external service is needed for the standalone server.

### Windows

1. Run `python -m backend.setup` in the project folder. Enter and confirm a new Main Owner password when prompted. `setup-project.bat` also creates a virtual environment, optionally installs Django, and runs this setup.
2. Store `owner-recovery-code.txt` and `initial-demo-credentials.txt` securely. Both are generated locally and ignored by Git. The second file contains independent random credentials for the fictional demo accounts. Change or reset them through authorized account management before wider use.
3. Run `start-project.bat`, or run `python -m backend.standalone` in the VS Code terminal.
4. Open `http://localhost:8000/platform/login/` for platform roles or `http://localhost:8000/customer/login/` for customer roles. The virtual controller is at `http://localhost:8000/controller/` and requires the Main Owner account.
5. Stop the server with Ctrl+C. Keep the local SQLite database and media folder private when moving or backing up an installation.

### Linux or macOS

Run `python3 -m backend.setup`, then `./start-project.sh` or `python3 -m backend.standalone`.

The optional Django dependency is listed in `requirements.txt`. After installation and setup, use `python manage.py runserver 127.0.0.1:8000 --noreload` instead of the standalone server. Do not run both on the same port.

## Initial accounts and access

Setup creates one Main Owner account using the password supplied by the installer. Fictional platform and customer accounts receive random, independent initial passwords recorded only in the local ignored credentials file. Account IDs and roles are in the fictional seed data. The owner can administer platform accounts; authorized customer administrators manage their own organization. NOC, engineer, and technician permissions are limited by role, organization, site assignment, and configured capabilities.

A fresh SQLite database is initialized only during first run. Starting the server before setup produces an instruction to run setup. Existing databases are not reseeded or overwritten by setup. The owner recovery code is local, private, and single use. Other users request recovery and are reset by an authorized administrator.

## Simulation and privacy

Equipment readings, faults, controller scenarios, site coordinates, and customer records in this repository are fictional demonstrations. The controller does not operate physical devices. The CCTV feature uses a local webcam only after browser permission and stores captures in the private local `media/` directory. Network map tiles may be loaded from OpenStreetMap; the local fallback map is available offline.

The database, login history, session records, generated credentials, recovery codes, recordings, snapshots, logs, caches, and personal environment settings are excluded from Git. Keep the server bound to localhost. This project demonstrates security controls for an internship and is not a production deployment. Browsers may offer to save passwords independently of the application.

## Verification

Run `python -m unittest discover -s tests -p "test_*.py"` for backend checks. Optional browser scripts require Playwright and Chromium; no browser dependency is installed by the normal setup. Tests use disposable databases and generate their own test credentials.
