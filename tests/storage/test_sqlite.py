from pathlib import Path
from contextlib import closing

import pytest

from eta import config
from eta.models import Operator, Station, Pole
from eta.storage.sqlite import SQLiteStaticDB, SQLITE_FILE_NAME

TOEI = Operator(id="odpt.Operator:Toei", name="Toei", titles={"ja": "東京都交通局"})
RINKO = Operator(id="odpt.Operator:Rinko", name="Rinko", titles={"ja": "川崎鶴見臨港バス"})
KEIO = Operator(id="odpt.Operator:Keio", name="Keio", titles={"ja": "京王電鉄"})

TOEI_POLE = Pole(
        id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
        name="Toei.ShinjukuStationNishiguchi.702.1",
        operator_id=TOEI.id,
        titles={"ja": "新宿駅西口"},
        station_id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702",
    )
TOEI_STATION = Station(
        id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702",
        name="Toei.ShinjukuStationNishiguchi.702",
        operator_id=TOEI.id,
        titles={"ja": "新宿駅西口"},
        poles=[TOEI_POLE],
    )
RINKO_POLE_1 = Pole(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10.1",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10.1",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前"},
        station_id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
    )
RINKO_POLE_2 = Pole(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10.2",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10.2",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前"},
        station_id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
    )
RINKO_STATION = Station(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前", "en": "Kawasaki Sta.", "ja-Hrkt": "かわさきえきまえ"},
        poles=[RINKO_POLE_1, RINKO_POLE_2],
    )
RINKO_STATION_WITHOUT_POLES = RINKO_STATION.model_copy(update={"poles": []})

def test_folder_is_created(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    monkeypatch.setattr(config, "DB_DIR_PATH", tmp_path / ".cache")   # このテストの間だけ差し替える

    path = config.path_db(SQLITE_FILE_NAME)

    assert path.parent.exists()

def test_get_sources(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):

        assert static_db.get_sources() == []      # まだ何も取り込んでいない

        static_db.save_operators("odpt_json", [TOEI, KEIO])
        static_db.save_operators("odpt_gtfs", [RINKO])

        gtfs, json = static_db.get_sources()

    assert (gtfs.id, gtfs.operator_count) == ("odpt_gtfs", 1)
    assert (json.id, json.operator_count) == ("odpt_json", 2)
    assert json.updated_at is not None

def test_get_sources_stops(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):

        static_db.save_operators("odpt_json", [TOEI, KEIO])
        static_db.save_operators("odpt_gtfs", [RINKO])
        static_db.save_stations(TOEI.id, [TOEI_STATION])
        static_db.save_stations(RINKO.id, [RINKO_STATION])

        gtfs, json = static_db.get_sources()

    assert (gtfs.id, gtfs.operator_count, gtfs.station_count, gtfs.pole_count) == ("odpt_gtfs", 1, 1, 2)
    assert (json.id, json.operator_count, json.station_count, json.pole_count) == ("odpt_json", 2, 1, 1)

def test_empty_at_first(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        assert static_db.get_operators() == []

def test_get_operator_by_id(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_operators("odpt_json", [TOEI])
        static_db.save_operators("odpt_gtfs", [RINKO])

        assert static_db.get_operator_by_id(RINKO.id) == RINKO

def test_get_operator_unknown_id(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        with pytest.raises(KeyError):
            static_db.get_operator_by_id("Unknown")

def test_get_operator_by_name(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_operators("odpt_json", [TOEI])
        static_db.save_operators("odpt_gtfs", [RINKO])

        assert static_db.get_operator_by_name(RINKO.name) == RINKO
        assert static_db.get_source_id(RINKO) == "odpt_gtfs"

def test_get_operator_unknown_name(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        with pytest.raises(KeyError):
            static_db.get_operator_by_name("Unknown")

def test_save_and_get_operators(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_operators("odpt_json", [TOEI, RINKO])

        assert static_db.get_operators() == [RINKO, TOEI] # id の順に並ぶ

def test_get_operators_of_source(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_operators("odpt_json", [TOEI])
        static_db.save_operators("odpt_gtfs", [RINKO])

        assert static_db.get_operators("odpt_json") == [TOEI]
        assert static_db.get_operators("odpt_gtfs") == [RINKO]
        assert static_db.get_operators() == [RINKO, TOEI]    # 指定しなければ全部(id の順)

def test_save_replaces_all(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_operators("odpt_json", [TOEI, RINKO])
        static_db.save_operators("odpt_json", [TOEI]) # 保存し直すと、前の事業者は残らない

        assert static_db.get_operators() == [TOEI]

def test_save_keeps_other_sources(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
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

def test_get_station_by_name(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION])

        assert static_db.get_station_by_name(RINKO_STATION.name) == RINKO_STATION_WITHOUT_POLES

def test_get_station_unknown_name(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION])

        with pytest.raises(KeyError):
            static_db.get_station_by_name(RINKO_POLE_1.name)    # 標柱の名前では見つからない

def test_get_stations(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION])

        assert static_db.get_stations() == [RINKO_STATION_WITHOUT_POLES]    # 標柱は読まない

def test_get_pole_counts(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION])
        static_db.save_stations(TOEI.id, [TOEI_STATION])

        assert static_db.get_pole_counts() == {RINKO_STATION.id: 2, TOEI_STATION.id: 1}

def test_get_poles(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION.model_copy(update={"poles": [RINKO_POLE_2, RINKO_POLE_1]})])

        assert static_db.get_poles(RINKO_STATION.id) == [RINKO_POLE_1, RINKO_POLE_2]    # id の順に並ぶ

def test_save_stations_replaces_by_operator(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION])
        static_db.save_stations(RINKO.id, [RINKO_STATION.model_copy(update={"poles": [RINKO_POLE_1]})])    # 保存し直すと、前の標柱は残らない

        assert static_db.get_poles(RINKO_STATION.id) == [RINKO_POLE_1]

def test_save_stations_keeps_other_operators(tmp_path: Path) -> None:

    static_db = SQLiteStaticDB(tmp_path / SQLITE_FILE_NAME)

    with closing(static_db.connection()):
        static_db.save_stations(RINKO.id, [RINKO_STATION])
        static_db.save_stations(TOEI.id, [TOEI_STATION])    # ほかの事業者の停留所は残る

        assert static_db.get_stations() == [RINKO_STATION_WITHOUT_POLES, TOEI_STATION.model_copy(update={"poles": []})]
        assert static_db.get_poles(RINKO_STATION.id) == [RINKO_POLE_1, RINKO_POLE_2]