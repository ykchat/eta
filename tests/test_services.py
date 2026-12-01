from typing import Self

import pytest

from eta import services
from eta.models import Source, Operator, Stop

pytestmark = pytest.mark.anyio

TOEI = Operator(
        id="odpt.Operator:Toei",
        name="Toei",
        titles={"ja": "東京都交通局", "en": "Bureau of Transportation, Tokyo Metropolitan Government"}
    )
RINKO = Operator(
        id="odpt.Operator:Rinko",
        name="Rinko",
        titles={"ja": "川崎鶴見臨港バス"}
    )

TOEI_STOP = Stop(
        id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
        name="Toei.ShinjukuStationNishiguchi.702.1",
        operator_id=TOEI.id,
        titles={"ja": "新宿駅西口"},
    )
RINKO_STATION = Stop(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前", "en": "Kawasaki Sta.", "ja-Hrkt": "かわさきえきまえ"},
    )
RINKO_STOP_1 = Stop(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10.1",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10.1",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前"},
        parent_id=RINKO_STATION.id,
    )
RINKO_STOP_2 = Stop(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10.2",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10.2",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前"},
        parent_id=RINKO_STATION.id,
    )

class FakeProvider:

    def __init__(self: Self, operators: list[Operator], stops: list[Stop] | None = None) -> None:

        self._operators = operators
        self._stops = stops or []

    async def get_operators(self: Self) -> list[Operator]:

        return self._operators

    async def get_stops(self: Self, operators: list[Operator]) -> dict[str, list[Stop]]:

        stops_by_operator: dict[str, list[Stop]] = {}
        for operator in operators:
            stops_by_operator[operator.id] = [stop for stop in self._stops if stop.operator_id == operator.id]

        return stops_by_operator

class FakeStaticDB:

    def __init__(self: Self, operators_by_source: dict[str, list[Operator]] | None = None) -> None:

        self.operators_by_source = operators_by_source or {}
        self.stops_by_operator: dict[str, list[Stop]] = {}

    def get_source_id(self: Self, operator: Operator) -> str:

        for source_id, operators in self.operators_by_source.items():
            if operator in operators:
                return source_id

        raise KeyError(operator.id)

    def get_sources(self: Self) -> list[Source]:

        return [
            Source(id=source_id, operator_count=len(operators))
            for source_id, operators in self.operators_by_source.items()
        ]

    def get_operator_by_id(self: Self, operator_id: str) -> Operator:

        for operators in self.operators_by_source.values():
            for operator in operators:
                if operator.id == operator_id:
                    return operator

        raise KeyError(operator_id)

    def get_operator_by_name(self: Self, operator_name: str) -> Operator:

        for operators in self.operators_by_source.values():
            for operator in operators:
                if operator.name == operator_name:
                    return operator

        raise KeyError(operator_name)

    def get_operators(self: Self, source_id: str | None = None) -> list[Operator]:

        if source_id is not None:
            return self.operators_by_source.get(source_id, [])

        operators: list[Operator] = []
        for source_operators in self.operators_by_source.values():
            operators.extend(source_operators)

        return operators

    def save_operators(self: Self, source_id: str, operators: list[Operator]) -> None:

        self.operators_by_source[source_id] = operators

    def get_station_by_name(self: Self, stop_name: str) -> Stop:

        for station in self.get_stations():
            if station.name == stop_name:
                return station

        raise KeyError(stop_name)


    def get_stations(self: Self) -> list[Stop]:

        stations: list[Stop] = []
        for operator_stops in self.stops_by_operator.values():
            for stop in operator_stops:
                if stop.parent_id is None:
                    stations.append(stop)

        return stations

    def get_stops(self: Self, parent_id: str | None = None) -> list[Stop]:

        stops: list[Stop] = []
        for operator_stops in self.stops_by_operator.values():
            for stop in operator_stops:
                if parent_id is None or stop.parent_id == parent_id:
                    stops.append(stop)

        return stops

    def save_stops(self: Self, operator_id: str, stops: list[Stop]) -> None:

        self.stops_by_operator[operator_id] = stops

class FakeContext:

    def __init__(self: Self, operators: dict[str, list[Operator]] | None = None) -> None:

        self._providers = {
                "odpt_json": FakeProvider([TOEI]),
                "odpt_gtfs": FakeProvider([RINKO], [RINKO_STOP_1])
            }
        self._static_db = FakeStaticDB(operators)

    def source_ids(self: Self) -> list[str]:

        return list(self._providers)

    async def provider(self: Self, source_id: str) -> FakeProvider:

        if source_id not in self._providers:
            raise KeyError(source_id)

        return self._providers[source_id]

    def static_db(self: Self) -> FakeStaticDB:

        return self._static_db

