from pathlib import Path
from contextlib import aclosing

import httpx
import pytest

from eta.schemas.odpt import ODPTOperator, ODPTBusstopPole
from eta.schemas.gtfs import GTFSTranslation, GTFSAgency, GTFSStop
from eta.schemas.feeds import ODPTGTFSFeed
from eta.models import Source, StaticBundle
from eta.providers.odpt.client import ODPTClient
from eta.providers.odpt.provider import ODPTJSONProvider, ODPTGTFSProvider
from eta.errors import UnsupportedError

from tests import helper
from tests.constants import TOEI, RINKO, TOEI_STATION, TOEI_POLE_1, TOEI_POLE_6, RINKO_STATION

pytestmark = pytest.mark.anyio

TOEI_ODPT_OPERATOR = {
        "owl:sameAs": "odpt.Operator:Toei",
        "dc:title": "東京都交通局",
        "odpt:operatorTitle": {"ja": "東京都交通局", "en": "Bureau of Transportation, Tokyo Metropolitan Government"},
    }
TOEI_ODPT_POLES = [
        {
            "owl:sameAs": "odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
            "dc:title": "新宿駅西口",
            "title": {"ja": "新宿駅西口", "en": "Shinjuku Sta. Nishiguchi (West Exit)"},
            "odpt:kana": "しんじゅくえきにしぐち",
            "odpt:operator": ["odpt.Operator:Toei"],
            "odpt:platformNumber": "36",
        },
        {
            "owl:sameAs": "odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.6",
            "dc:title": "新宿駅西口",
            "odpt:kana": "しんじゅくえきにしぐち",
            "odpt:operator": ["odpt.Operator:Toei"],
        },
    ]
TOEI_STATION_WITH_REVERSED_POLES = TOEI_STATION.model_copy(update={"poles": [TOEI_POLE_6, TOEI_POLE_1]})

KEIO_ODPT_OPERATOR = {"owl:sameAs": "odpt.Operator:Keio", "dc:title": "京王電鉄"}

RINKO_FEED = ODPTGTFSFeed(operator="KawasakiTsurumiRinkoBus", name="allrinko")
RINKO_FILE_URL = "https://files.example/odpt/KawasakiTsurumiRinkoBus/allrinko-20261101.zip"
RINKO_AGENCY = (
        "agency_id,agency_name\n"
        "5020001072478,川崎鶴見臨港バス株式会社\n"
    )
RINKO_STOPS = (
        "stop_id,stop_name,location_type,parent_station,platform_code\n"
        "10,川崎駅前,1,,\n"
        "10_1,川崎駅前,0,10,1\n"
        "10_2,川崎駅前,0,10,2\n"
    )
RINKO_TRANSLATIONS = (
        "table_name,field_name,language,translation,field_value\n"
        "stops,stop_name,en,Kawasaki Sta.,川崎駅前\n"
        "stops,stop_name,ja-Hrkt,かわさきえきまえ,川崎駅前\n"
    )

async def test_get_bundle_from_odpt() -> None:

    transport = helper.mock_by_path({
            "/api/v4/odpt:Operator": [TOEI_ODPT_OPERATOR],
            "/api/v4/odpt:BusstopPole": TOEI_ODPT_POLES,
        })
    async with aclosing(ODPTClient("dummy", transport=transport)) as client:
        bundle = await ODPTJSONProvider(client, "odpt_json").get_bundle()

    assert bundle == StaticBundle(
        source=Source(id="odpt_json"),
        operators=[TOEI],
        stations={TOEI.id: [TOEI_STATION]},
    )

async def test_get_bundle_from_odpt_with_operator() -> None:

    transport = helper.mock_by_path({
            "/api/v4/odpt:Operator": [TOEI_ODPT_OPERATOR, KEIO_ODPT_OPERATOR],
            "/api/v4/odpt:BusstopPole": TOEI_ODPT_POLES,
        })
    async with aclosing(ODPTClient("dummy", transport=transport)) as client:
        bundle = await ODPTJSONProvider(client, "odpt_json").get_bundle(TOEI.name)

    assert bundle.operators == [TOEI]                    # 指定した事業者だけ
    assert bundle.stations == {TOEI.id: [TOEI_STATION]}

async def test_get_bundle_from_odpt_with_unknown_operator() -> None:

    transport = helper.mock_by_path({"/api/v4/odpt:Operator": [TOEI_ODPT_OPERATOR]})
    async with aclosing(ODPTClient("dummy", transport=transport)) as client:
        with pytest.raises(KeyError):
            await ODPTJSONProvider(client, "odpt_json").get_bundle("Unknown")

