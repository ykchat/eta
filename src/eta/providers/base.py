from typing import Self, Protocol

from eta.models import Operator, Station

class Provider(Protocol):

    async def get_operators(self: Self) -> list[Operator]: ...

    async def get_stations(self: Self, operators: list[Operator]) -> dict[str, list[Station]]: ...