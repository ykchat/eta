from pathlib import Path
from contextlib import closing

import pytest

from eta import config
from eta.models import Source, StaticBundle
from eta.storage.sqlite import SQLiteStaticDB, SQLITE_FILE_NAME

from tests.constants import TOEI, KEIO, RINKO, TOEI_STATION, RINKO_STATION, RINKO_POLE_1, RINKO_POLE_2

RINKO_STATION_WITHOUT_POLES = RINKO_STATION.model_copy(update={"poles": []})

@pytest.fixture
def static_db(tmp_path: Path, request: pytest.FixtureRequest) -> SQLiteStaticDB:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)
    connection = static_db.connection()
    request.addfinalizer(connection.close)

    return static_db

def test_folder_is_created(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    monkeypatch.setattr(config, "DB_DIR_PATH", tmp_path / ".cache")   # このテストの間だけ差し替える

    path = config.path_db(SQLITE_FILE_NAME)

    assert path.parent.exists()

def test_get_source_stats(static_db: SQLiteStaticDB) -> None:

    assert static_db.get_source_stats() == []      # まだ何も取り込んでいない

    static_db.save_operators("odpt_json", [TOEI, KEIO])
    static_db.save_operators("odpt_gtfs", [RINKO])

    gtfs, json = static_db.get_source_stats()

    assert (gtfs.source.id, gtfs.operator_count) == ("odpt_gtfs", 1)
    assert (json.source.id, json.operator_count) == ("odpt_json", 2)
    assert json.source.updated_at is None

def test_get_source_stats_stops(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI, KEIO])
    static_db.save_operators("odpt_gtfs", [RINKO])
    static_db.save_stations(TOEI.id, [TOEI_STATION])
    static_db.save_stations(RINKO.id, [RINKO_STATION])

    gtfs, json = static_db.get_source_stats()

    assert (gtfs.source.id, gtfs.operator_count, gtfs.station_count, gtfs.pole_count) == ("odpt_gtfs", 1, 1, 2)
    assert (json.source.id, json.operator_count, json.station_count, json.pole_count) == ("odpt_json", 2, 1, 2)

def test_save_source_bundle(static_db: SQLiteStaticDB) -> None:

    static_db.save_source_bundle(StaticBundle(
        source = Source(id="odpt_gtfs", start_on="20261101"),
        operators = [RINKO],
        stations = {RINKO.id: [RINKO_STATION]},
    ))

    assert static_db.get_operators("odpt_gtfs") == [RINKO]
    assert static_db.get_stations() == [RINKO_STATION_WITHOUT_POLES]
 
    stats = static_db.get_source_stats()[0]
    assert stats.source.start_on == "20261101"
    assert stats.source.updated_at is not None

def test_save_source_bundle_removes_missing_operators(static_db: SQLiteStaticDB) -> None:

    static_db.save_source_bundle(StaticBundle(
        source = Source(id="odpt_json"),
        operators = [TOEI, KEIO],
        stations = {TOEI.id: [TOEI_STATION], KEIO.id: []},
    ))
    static_db.save_source_bundle(StaticBundle(    # 都営がいなくなった
        source = Source(id="odpt_json"),
        operators = [KEIO],
        stations = {KEIO.id: []},
    ))

    assert static_db.get_operators("odpt_json") == [KEIO]
    assert static_db.get_stations() == []    # いなくなった事業者の停留所も消える

def test_save_operator_bundle_keeps_other_operators(static_db: SQLiteStaticDB) -> None:

    static_db.save_source_bundle(StaticBundle(
        source = Source(id="odpt_json"),
        operators = [TOEI, KEIO],
        stations = {TOEI.id: [TOEI_STATION], KEIO.id: []},
    ))
    static_db.save_operator_bundle(StaticBundle(    # 京王だけを更新する
        source = Source(id="odpt_json"),
        operators = [KEIO],
        stations = {KEIO.id: []},
    ))

    assert static_db.get_operators("odpt_json") == [KEIO, TOEI]    # 指定していない事業者は残る
    assert static_db.get_stations() == [TOEI_STATION.model_copy(update={"poles": []})]

