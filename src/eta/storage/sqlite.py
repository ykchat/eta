from pathlib import Path
from datetime import datetime, timezone
import sqlite3
from typing import Self

from eta import config
from eta.models import Source, SourceStats, Operator, Station, Pole, StaticBundle

SQLITE_FILE_NAME = "eta.sqlite3"

SCHEMA_VERSION = 27010201

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id          TEXT PRIMARY KEY,   -- id of Source
    start_on    TEXT,               -- 開始日 YYYYMMDD
    updated_at  TEXT NOT NULL       -- ISO 8601(UTC)
);
CREATE TABLE IF NOT EXISTS operators (
    id        TEXT PRIMARY KEY,   -- id of Operator
    source_id TEXT NOT NULL,      -- id of Source
    operator  TEXT NOT NULL       -- json of Operator
);
CREATE TABLE IF NOT EXISTS stations (
    id          TEXT PRIMARY KEY,   -- id of Station
    operator_id TEXT NOT NULL,      -- id of Operator
    station     TEXT NOT NULL       -- json of Station (without poles)
);
CREATE TABLE IF NOT EXISTS poles (
    id          TEXT PRIMARY KEY,   -- id of Pole
    operator_id TEXT NOT NULL,      -- id of Operator
    station_id  TEXT NOT NULL,      -- id of Station
    pole        TEXT NOT NULL       -- json of Pole
);
CREATE TABLE IF NOT EXISTS updates (
    table_name  TEXT NOT NULL,            -- name of Table
    source_id   TEXT NOT NULL,            -- id of Source
    updated_at  TEXT NOT NULL,            -- ISO 8601(UTC)
    PRIMARY KEY (table_name, source_id)
);
"""

DROP_SQL = """
DROP TABLE IF EXISTS sources;
DROP TABLE IF EXISTS operators;
DROP TABLE IF EXISTS stations;
DROP TABLE IF EXISTS poles;
DROP TABLE IF EXISTS updates;
"""

GET_SOURCE_STATS_SQL = """
SELECT
    ids.source_id,
    sources.start_on,
    sources.updated_at,
    COUNT(DISTINCT operators.id),
    COUNT(DISTINCT stations.id),
    COUNT(poles.id)
FROM (SELECT source_id FROM operators UNION SELECT id FROM sources) AS ids
    LEFT JOIN sources ON sources.id = ids.source_id
    LEFT JOIN operators ON operators.source_id = ids.source_id
    LEFT JOIN stations ON stations.operator_id = operators.id
    LEFT JOIN poles ON poles.station_id = stations.id
GROUP BY ids.source_id
ORDER BY ids.source_id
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

    def get_source_stats(self) -> list[SourceStats]:

        sources = self._connection.execute(GET_SOURCE_STATS_SQL).fetchall()

        return [
                SourceStats.model_validate({
                    "source": {"id": id, "start_on": start_on, "updated_at": updated_at},
                    "operator_count": operator_count,
                    "station_count": station_count,
                    "pole_count": pole_count,
                    "updated_at": updated_at
                })
                for id, start_on, updated_at, operator_count, station_count, pole_count in sources
            ]

    def save_source_bundle(self: Self, bundle: StaticBundle) -> None:

        for operator in self.get_operators(bundle.source.id):
            self._delete_stations(operator.id)    # いなくなった事業者の停留所も消す
        self._delete_operators(bundle.source.id)

        self._insert_operators(bundle.source.id, bundle.operators)
        for operator_id, stations in bundle.stations.items():
            self._insert_stations(operator_id, stations)

        self._save_source(bundle.source)

    def save_operator_bundle(self: Self, bundle: StaticBundle) -> None:

        for operator in bundle.operators:
            self._delete_operator(operator.id)
        self._insert_operators(bundle.source.id, bundle.operators)

        for operator_id, stations in bundle.stations.items():
            self._delete_stations(operator_id)
            self._insert_stations(operator_id, stations)

        self._save_source(bundle.source)

    def _save_source(self: Self, source: Source) -> None:

        self._connection.execute(
            "INSERT OR REPLACE INTO sources (id, start_on, updated_at) VALUES (?, ?, ?)",
            (source.id, source.start_on, datetime.now(timezone.utc).isoformat()),
        )    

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

        self._delete_operators(source_id)
        self._insert_operators(source_id, operators)

        self._connection.execute(
            "INSERT OR REPLACE INTO updates (table_name, source_id, updated_at) VALUES ('operators', ?, ?)",
            (source_id, datetime.now(timezone.utc).isoformat()),
        )

    def _delete_operators(self: Self, source_id: str) -> None:

        self._connection.execute("DELETE FROM operators WHERE source_id = ?", (source_id,))

    def _delete_operator(self: Self, operator_id: str) -> None:

        self._connection.execute("DELETE FROM operators WHERE id = ?", (operator_id,))

    def _insert_operators(self: Self, source_id: str, operators: list[Operator]) -> None:

        self._connection.executemany(
            "INSERT INTO operators (id, source_id, operator) VALUES (?, ?, ?)",
            [(operator.id, source_id, operator.model_dump_json()) for operator in operators],
        )        

    def get_station_by_name(self: Self, station_name: str) -> Station:

        row = self._connection.execute(
            "SELECT station FROM stations WHERE json_extract(station, '$.name') = ?",
            (station_name,),
        ).fetchone()

        if row is None:
            raise KeyError(station_name)

        return Station.model_validate_json(row[0])

    def get_stations(self: Self) -> list[Station]:

        rows = self._connection.execute(
            "SELECT station FROM stations ORDER BY id"
        ).fetchall()

        return [
            Station.model_validate_json(row[0])
            for row in rows
        ]

    def get_pole_counts(self: Self) -> dict[str, int]:

        rows = self._connection.execute(
                "SELECT station_id, COUNT(*) FROM poles GROUP BY station_id"
            ).fetchall()

        return {
                station_id: count
                for station_id, count in rows
            }

    def get_poles(self: Self, station_id: str) -> list[Pole]:

        rows = self._connection.execute(
                "SELECT pole FROM poles WHERE station_id = ? ORDER BY id",
                (station_id,),
            ).fetchall()

        return [
                Pole.model_validate_json(row[0])
                for row in rows
            ]

    def save_stations(self: Self, operator_id: str, stations: list[Station]) -> None:

        self._delete_stations(operator_id)
        self._insert_stations(operator_id, stations)

    def _delete_stations(self: Self, operator_id: str) -> None:

        self._connection.execute("DELETE FROM stations WHERE operator_id = ?", (operator_id,))
        self._connection.execute("DELETE FROM poles WHERE operator_id = ?", (operator_id,))

    def _insert_stations(self: Self, operator_id: str, stations: list[Station]) -> None:

        station_rows: list[tuple[str, str, str]] = []
        pole_rows: list[tuple[str, str, str, str]] = []
        for station in stations:
            station_rows.append((station.id, operator_id, station.model_dump_json(exclude={"poles"})))
            for pole in station.poles:
                pole_rows.append((pole.id, operator_id, station.id, pole.model_dump_json()))

        self._connection.executemany(
            "INSERT INTO stations (id, operator_id, station) VALUES (?, ?, ?)",
            station_rows,
        )
        self._connection.executemany(
            "INSERT INTO poles (id, operator_id, station_id, pole) VALUES (?, ?, ?, ?)",
            pole_rows,
        )