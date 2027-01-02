from typing import Self

import pytest

from eta import services
from eta.models import Source, SourceStats, Operator, Station, Pole, StaticBundle
from eta.providers.odpt.client import ODPTClient

from tests.constants import TOEI, KEIO, RINKO, RINKO_STATION, RINKO_POLE_1, RINKO_POLE_2

pytestmark = pytest.mark.anyio

class FakeProvider:

    def __init__(self: Self, client: ODPTClient | None = None, source_id: str = "", operators: list[Operator] | None = None, stations: list[Station] | None = None) -> None:

        self._source_id = source_id
        self._operators = operators or []
        self._stations = stations or []

    @classmethod
    def source_ids(cls: type[Self]) -> list[str]:

        return []

    async def get_bundle(self: Self, operator_name: str | None = None) -> StaticBundle:

        operators = self._operators
        if operator_name is not None:
            operators = [operator for operator in operators if operator.name == operator_name]
            if len(operators) == 0:
                raise KeyError(operator_name)

        stations = await self.get_stations(operators)

        return StaticBundle(
            source = Source(id=self._source_id),
            operators = operators,
            stations = stations,
        )    

    async def get_operators(self: Self) -> list[Operator]:

        return self._operators

    async def get_stations(self: Self, operators: list[Operator]) -> dict[str, list[Station]]:

        stations_by_operator: dict[str, list[Station]] = {}
        for operator in operators:
            stations_by_operator[operator.id] = [station for station in self._stations if station.operator_id == operator.id]

        return stations_by_operator

class FakeStaticDB:

    def __init__(self: Self, operators_by_source: dict[str, list[Operator]] | None = None) -> None:

        self.operators_by_source = operators_by_source or {}
        self.stations_by_operator: dict[str, list[Station]] = {}
        self.sources_by_id: dict[str, Source] = {}

    def get_source_id(self: Self, operator: Operator) -> str:

        for source_id, operators in self.operators_by_source.items():
            if operator in operators:
                return source_id

        raise KeyError(operator.id)

    def get_source_stats(self: Self) -> list[SourceStats]:

        return [
            SourceStats(source=Source(id=source_id), operator_count=len(operators))
            for source_id, operators in self.operators_by_source.items()
        ]

    def save_source_bundle(self: Self, bundle: StaticBundle) -> None:

        for operator in self.operators_by_source.get(bundle.source.id, []):
            self.stations_by_operator.pop(operator.id, None)    # いなくなった事業者の停留所も消す

        self.operators_by_source[bundle.source.id] = bundle.operators
        self.stations_by_operator |= bundle.stations
        self.sources_by_id[bundle.source.id] = bundle.source

    def save_operator_bundle(self: Self, bundle: StaticBundle) -> None:

        operator_ids = {operator.id for operator in bundle.operators}
        other_operators = [operator for operator in self.operators_by_source.get(bundle.source.id, []) if operator.id not in operator_ids]

        self.operators_by_source[bundle.source.id] = other_operators + bundle.operators
        self.stations_by_operator |= bundle.stations
        self.sources_by_id[bundle.source.id] = bundle.source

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

    def get_station_by_name(self: Self, station_name: str) -> Station:

        for station in self.get_stations():
            if station.name == station_name:
                return station

        raise KeyError(station_name)

    def get_stations(self: Self) -> list[Station]:

        stations: list[Station] = []
        for operator_stations in self.stations_by_operator.values():
            stations.extend(operator_stations)

        return stations

    def get_pole_counts(self: Self) -> dict[str, int]:

        pole_counts: dict[str, int] = {}
        for station in self.get_stations():
            pole_counts[station.id] = len(station.poles)

        return pole_counts

    def get_poles(self: Self, station_id: str) -> list[Pole]:

        for station in self.get_stations():
            if station.id == station_id:
                return list(station.poles)

        return []

    def save_stations(self: Self, operator_id: str, stations: list[Station]) -> None:

        self.stations_by_operator[operator_id] = stations

