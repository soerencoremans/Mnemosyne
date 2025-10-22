import sqlite3
import threading
import os
from src.execution_Location import resolve_install_path

DB_PATH = os.path.join(resolve_install_path(), 'ChristieDB', 'identifier.sqlite')
print(DB_PATH)
DatabaseLock = threading.Lock()


def execute_query(query, params=(), fetch_one=False, fetch_all=True, return_tuples=False):
    """
    Executes a SELECT query and fetches the results.

    :param query: SQL query string.
    :param params: Tuple of parameters for the query.
    :param fetch_one: Whether to fetch only one result.
    :param fetch_all: Whether to fetch all results.
    :param return_tuples: Whether to return data as a list of tuples instead of dictionaries.
    :return: The query result (list of tuples or dictionaries).
    """
    with DatabaseLock:
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute(query, params)

            if fetch_one:
                row = cursor.fetchone()
                result = tuple(row) if row and return_tuples else dict(row) if row else None
            elif fetch_all:
                rows = cursor.fetchall()
                result = [tuple(row) for row in rows] if return_tuples else [dict(row) for row in rows]
            else:
                result = None

            conn.close()
            return result

        except sqlite3.Error as e:
            print(f"Database error: {e}")
            raise e


def execute_command(query, params=()):
    """
    Executes an INSERT, UPDATE, or DELETE query.

    :param query: SQL query string.
    :param params: Tuple of parameters for the query.
    :return: Number of affected rows.
    """
    with DatabaseLock:
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute(query, params)
            conn.commit()
            affected_rows = cursor.rowcount

            conn.close()
            return affected_rows

        except sqlite3.Error as e:
            print(f"Database error: {e}")
            raise e