def test_build_operator_with_titles_from_odpt() -> None:

    odpt = ODPTOperator.model_validate(TOEI_ODPT_OPERATOR)

    assert ODPTJSONProvider.build_operator(odpt) == TOEI

def test_build_operator_without_titles_from_odpt() -> None:

    odpt = ODPTOperator.model_validate(KEIO_ODPT_OPERATOR)

    operator = ODPTJSONProvider.build_operator(odpt)

    assert operator.title("ja") == "京王電鉄"
    assert operator.title("en") is None

def test_build_operator_without_any_title_from_odpt() -> None:

    odpt = ODPTOperator.model_validate({"owl:sameAs": "odpt.Operator:Unknown"})

    assert ODPTJSONProvider.build_operator(odpt).titles == {}


def test_build_stations_from_odpt() -> None:

    odpt_poles = [ODPTBusstopPole.model_validate(odpt_pole) for odpt_pole in TOEI_ODPT_POLES]

    stations = ODPTJSONProvider.build_stations(TOEI, odpt_poles)

    assert stations == [TOEI_STATION]

def test_build_stations_from_odpt_reversed() -> None:

    odpt_poles = [ODPTBusstopPole.model_validate(odpt_pole) for odpt_pole in reversed(TOEI_ODPT_POLES)]

    stations = ODPTJSONProvider.build_stations(TOEI, odpt_poles)

    assert stations == [TOEI_STATION_WITH_REVERSED_POLES]    # 標柱は出てきた順

@pytest.mark.parametrize("pole", [
    {   # title にカタカナの読み仮名がある
        "owl:sameAs": "odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
        "dc:title": "新宿駅西口",
        "title": {"ja": "新宿駅西口", "ja-Hrkt": "シンジュクエキニシグチ"},
    },
    {   # odpt:kana がカタカナ
        "owl:sameAs": "odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
        "dc:title": "新宿駅西口",
        "odpt:kana": "シンジュクエキニシグチ",
    },
])
def test_build_titles_with_katakana(pole: dict[str, object]) -> None:

    titles = ODPTJSONProvider.build_titles(ODPTBusstopPole.model_validate(pole))

    assert titles == {"ja": "新宿駅西口", "ja-Hrkt": "しんじゅくえきにしぐち"}

def test_build_titles_without_dc_title() -> None:

    odpt_pole = ODPTBusstopPole.model_validate({
            "owl:sameAs": "odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
            "title": {"ja": "新宿駅西口", "en": "Shinjuku Sta. Nishiguchi (West Exit)"},
        })

    titles = ODPTJSONProvider.build_titles(odpt_pole)

    assert titles == {"ja": "新宿駅西口", "en": "Shinjuku Sta. Nishiguchi (West Exit)"}

async def test_get_stations_from_odpt() -> None:

    urls: list[httpx.URL] = []
    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=TOEI_ODPT_POLES, urls=urls))) as client:
        stations_by_operator = await ODPTJSONProvider(client, "odpt_json").get_stations([TOEI])

    assert stations_by_operator == {TOEI.id: [TOEI_STATION]}

    url = urls[0]
    assert url.params["odpt:operator"] == "odpt.Operator:Toei"

async def test_get_bundle_from_gtfs() -> None:

    content = helper.make_zip({
            "agency.txt": RINKO_AGENCY,
            "stops.txt": RINKO_STOPS,
            "translations.txt": RINKO_TRANSLATIONS,
        })

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=content, location=RINKO_FILE_URL))) as client:
        bundle = await ODPTGTFSProvider(client, RINKO_FEED.id(), [RINKO_FEED]).get_bundle()

    assert bundle == StaticBundle(
        source=Source(id=RINKO_FEED.id(), start_on="20261101"),
        operators=[RINKO],
        stations={RINKO.id: [RINKO_STATION]},
    )

async def test_get_bundle_from_gtfs_with_operator() -> None:

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed())) as client:
        with pytest.raises(UnsupportedError):    # GTFS は事業者の指定に対応していない
            await ODPTGTFSProvider(client, RINKO_FEED.id(), [RINKO_FEED]).get_bundle(RINKO.name)

def test_build_operator_from_gtfs() -> None:

    agency = GTFSAgency.model_validate({
            "agency_id": "5020001072478",
            "agency_name": "川崎鶴見臨港バス株式会社",
            "agency_url": "https://www.rinkobus.co.jp/",
        })

    assert ODPTGTFSProvider.build_operator(agency) == RINKO