class FakeContext:

    def __init__(self: Self, operators: dict[str, list[Operator]] | None = None) -> None:

        self._providers = {
                "odpt_json": FakeProvider(source_id="odpt_json", operators=[TOEI]),
                "odpt_gtfs": FakeProvider(source_id="odpt_gtfs", operators=[RINKO], stations=[RINKO_STATION])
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

async def test_get_sources_stats() -> None:

    context = FakeContext({"odpt_gtfs": [RINKO]})

    sources = await services.get_source_stats(context)

    assert [(source.source.id, source.operator_count) for source in sources] == [("odpt_json", 0), ("odpt_gtfs", 1)]

async def test_update_sources() -> None:

    context = FakeContext()

    bundles = await services.update_sources(context)

    assert [bundle.source.id for bundle in bundles] == ["odpt_json", "odpt_gtfs"]
    assert context.static_db().operators_by_source == {"odpt_json": [TOEI], "odpt_gtfs": [RINKO]}
    assert context.static_db().stations_by_operator == {TOEI.id: [], RINKO.id: [RINKO_STATION]}
    assert list(context.static_db().sources_by_id) == ["odpt_json", "odpt_gtfs"]

async def test_update_sources_from_source() -> None:

    context = FakeContext()

    await services.update_sources(context, "odpt_gtfs")

    assert context.static_db().operators_by_source == {"odpt_gtfs": [RINKO]}
    assert list(context.static_db().sources_by_id) == ["odpt_gtfs"]

async def test_update_sources_with_operator() -> None:

    context = FakeContext({"odpt_json": [KEIO]})

    await services.update_sources(context, "odpt_json", TOEI.name)

    assert context.static_db().operators_by_source == {"odpt_json": [KEIO, TOEI]}    # 指定していない事業者は残る
    assert context.static_db().stations_by_operator == {TOEI.id: []}

async def test_update_sources_of_unknown_source() -> None:

    with pytest.raises(KeyError):
        await services.update_sources(FakeContext(), "unknown")

@pytest.mark.parametrize(("query", "expected"), [
    (None, [TOEI, RINKO]), # 指定なしなら、全事業者
    ("臨港", [RINKO]),     # 日本語名
    ("BUREAU", [TOEI]),    # 英語名
    ("交通", [TOEI]),      # 日本語名
    ("新宿", []),          # 一致なし
    ("Toei", []),          # 名前では検索しない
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

    operators = await services.get_operators_by_id(context, [RINKO_STATION, RINKO_POLE_1])

    assert operators == {RINKO.id: RINKO}

async def test_get_station_by_name() -> None:

    context = FakeContext()
    context.static_db().save_stations(RINKO.id, [RINKO_STATION])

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
async def test_get_stations(query: str | None, expected: list[Station]) -> None:

    context = FakeContext()
    context.static_db().save_stations(RINKO.id, [RINKO_STATION])

    assert await services.get_stations(context, query) == expected

async def test_get_pole_counts() -> None:

    context = FakeContext()
    context.static_db().save_stations(RINKO.id, [RINKO_STATION])

    assert await services.get_pole_counts(context) == {RINKO_STATION.id: 2}

async def test_get_poles() -> None:

    context = FakeContext()
    context.static_db().save_stations(RINKO.id, [RINKO_STATION])

    assert await services.get_poles(context, RINKO_STATION) == [RINKO_POLE_1, RINKO_POLE_2]

async def test_get_poles_in_order() -> None:

    pole_10 = RINKO_POLE_1.model_copy(update={"platform": "10"})
    pole_2 = RINKO_POLE_2.model_copy(update={"platform": "2"})
    pole_no = RINKO_POLE_1.model_copy(update={"id": "no_platform", "name": "no_platform", "platform": None})

    context = FakeContext()
    context.static_db().save_stations(RINKO.id, [RINKO_STATION.model_copy(update={"poles": [pole_no, pole_10, pole_2]})])

    assert await services.get_poles(context, RINKO_STATION) == [pole_2, pole_10, pole_no]

async def test_update_stations() -> None:

    context = FakeContext({"odpt_json": [TOEI], "odpt_gtfs": [RINKO]})

    stations = await services.update_stations(context)

    assert stations == [RINKO_STATION]
    assert context.static_db().stations_by_operator == {TOEI.id: [], RINKO.id: [RINKO_STATION]}

async def test_update_stations_from_operator() -> None:

    context = FakeContext({"odpt_json": [TOEI], "odpt_gtfs": [RINKO]})

    stations = await services.update_stations(context, RINKO.name)

    assert stations == [RINKO_STATION]
    assert context.static_db().stations_by_operator == {RINKO.id: [RINKO_STATION]}

async def test_update_stations_of_unknown_operator() -> None:

    with pytest.raises(KeyError):
        await services.update_stations(FakeContext(), "Unknown")