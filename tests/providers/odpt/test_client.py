from pathlib import Path
from contextlib import aclosing

import httpx
import pytest

from eta.errors import ConfigError
from eta.providers.odpt.client import ODPTClient, MAX_RESULTS
from eta.schemas.odpt import ODPTOperator

from tests import helper

pytestmark = pytest.mark.anyio

OPERATORS = [{"owl:sameAs": "odpt.Operator:Toei", "dc:title": "東京都交通局"}]
FILE_URL = "https://files.example/odpt/KawasakiTsurumiRinkoBus/allrinko-20261101.zip"

async def test_build_models() -> None:

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=OPERATORS))) as client:
        (operator,) = await client.build(ODPTOperator, "odpt:Operator")

    assert operator.owl_same_as == "odpt.Operator:Toei"

async def test_get_json() -> None:

    urls: list[httpx.URL] = []
    async with aclosing(ODPTClient("SECRET", transport=helper.mock_fixed(body=OPERATORS, urls=urls))) as client:
        await client.get_json("odpt:BusstopPole", {"dc:title": "新宿駅西口"})

    url = urls[0]
    assert url.path == "/api/v4/odpt:BusstopPole"
    assert url.params["dc:title"] == "新宿駅西口"
    assert url.params["acl:consumerKey"] == "SECRET"

async def test_truncated_results() -> None:

    results = [{"owl:sameAs": f"odpt.BusstopPole:Test.{number}"} for number in range(MAX_RESULTS)]

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=results))) as client:
        with pytest.raises(RuntimeError):
            await client.get_json("odpt:BusstopPole")

async def test_get_files() -> None:

    content = helper.make_zip({"agency.txt": "\ufeffagency_id,agency_name\n1,A\n", "stops.txt": "stop_id\n"})
    urls: list[httpx.URL] = []

    async with aclosing(ODPTClient("SECRET", transport=helper.mock_fixed(body=content, urls=urls, location=FILE_URL))) as client:
        gtfs_files = await client.get_files("KawasakiTsurumiRinkoBus", "allrinko", "current", ["agency.txt", "stops.txt"])

    assert gtfs_files.start_on == "20261101"
    assert gtfs_files.data == {"agency.txt": [{"agency_id": "1", "agency_name": "A"}], "stops.txt": []}

    url = urls[0]
    assert url.path == "/api/v4/files/odpt/KawasakiTsurumiRinkoBus/allrinko.zip"
    assert url.params["date"] == "current"

async def test_get_files_without_redirect() -> None:

    content = helper.make_zip({"agency.txt": "agency_id,agency_name\n1,A\n"})

    async with aclosing(ODPTClient("dummy", transport=helper.mock_fixed(body=content))) as client:
        with pytest.raises(RuntimeError):
            await client.get_files("KawasakiTsurumiRinkoBus", "allrinko", "current", ["agency.txt"])

async def test_access_token_is_masked_on_error() -> None:

    async with aclosing(ODPTClient("SECRET", transport=helper.mock_fixed(status=429, body=OPERATORS))) as client:
        with pytest.raises(httpx.HTTPStatusError) as error:
            await client.get_json("odpt:Operator")

    assert "SECRET" not in str(error.value)
    assert "SECRET" not in str(error.value.request.url)

async def test_access_token_is_masked_on_connection_error() -> None:

    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("接続できません", request=request)

    async with aclosing(ODPTClient("SECRET", transport=httpx.MockTransport(fail))) as client:
        with pytest.raises(httpx.ConnectError) as error:
            await client.get_json("odpt:Operator")

    assert "SECRET" not in str(error.value.request.url)

def clear_access_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    monkeypatch.setenv("ODPT_ACCESS_TOKEN", "")
    monkeypatch.delenv("ODPT_ACCESS_TOKEN")
    monkeypatch.chdir(tmp_path)

def test_missing_access_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    clear_access_token(tmp_path, monkeypatch)

    with pytest.raises(ConfigError):
        ODPTClient()

async def test_access_token_from_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    clear_access_token(tmp_path, monkeypatch)

    env_dir = tmp_path / ".secrets"
    env_dir.mkdir()
    env_file = env_dir / "odpt.env"
    env_file.write_text("ODPT_ACCESS_TOKEN=FROM_FILE\n")

    urls: list[httpx.URL] = []
    async with aclosing(ODPTClient(transport=helper.mock_fixed(body=OPERATORS, urls=urls))) as client:
        await client.get_json("odpt:Operator")

    assert urls[0].params["acl:consumerKey"] == "FROM_FILE"