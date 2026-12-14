# Tower Management System Internship Project

A local internship demonstration of tower operations, account administration, alarm handling, maintenance workflows, and simulated equipment control. This repository contains source code and fictional demonstration records. It does not connect to live towers, production networks, or remote CCTV systems.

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

## Render free-tier academic demonstration

Create a **Python web service** from the `render-deployment` branch. Use `pip install -r requirements.txt` as the build command and `python3 -m backend.standalone` as the start command. Set the health-check path to `/healthz`. Do not run the interactive setup command on Render.

Configure these environment variables in Render's secret/environment settings:

| Name | Purpose |
| --- | --- |
| `TOMS_CLOUD_MODE` | Required; set to `1` to enable the Render listener and cloud request guards. |
| `TOMS_OWNER_PASSWORD` | Required; secret Main Owner password for a fresh database. Use 12–128 characters including uppercase, lowercase, a digit, and a symbol. |
| `RENDER_EXTERNAL_HOSTNAME` | Required; Render normally provides the exact public hostname. Requests with any other Host are rejected. |
| `PORT` | Required; Render normally provides it. The server binds to this port on `0.0.0.0`. |
| `PYTHON_VERSION` | Recommended; pin a fully qualified supported Python 3.10+ release. |
| `TOMS_DEMO_CREDENTIALS` | Optional secret JSON object mapping selected seeded, non-owner account IDs to distinct strong passwords. For example, configure account IDs needed for the demonstration. Unlisted accounts get random, undisclosed passwords. |
| `TOMS_OWNER_RECOVERY_CODE` | Optional distinct strong secret for single-use owner password recovery. No cloud recovery code is written to a file. |
| `TOMS_DB` | Optional SQLite path; use only a writable path. It remains temporary on a free web service. |

Cloud secrets are used only when a fresh database is initialized. Changing them later does not change passwords in an existing database. Cloud mode never writes the initial demo passwords or owner recovery code to credential files. Keep the account ID/password mapping and recovery code in Render's secret settings, and do not place secret values in commands, source, or logs. HTTP POST requests must have the exact `https://` origin matching `RENDER_EXTERNAL_HOSTNAME`; use the Render HTTPS URL.

Render free web services have an ephemeral filesystem and can spin down. A restart, redeploy, or spin down can erase the local SQLite database, including accounts, sessions, telemetry, alarms, and other changes, as well as camera recordings. The next start creates a fresh seeded demonstration database. This configuration is for a temporary academic demonstration, not durable or production use.
