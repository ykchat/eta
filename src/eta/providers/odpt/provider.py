from typing import Self

from eta import config
from eta.models import Operator, Station, Pole
from eta.providers.odpt.client import ODPTClient
from eta.schemas.odpt import ODPTOperator, ODPTBusstopPole
from eta.schemas.gtfs import GTFSTranslation, GTFSAgency, GTFSStop
from eta.schemas.feeds import ODPTGTFSFeed, ODPTGTFSFeeds

KATAKANA_TO_HIRAGANA = str.maketrans({chr(code): chr(code - 0x60) for code in range(0x30A1, 0x30F7)})

GTFS_FEEDS_FILE_NAME = "odpt_gtfs.toml"

class ODPTJSONProvider:

    def __init__(self: Self, client: ODPTClient) -> None:

        self._client = client

    async def get_operators(self: Self) -> list[Operator]:

        operators = await self._client.build(ODPTOperator, "odpt:Operator")

        return [ODPTJSONProvider.build_operator(operator) for operator in operators]

    @classmethod
    def build_operator(cls: type[Self], operator: ODPTOperator) -> Operator:

        titles = dict(operator.odpt_operator_title or {})

        if operator.dc_title:
            titles.setdefault("ja", operator.dc_title)

        return Operator(id=operator.owl_same_as, name=operator.name(), titles=titles)

    async def get_stations(self: Self, operators: list[Operator]) -> dict[str, list[Station]]:

        stations_by_operator: dict[str, list[Station]] = {}
        for operator in operators:
            odpt_poles = await self._client.build(ODPTBusstopPole, "odpt:BusstopPole", {"odpt:operator": operator.id})
            stations_by_operator[operator.id] = ODPTJSONProvider.build_stations(operator, odpt_poles)

        return stations_by_operator

    @classmethod
    def build_stations(cls: type[Self], operator: Operator, odpt_poles: list[ODPTBusstopPole]) -> list[Station]:

        poles_by_station: dict[str, list[Pole]] = {}
        for odpt_pole in odpt_poles:

            station_id = odpt_pole.owl_same_as.rsplit(".", 1)[0]
            poles_by_station.setdefault(station_id, []).append(Pole(
                id = odpt_pole.owl_same_as,
                name = odpt_pole.name(),
                operator_id = operator.id,
                titles = cls.build_titles(odpt_pole),
                station_id = station_id,
                platform = odpt_pole.odpt_platform_number,
            ))

        stations: list[Station] = []
        for station_id, poles in poles_by_station.items():

            titles: dict[str, str] = {}
            for pole in poles:
                titles = pole.titles | titles    # 先に出てきた標柱の名前を優先する

            stations.append(Station(
                id = station_id,
                name = station_id.split(":", 1)[1],
                operator_id = operator.id,
                titles = titles,
                poles = poles,
            ))

        return stations

    @classmethod
    def build_titles(cls: type[Self], odpt_pole: ODPTBusstopPole) -> dict[str, str]:

        titles = dict(odpt_pole.title or {})
        if odpt_pole.dc_title:
            titles.setdefault("ja", odpt_pole.dc_title)
        if odpt_pole.odpt_kana:
            titles.setdefault("ja-Hrkt", odpt_pole.odpt_kana)
        if "ja-Hrkt" in titles:
            titles["ja-Hrkt"] = titles["ja-Hrkt"].translate(KATAKANA_TO_HIRAGANA)

        return titles

class ODPTGTFSProvider:

    def __init__(self: Self, client: ODPTClient, feeds: list[ODPTGTFSFeed] | None = None) -> None:

        if feeds is None:
            feeds = ODPTGTFSFeeds.model_validate(config.load_toml(GTFS_FEEDS_FILE_NAME)).feeds

        self._client = client
        self._feeds = feeds

    async def get_operators(self: Self) -> list[Operator]:

        operators: list[Operator] = []
        for feed in self._feeds:
            target_file_names = ["agency.txt"]
            files = await self._client.get_files(feed.operator, feed.name, feed.date, target_file_names)
            agency = GTFSAgency.model_validate(files["agency.txt"][0])
            operators.append(ODPTGTFSProvider.build_operator(agency))

        return operators

    @classmethod
    def build_operator(cls: type[Self], agency: GTFSAgency) -> Operator:

        return Operator(id=agency.id(), name=agency.agency_name, titles={"ja": agency.agency_name})

    async def get_stations(self: Self, operators: list[Operator]) -> dict[str, list[Station]]:

        operator_ids = {operator.id for operator in operators}

        stations_by_operator: dict[str, list[Station]] = {}
        for feed in self._feeds:

            target_file_names = ["translations.txt", "agency.txt", "stops.txt"]
            files = await self._client.get_files(feed.operator, feed.name, feed.date, target_file_names)

            agency = GTFSAgency.model_validate(files["agency.txt"][0])
            if agency.id() not in operator_ids:
                continue

            gtfs_stops = [GTFSStop.model_validate(row) for row in files["stops.txt"]]
            translations = [GTFSTranslation.model_validate(row) for row in files.get("translations.txt", [])]
            stations_by_operator[agency.id()] = ODPTGTFSProvider.build_stations(agency, gtfs_stops, translations)

        return stations_by_operator

    @classmethod
    def build_stations(cls: type[Self], agency: GTFSAgency, gtfs_stops: list[GTFSStop], translations: list[GTFSTranslation]) -> list[Station]:

        titles_by_stop_name: dict[str, dict[str, str]] = {}
        for translation in translations:
            if translation.table_name == "stops" and translation.field_name == "stop_name":
                titles = titles_by_stop_name.setdefault(translation.field_value, {})
                titles[translation.language] = translation.translation

        gtfs_stops_by_id = {gtfs_stop.stop_id: gtfs_stop for gtfs_stop in gtfs_stops}

        poles_by_station: dict[str, list[Pole]] = {}    # 停留所の stop_id ごと
        for gtfs_stop in gtfs_stops:

            if gtfs_stop.location_type == "1":
                continue

            if gtfs_stop.parent_station == "":
                raise ValueError(f"{gtfs_stop.stop_id} has no parent station")

            platform = None
            if gtfs_stop.platform_code != "":
                platform = gtfs_stop.platform_code

            poles_by_station.setdefault(gtfs_stop.parent_station, []).append(Pole(
                id = gtfs_stop.id(agency),
                name = gtfs_stop.name(agency),
                operator_id = agency.id(),
                titles = cls.build_titles(gtfs_stop, titles_by_stop_name),
                station_id = gtfs_stops_by_id[gtfs_stop.parent_station].id(agency),
                platform = platform,
            ))

        stations: list[Station] = []
        for stop_id, poles in poles_by_station.items():

            gtfs_station = gtfs_stops_by_id[stop_id]
            stations.append(Station(
                id = gtfs_station.id(agency),
                name = gtfs_station.name(agency),
                operator_id = agency.id(),
                titles = cls.build_titles(gtfs_station, titles_by_stop_name),
                poles = poles,
            ))

        return stations

    @classmethod
    def build_titles(cls: type[Self], gtfs_stop: GTFSStop, titles_by_stop_name: dict[str, dict[str, str]]) -> dict[str, str]:

        return {"ja": gtfs_stop.stop_name} | titles_by_stop_name.get(gtfs_stop.stop_name, {})