from typing import Self

from eta import config
from eta.models import Operator, Stop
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

        titles = dict(operator.titles or {})

        if operator.title:
            titles.setdefault("ja", operator.title)

        return Operator(id=operator.id, name=operator.name(), titles=titles)

    async def get_stops(self: Self, operators: list[Operator]) -> dict[str, list[Stop]]:

        stops_by_operator: dict[str, list[Stop]] = {}
        for operator in operators:
            odpt_poles = await self._client.build(ODPTBusstopPole, "odpt:BusstopPole", {"odpt:operator": operator.id})
            stops_by_operator[operator.id] = ODPTJSONProvider.build_stops(operator, odpt_poles)

        return stops_by_operator

    @classmethod
    def build_stops(cls: type[Self], operator: Operator, odpt_poles: list[ODPTBusstopPole]) -> list[Stop]:

        stations: dict[str, Stop] = {}    # 停留所
        poles: list[Stop] = []        # 標柱

        for odpt_pole in odpt_poles :

            pole = cls.build_pole(operator, odpt_pole)
            poles.append(pole)

            parent_id = pole.parent_id
            if parent_id is None:
                raise ValueError(f"{pole.id} has no parent")
            stations[parent_id] = cls.build_station(pole, stations.get(parent_id))

        stops: list[Stop] = []
        stops.extend(stations.values())
        stops.extend(poles)

        return stops

    @classmethod
    def build_titles(cls: type[Self], odpt_pole: ODPTBusstopPole) -> dict[str, str]:

        titles = dict(odpt_pole.titles or {})
        if odpt_pole.title:
            titles.setdefault("ja", odpt_pole.title)
        if odpt_pole.kana:
            titles.setdefault("ja-Hrkt", odpt_pole.kana)
        if "ja-Hrkt" in titles:
            titles["ja-Hrkt"] = titles["ja-Hrkt"].translate(KATAKANA_TO_HIRAGANA)

        return titles

    @classmethod
    def build_pole(cls: type[Self], operator: Operator, odpt_pole: ODPTBusstopPole) -> Stop:

        return Stop(
                id = odpt_pole.id,
                name = odpt_pole.name(),
                operator_id = operator.id,
                titles = cls.build_titles(odpt_pole),
                parent_id = odpt_pole.id.rsplit(".", 1)[0],
                platform = odpt_pole.platform_number,
            )

    @classmethod
    def build_station(cls: type[Self], pole: Stop, parent: Stop | None) -> Stop:

        if pole.parent_id is None:
            raise ValueError(f"{pole.id} has no parent")

        if parent is None:
            parent = Stop(
                    id = pole.parent_id,
                    name = pole.name.rsplit(".", 1)[0],
                    operator_id = pole.operator_id,
                )

        titles = pole.titles | parent.titles
        if titles == parent.titles:
            return parent

        return parent.model_copy(update={"titles": titles})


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

    async def get_stops(self: Self, operators: list[Operator]) -> dict[str, list[Stop]]:

        operator_ids = {operator.id for operator in operators}

        stops_by_operator: dict[str, list[Stop]] = {}
        for feed in self._feeds:

            target_file_names = ["translations.txt", "agency.txt", "stops.txt"]
            files = await self._client.get_files(feed.operator, feed.name, feed.date, target_file_names)

            agency = GTFSAgency.model_validate(files["agency.txt"][0])
            if agency.id() not in operator_ids:
                continue

            gtfs_stops = [GTFSStop.model_validate(row) for row in files["stops.txt"]]
            translations = [GTFSTranslation.model_validate(row) for row in files.get("translations.txt", [])]
            stops_by_operator[agency.id()] = ODPTGTFSProvider.build_stops(agency, gtfs_stops, translations)

        return stops_by_operator

    @classmethod
    def build_stops(cls: type[Self], agency: GTFSAgency, gtfs_stops: list[GTFSStop], translations: list[GTFSTranslation]) -> list[Stop]:

        titles_by_stop_name: dict[str, dict[str, str]] = {}
        for translation in translations:
            if translation.table_name == "stops" and translation.field_name == "stop_name":
                titles = titles_by_stop_name.setdefault(translation.field_value, {})
                titles[translation.language] = translation.translation

        gtfs_stops_by_id = {gtfs_stop.stop_id: gtfs_stop for gtfs_stop in gtfs_stops}

        stops: list[Stop] = []
        for gtfs_stop in gtfs_stops:

            parent_id = None
            if gtfs_stop.parent_station != "":
                parent_id = gtfs_stops_by_id[gtfs_stop.parent_station].id(agency)

            platform = None
            if gtfs_stop.platform_code != "":
                platform = gtfs_stop.platform_code

            stops.append(Stop(
                id = gtfs_stop.id(agency),
                name = gtfs_stop.name(agency),
                operator_id = agency.id(),
                titles = {"ja": gtfs_stop.stop_name} | titles_by_stop_name.get(gtfs_stop.stop_name, {}),
                parent_id = parent_id,
                platform = platform,
            ))

        return stops