async def test_get_operators_from_gtfs() -> None:

    content = helper.make_zip({
            "agency.txt": RINKO_AGENCY,
            "stops.txt": RINKO_STOPS,
        })

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=content, location=RINKO_FILE_URL))) as client:
        operators = await ODPTGTFSProvider(client, RINKO_FEED.id(), [RINKO_FEED]).get_operators()

    assert len(operators) == 1

    assert operators[0] == RINKO

def test_build_stations_from_gtfs() -> None:

    translations = [
        GTFSTranslation.model_validate({
                "table_name": "stops",
                "field_name": "stop_name",
                "language": "ja-Hrkt",
                "translation": "かわさきえきまえ",
                "field_value": "川崎駅前",
            }),
        GTFSTranslation.model_validate({
                "table_name": "stops",
                "field_name": "stop_name",
                "language": "en",
                "translation": "Kawasaki Sta.",
                "field_value": "川崎駅前",
            }),
        GTFSTranslation.model_validate({
                "table_name": "stop_times",
                "field_name": "stop_headsign",
                "language": "en",
                "translation": "KAWASAKI STA.",
                "field_value": "川崎駅前",
            }),
    ]

    agency = GTFSAgency.model_validate({
            "agency_id": "5020001072478",
            "agency_name": "川崎鶴見臨港バス株式会社",
        })

    gtfs_stops = [
        GTFSStop.model_validate({
                "stop_id": "10",
                "stop_name": "川崎駅前",
                "location_type": "1"}
            ),
        GTFSStop.model_validate({
                "stop_id": "10_1",
                "stop_name": "川崎駅前",
                "location_type": "0",
                "parent_station": "10",
                "platform_code": "1",
            }),
        GTFSStop.model_validate({
                "stop_id": "10_2",
                "stop_name": "川崎駅前",
                "location_type": "0",
                "parent_station": "10",
                "platform_code": "2",
            }),
    ]

    stations = ODPTGTFSProvider.build_stations(agency, gtfs_stops, translations)

    assert stations == [RINKO_STATION]

async def test_get_stations_from_gtfs() -> None:

    content = helper.make_zip({
            "agency.txt": RINKO_AGENCY,
            "stops.txt": RINKO_STOPS,
            "translations.txt": RINKO_TRANSLATIONS,
        })

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=content, location=RINKO_FILE_URL))) as client:
        stations_by_operator = await ODPTGTFSProvider(client, RINKO_FEED.id(), [RINKO_FEED]).get_stations([RINKO])

    assert stations_by_operator == {RINKO.id: [RINKO_STATION]}

async def test_get_stations_from_gtfs_of_other_operator() -> None:

    content = helper.make_zip({
            "agency.txt": RINKO_AGENCY,
            "stops.txt": RINKO_STOPS,
            "translations.txt": RINKO_TRANSLATIONS,
        })

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=content, location=RINKO_FILE_URL))) as client:
        stations_by_operator = await ODPTGTFSProvider(client, RINKO_FEED.id(), [RINKO_FEED]).get_stations([TOEI])

    assert stations_by_operator == {}

def test_build_stations_from_gtfs_without_parent() -> None:

    agency = GTFSAgency.model_validate({
            "agency_id": "5020001072478",
            "agency_name": "川崎鶴見臨港バス株式会社",
        })

    gtfs_stops = [
        GTFSStop.model_validate({
                "stop_id": "20",
                "stop_name": "川崎駅前",
                "location_type": "0",
            }),
    ]

    with pytest.raises(ValueError):
        ODPTGTFSProvider.build_stations(agency, gtfs_stops, [])

async def test_feeds_from_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    monkeypatch.chdir(tmp_path)

    toml_dir = tmp_path / ".eta"
    toml_dir.mkdir()
    toml_file = toml_dir / "odpt_gtfs.toml"
    toml_file.write_text(
        '[[feeds]]\noperator = "KawasakiTsurumiRinkoBus"\nname = "allrinko"\n',
        encoding="utf-8",
    )

    assert ODPTGTFSProvider.source_ids() == ["odpt_gtfs.KawasakiTsurumiRinkoBus.allrinko"]

    content = helper.make_zip({
            "agency.txt": RINKO_AGENCY,
            "stops.txt": RINKO_STOPS,
        })

    urls: list[httpx.URL] = []
    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=content, urls=urls, location=RINKO_FILE_URL))) as client:
        await ODPTGTFSProvider(client, "odpt_gtfs.KawasakiTsurumiRinkoBus.allrinko").get_operators()

    url = urls[0]
    assert url.path == "/api/v4/files/odpt/KawasakiTsurumiRinkoBus/allrinko.zip"
    assert url.params["date"] == "current"

def test_missing_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    monkeypatch.chdir(tmp_path)

    assert ODPTGTFSProvider.source_ids() == []