def test_empty_at_first(static_db: SQLiteStaticDB) -> None:

    assert static_db.get_operators() == []

def test_get_operator_by_id(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI])
    static_db.save_operators("odpt_gtfs", [RINKO])

    assert static_db.get_operator_by_id(RINKO.id) == RINKO

def test_get_operator_unknown_id(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI])
    static_db.save_operators("odpt_gtfs", [RINKO])

    with pytest.raises(KeyError):
        static_db.get_operator_by_id("Unknown")

def test_get_operator_by_name(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI])
    static_db.save_operators("odpt_gtfs", [RINKO])

    assert static_db.get_operator_by_name(RINKO.name) == RINKO
    assert static_db.get_source_id(RINKO) == "odpt_gtfs"

def test_get_operator_unknown_name(static_db: SQLiteStaticDB) -> None:

    with pytest.raises(KeyError):
        static_db.get_operator_by_name("Unknown")

def test_save_and_get_operators(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI, RINKO])

    assert static_db.get_operators() == [RINKO, TOEI] # id の順に並ぶ

def test_get_operators_of_source(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI])
    static_db.save_operators("odpt_gtfs", [RINKO])

    assert static_db.get_operators("odpt_json") == [TOEI]
    assert static_db.get_operators("odpt_gtfs") == [RINKO]
    assert static_db.get_operators() == [RINKO, TOEI]    # 指定しなければ全部(id の順)

def test_save_replaces_all(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI, RINKO])
    static_db.save_operators("odpt_json", [TOEI]) # 保存し直すと、前の事業者は残らない

    assert static_db.get_operators() == [TOEI]

def test_save_keeps_other_sources(static_db: SQLiteStaticDB) -> None:

    static_db.save_operators("odpt_json", [TOEI])
    static_db.save_operators("odpt_gtfs", [RINKO]) # ほかの取得元の事業者は残る

    assert static_db.get_operators() == [RINKO, TOEI]

def test_saved_operators_remain_after_commit(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()): # close のみ
        with static_db.connection(): # commit/roleback のみ
            static_db.save_operators("odpt_json", [TOEI])

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        assert static_db.get_operators() == [TOEI] # commit すれば、接続し直しても残っている

def test_get_station_by_name(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION])

    assert static_db.get_station_by_name(RINKO_STATION.name) == RINKO_STATION_WITHOUT_POLES

def test_get_station_unknown_name(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION])

    with pytest.raises(KeyError):
        static_db.get_station_by_name(RINKO_POLE_1.name)    # 標柱の名前では見つからない

def test_get_stations(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION])

    assert static_db.get_stations() == [RINKO_STATION_WITHOUT_POLES]    # 標柱は読まない

def test_get_pole_counts(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION])
    static_db.save_stations(TOEI.id, [TOEI_STATION])

    assert static_db.get_pole_counts() == {RINKO_STATION.id: 2, TOEI_STATION.id: 2}

def test_get_poles(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION.model_copy(update={"poles": [RINKO_POLE_2, RINKO_POLE_1]})])

    assert static_db.get_poles(RINKO_STATION.id) == [RINKO_POLE_1, RINKO_POLE_2]    # id の順に並ぶ

def test_save_stations_replaces_by_operator(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION])
    static_db.save_stations(RINKO.id, [RINKO_STATION.model_copy(update={"poles": [RINKO_POLE_1]})])    # 保存し直すと、前の標柱は残らない

    assert static_db.get_poles(RINKO_STATION.id) == [RINKO_POLE_1]

def test_save_stations_keeps_other_operators(static_db: SQLiteStaticDB) -> None:

    static_db.save_stations(RINKO.id, [RINKO_STATION])
    static_db.save_stations(TOEI.id, [TOEI_STATION])    # ほかの事業者の停留所は残る

    assert static_db.get_stations() == [RINKO_STATION_WITHOUT_POLES, TOEI_STATION.model_copy(update={"poles": []})]
    assert static_db.get_poles(RINKO_STATION.id) == [RINKO_POLE_1, RINKO_POLE_2]