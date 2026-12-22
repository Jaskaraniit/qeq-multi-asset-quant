"""qeq.infra.db: PostgreSQL access (P2-I01; P2-D07, P2-D08).

The only package that may import SQLAlchemy, Alembic or psycopg (import contract C11).
Importing it opens no connection and reads no environment variable.
"""
