"""Credentials generated only for disposable test databases."""
import secrets
from backend import core

TEST_PASSWORD=secrets.token_urlsafe(24)


def init_test_db():
 core.init(initial_password=TEST_PASSWORD,demo_password=TEST_PASSWORD)
