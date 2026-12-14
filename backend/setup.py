"""Interactive first-run setup for a local TOMS database."""
from getpass import getpass
import sqlite3
from . import core


def main():
 if core.DB.exists():
  with sqlite3.connect(core.DB) as db:
   if db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='meta'").fetchone() and db.execute("SELECT 1 FROM meta WHERE key='initialized'").fetchone():
    raise SystemExit('This database is already initialized. Setup will not overwrite it.')
 print('Create the Main Owner password for this local installation.')
 first=getpass('New password (8-128 characters): ')
 second=getpass('Confirm password: ')
 if first!=second:raise SystemExit('Passwords did not match. No database was initialized.')
 if not 8<=len(first)<=128:raise SystemExit('Password must contain 8-128 characters. No database was initialized.')
 core.init(initial_password=first)
 print('Setup complete. Keep the generated recovery code and demo credentials files private.')


if __name__=='__main__':main()
