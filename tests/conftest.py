"""Loaded for every test.

``secret_reports`` keeps the test database's password out of all reports (P1-D20);
``database_fixtures`` holds the fixtures of the integration and migration tests (P2-I01).
"""

pytest_plugins = ["secret_reports", "database_fixtures"]
