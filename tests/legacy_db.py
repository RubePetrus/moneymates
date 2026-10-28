"""
Erzeugt eine befüllte SQLite-Datenbank im Schema des Basisstands (Commit 8bc9d37).
Wird von den Migrationstests aller Feature-Branches verwendet.
"""
import sqlite3

LEGACY_SCHEMA = """
CREATE TABLE user (
    id INTEGER NOT NULL, username VARCHAR(80) NOT NULL, email VARCHAR(120) NOT NULL,
    password VARCHAR(256) NOT NULL, PRIMARY KEY (id), UNIQUE (username), UNIQUE (email)
);
CREATE TABLE "group" (
    id INTEGER NOT NULL, name VARCHAR(100) NOT NULL, invite_code VARCHAR(10) NOT NULL,
    created_by INTEGER NOT NULL, PRIMARY KEY (id), UNIQUE (invite_code),
    FOREIGN KEY(created_by) REFERENCES user (id)
);
CREATE TABLE group_member (
    id INTEGER NOT NULL, user_id INTEGER NOT NULL, group_id INTEGER NOT NULL, PRIMARY KEY (id),
    CONSTRAINT uq_group_member UNIQUE (user_id, group_id),
    FOREIGN KEY(user_id) REFERENCES user (id), FOREIGN KEY(group_id) REFERENCES "group" (id)
);
CREATE TABLE expense (
    id INTEGER NOT NULL, title VARCHAR(200) NOT NULL, amount_cents INTEGER NOT NULL,
    date DATE NOT NULL, group_id INTEGER NOT NULL, paid_by INTEGER NOT NULL,
    split_type VARCHAR(20) NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(group_id) REFERENCES "group" (id), FOREIGN KEY(paid_by) REFERENCES user (id)
);
CREATE TABLE expense_participant (
    id INTEGER NOT NULL, expense_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    share_cents INTEGER NOT NULL, PRIMARY KEY (id),
    CONSTRAINT uq_expense_participant UNIQUE (expense_id, user_id),
    FOREIGN KEY(expense_id) REFERENCES expense (id), FOREIGN KEY(user_id) REFERENCES user (id)
);
"""

LEGACY_DATA = """
INSERT INTO user VALUES (1, 'Alice', 'alice@example.org', 'x'), (2, 'Bob', 'bob@example.org', 'x');
INSERT INTO "group" VALUES (1, 'WG', 'abc123', 1);
INSERT INTO group_member VALUES (1, 1, 1), (2, 2, 1);
INSERT INTO expense VALUES (1, 'Einkauf', 3000, '2025-05-01', 1, 1, 'equal');
INSERT INTO expense VALUES (2, 'Begleichung', 1000, '2025-05-02', 1, 2, 'settlement');
INSERT INTO expense_participant VALUES (1, 1, 1, 1500), (2, 1, 2, 1500), (3, 2, 1, 1000);
"""


def create_legacy_db(path):
    conn = sqlite3.connect(path)
    try:
        conn.executescript(LEGACY_SCHEMA + LEGACY_DATA)
        conn.commit()
    finally:
        conn.close()
    return path
