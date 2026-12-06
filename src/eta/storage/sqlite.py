from pathlib import Path
from datetime import datetime, timezone
import sqlite3
from typing import Self

from eta import config
from eta.models import Source, Operator, Stop

SQLITE_FILE_NAME = "eta.sqlite3"

SCHEMA_VERSION = 26112901

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS operators (
    id        TEXT PRIMARY KEY,   -- id of Operator
    source_id TEXT NOT NULL,      -- id of Source
    operator  TEXT NOT NULL       -- json of Operator
);
CREATE TABLE IF NOT EXISTS stops (
    id          TEXT PRIMARY KEY,   -- id of Stop
    operator_id TEXT NOT NULL,      -- id of Operator
    stop        TEXT NOT NULL       -- json of Stop
);
CREATE TABLE IF NOT EXISTS updates (
    table_name  TEXT NOT NULL,            -- name of Table
    source_id   TEXT NOT NULL,            -- id of Source
    updated_at  TEXT NOT NULL,            -- ISO 8601(UTC)
    PRIMARY KEY (table_name, source_id)
);
"""

DROP_SQL = """
DROP TABLE IF EXISTS operators;
DROP TABLE IF EXISTS stops;
DROP TABLE IF EXISTS updates;
"""

GET_SOURCES_SQL = """
SELECT updates.source_id,
    COUNT(DISTINCT operators.id),
    COUNT(stops.id) FILTER (WHERE json_extract(stops.stop, '$.parent_id') IS NULL),
    COUNT(stops.id) FILTER (WHERE json_extract(stops.stop, '$.parent_id') IS NOT NULL),
    updates.updated_at
FROM updates
    LEFT JOIN operators ON operators.source_id = updates.source_id
    LEFT JOIN stops ON stops.operator_id = operators.id
WHERE updates.table_name = 'operators'
GROUP BY updates.source_id
ORDER BY updates.source_id
"""

class SQLiteStaticDB:

    def __init__(self: Self, path: Path | None = None) -> None:

        path = path or config.path_db(SQLITE_FILE_NAME)
        self._connection = sqlite3.connect(path)
        self.prepare()

    def prepare(self: Self) -> None:

        version = self._connection.execute("PRAGMA user_version").fetchone()[0]

        if version != SCHEMA_VERSION:
            self._connection.executescript(DROP_SQL)
            self._connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

        self._connection.executescript(CREATE_SQL)

    def connection(self: Self) -> sqlite3.Connection:

        return self._connection

    def get_source_id(self: Self, operator: Operator) -> str:

        row = self._connection.execute(
                "SELECT source_id FROM operators WHERE id = ?",
                (operator.id,),
            )   .fetchone()

        if row is None:
            raise KeyError(operator.id)

        return row[0]

    def get_sources(self) -> list[Source]:

        sources = self._connection.execute(GET_SOURCES_SQL).fetchall()

        return [
                Source.model_validate({
                    "id": id,
                    "operator_count": operator_count,
                    "station_count": station_count,
                    "pole_count": pole_count,
                    "updated_at": updated_at
                })
                for id, operator_count, station_count, pole_count, updated_at in sources
            ]

    def get_operator_by_id(self: Self, operator_id: str) -> Operator:

        row = self._connection.execute(
                "SELECT operator FROM operators WHERE id = ?", (operator_id,)
            ).fetchone()

        if row is None:
            raise KeyError(operator_id)

        return Operator.model_validate_json(row[0])

    def get_operator_by_name(self: Self, operator_name: str) -> Operator:

        row = self._connection.execute(
                "SELECT operator FROM operators WHERE json_extract(operator, '$.name') = ?",
                (operator_name,),
            ).fetchone()

        if row is None:
            raise KeyError(operator_name)

        return Operator.model_validate_json(row[0])

    def get_operators(self: Self, source_id: str | None = None) -> list[Operator]:

        if source_id is None:
            rows = self._connection.execute(
                    "SELECT operator FROM operators ORDER BY id"
                ).fetchall()
        else:
            rows = self._connection.execute(
                    "SELECT operator FROM operators WHERE source_id = ? ORDER BY id",
                    (source_id,),
                ).fetchall()

        return [
                Operator.model_validate_json(row[0])
                for row in rows
            ]

    def save_operators(self: Self, source_id: str, operators: list[Operator]) -> None:

        self._connection.execute("DELETE FROM operators WHERE source_id = ?", (source_id,))

        self._connection.executemany(
            "INSERT INTO operators (id, source_id, operator) VALUES (?, ?, ?)",
            [(operator.id, source_id, operator.model_dump_json()) for operator in operators],
        )

        self._connection.execute(
            "INSERT OR REPLACE INTO updates (table_name, source_id, updated_at) VALUES ('operators', ?, ?)",
            (source_id, datetime.now(timezone.utc).isoformat()),
        )

    def get_station_by_name(self: Self, station_name: str) -> Stop:

        row = self._connection.execute(
            "SELECT stop FROM stops WHERE json_extract(stop, '$.name') = ? AND json_extract(stop, '$.parent_id') IS NULL",
            (station_name,),
        ).fetchone()

        if row is None:
            raise KeyError(station_name)

        return Stop.model_validate_json(row[0])

    def get_stations(self: Self) -> list[Stop]:

        rows = self._connection.execute(
            "SELECT stop FROM stops WHERE json_extract(stop, '$.parent_id') IS NULL ORDER BY id"
        ).fetchall()

        return [
            Stop.model_validate_json(row[0])
            for row in rows
        ]

    def get_poles(self: Self, station_id: str) -> list[Stop]:

        rows = self._connection.execute(
                "SELECT stop FROM stops WHERE json_extract(stop, '$.parent_id') = ? ORDER BY id",
                (station_id,),
            ).fetchall()

        return [
                Stop.model_validate_json(row[0])
                for row in rows
            ]

    def get_stops(self: Self) -> list[Stop]:

        rows = self._connection.execute(
                "SELECT stop FROM stops ORDER BY id"
            ).fetchall()

        return [
                Stop.model_validate_json(row[0])
                for row in rows
            ]

    def save_stops(self: Self, operator_id: str, stops: list[Stop]) -> None:

        self._connection.execute(
            "DELETE FROM stops WHERE operator_id = ?",
            (operator_id,)
        )

        self._connection.executemany(
            "INSERT INTO stops (id, operator_id, stop) VALUES (?, ?, ?)",
            [(stop.id, operator_id, stop.model_dump_json()) for stop in stops],
        )
