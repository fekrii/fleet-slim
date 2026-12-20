from collections.abc import Iterable
from typing import Self

import psycopg
from psycopg import sql


class PgWriter:
    """The only place in the simulator that talks to Postgres.

    Use it in a `with` block so the connection is always closed:

        with PgWriter(cfg.dsn) as w:
            w.copy("customers", ["name", "segment"], rows)
    """

    def __init__(self, dsn: str):
        # search_path is passed as a connection option, so it is a session setting
        # from the start and a rolled-back transaction cannot undo it.
        self.conn = psycopg.connect(dsn, autocommit=False, options="-c search_path=fleet")

    # --- lifecycle -------------------------------------------------------------------

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self.conn.rollback()  # an error happened inside the with block
        self.close()

    # --- reads and single statements -------------------------------------------------

    def execute(self, sql_text: str, params=None) -> None:
        """Run one statement that changes data, and commit it."""
        self.conn.execute(sql_text, params)
        self.conn.commit()

    def fetch(self, sql_text: str, params=None) -> list[tuple]:
        """Run a read query and return all rows as a list of tuples."""
        rows = self.conn.execute(sql_text, params).fetchall()
        self.conn.commit()  # end the read transaction, do not leave it open
        return rows

    def run_sql_file(self, path) -> None:
        """Run every statement in a .sql file, and commit."""
        with open(path) as f:
            self.conn.execute(f.read())
        self.conn.commit()

    # --- bulk operations -------------------------------------------------------------

    def truncate(self, *tables: str) -> None:
        """Empty the given tables and reset their id counters to 1.

        CASCADE also empties every table that references them through a foreign key.
        """
        names = sql.SQL(", ").join(sql.Identifier(t) for t in tables)
        self.conn.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(names))
        self.conn.commit()

    def copy(self, table: str, columns: list[str], rows: Iterable[tuple]) -> int:
        """Bulk-load rows with COPY and commit. Returns the number of rows written.

        `rows` can be a list or a generator; rows are streamed, never all held in memory.
        """
        statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
        )
        n = 0
        with self.conn.cursor() as cur, cur.copy(statement) as cp:
            for row in rows:
                cp.write_row(row)
                n += 1
        self.conn.commit()
        return n
