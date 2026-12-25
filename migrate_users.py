
from sqlalchemy import text
from backend.database.db import engine


def migrate_users_table():
    with engine.begin() as conn:

        conn.execute(text("""
            CREATE TABLE users_new (
                id INTEGER PRIMARY KEY,
                google_id VARCHAR UNIQUE,
                email VARCHAR NOT NULL UNIQUE,
                full_name VARCHAR,
                profile_picture VARCHAR,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                hashed_password VARCHAR
            )
        """))

        conn.execute(text("""
            INSERT INTO users_new (
                id,
                google_id,
                email,
                full_name,
                profile_picture,
                created_at,
                hashed_password
            )
            SELECT
                id,
                google_id,
                email,
                full_name,
                profile_picture,
                created_at,
                hashed_password
            FROM users
        """))

        conn.execute(text("DROP TABLE users"))

        conn.execute(text(
            "ALTER TABLE users_new RENAME TO users"
        ))

        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_users_google_id
            ON users (google_id)
        """))

        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_users_email
            ON users (email)
        """))

    print("Users table migration completed successfully!")


if __name__ == "__main__":
    migrate_users_table()
