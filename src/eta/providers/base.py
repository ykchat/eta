from typing import Self, Protocol

from eta.models import Operator, Station, StaticBundle
from eta.providers.odpt.client import ODPTClient

class Provider(Protocol):

    def __init__(self: Self, client: ODPTClient, source_id: str) -> None: ...

    async def get_bundle(self: Self, operator_name: str | None = None) -> StaticBundle: ...

    async def get_operators(self: Self) -> list[Operator]: ...

    async def get_stations(self: Self, operators: list[Operator]) -> dict[str, list[Station]]: ...

    @classmethod
    def source_ids(cls: type[Self]) -> list[str]: ...