async def test_get_sources() -> None:

    context = FakeContext({"odpt_gtfs": [RINKO]})

    sources = await services.get_sources(context)

    assert [(source.id, source.operator_count) for source in sources] == [("odpt_json", 0), ("odpt_gtfs", 1)]

@pytest.mark.parametrize(("query", "expected"), [
    (None, [TOEI, RINKO]), # 指定なしなら、全事業者
    ("臨港", [RINKO]),     # 日本語名
    ("BUREAU", [TOEI]),    # 英語名
    ("交通", [TOEI]),      # 日本語名
    ("新宿", []),          # 一致なし
    ("Rinko", []),         # 名前では検索しない
])
async def test_get_operators(query: str | None, expected: list[Operator]) -> None:

    context = FakeContext({"odpt_json": [TOEI], "odpt_gtfs": [RINKO]})

    assert await services.get_operators(context, query) == expected

async def test_update_operators() -> None:

    context = FakeContext()

    operators = await services.update_operators(context)

    assert operators == [TOEI, RINKO]
    assert context.static_db().operators_by_source == {"odpt_json": [TOEI], "odpt_gtfs": [RINKO]}

async def test_update_operators_from_source() -> None:

    context = FakeContext({"odpt_json": [], "odpt_gtfs": []})

    operators = await services.update_operators(context, "odpt_gtfs")

    assert operators == [RINKO]
    assert context.static_db().operators_by_source == {"odpt_json": [], "odpt_gtfs": [RINKO]}

async def test_update_operators_of_unknown_source() -> None:

    with pytest.raises(KeyError):
        await services.update_operators(FakeContext(), "unknown")

async def test_get_operators_by_id() -> None:

    context = FakeContext({"odpt_json": [TOEI], "odpt_gtfs": [RINKO]})

    operators = await services.get_operators_by_id(context, [RINKO_STATION, RINKO_STOP_1])

    assert operators == {RINKO.id: RINKO}

async def test_get_station_by_name() -> None:

    context = FakeContext()
    context.static_db().save_stops(RINKO.id, [RINKO_STATION, RINKO_STOP_1])

    assert await services.get_station_by_name(context, RINKO_STATION.name) == RINKO_STATION

async def test_get_station_by_unknown_name() -> None:

    context = FakeContext()

    with pytest.raises(KeyError):
        await services.get_station_by_name(context, "Unknown")

@pytest.mark.parametrize(("query", "expected"), [
    (None, [RINKO_STATION]),       # 指定なしなら、全停留所
    ("川崎", [RINKO_STATION]),     # 日本語名
    ("かわさき", [RINKO_STATION]), # 読み仮名
    ("KAWASAKI", [RINKO_STATION]), # 英語名(大文字・小文字は区別しない)
    ("新宿", []),                  # 一致なし
    ("臨港", []),                  # 名前では検索しない
])
async def test_get_stations(query: str | None, expected: list[Stop]) -> None:

    context = FakeContext()
    context.static_db().save_stops(RINKO.id, [RINKO_STATION, RINKO_STOP_1])

    assert await services.get_stations(context, query) == expected

async def test_get_stops() -> None:

    context = FakeContext()
    context.static_db().save_stops(RINKO.id, [RINKO_STATION, RINKO_STOP_1, RINKO_STOP_2])

    assert await services.get_stops(context, RINKO_STATION) == [RINKO_STOP_1, RINKO_STOP_2]

async def test_get_stops_in_order() -> None:

    stop_10 = RINKO_STOP_1.model_copy(update={"platform": "10"})
    stop_2 = RINKO_STOP_2.model_copy(update={"platform": "2"})
    stop_no = RINKO_STOP_1.model_copy(update={"id": "no_platform", "name": "no_platform"})

    context = FakeContext()
    context.static_db().save_stops(RINKO.id, [RINKO_STATION, stop_no, stop_10, stop_2])

    assert await services.get_stops(context, RINKO_STATION) == [stop_2, stop_10, stop_no]

async def test_update_stops() -> None:

    context = FakeContext({"odpt_json": [TOEI], "odpt_gtfs": [RINKO]})

    stops = await services.update_stops(context)

    assert stops == [RINKO_STOP_1]
    assert context.static_db().stops_by_operator == {TOEI.id: [], RINKO.id: [RINKO_STOP_1]}

async def test_update_stops_from_operator() -> None:

    context = FakeContext({"odpt_json": [TOEI], "odpt_gtfs": [RINKO]})

    stops = await services.update_stops(context, RINKO.name)

    assert stops == [RINKO_STOP_1]
    assert context.static_db().stops_by_operator == {RINKO.id: [RINKO_STOP_1]}

async def test_update_stops_of_unknown_operator() -> None:

    with pytest.raises(KeyError):
        await services.update_stops(FakeContext(), "Unknown")