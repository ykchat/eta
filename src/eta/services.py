from collections.abc import Sequence

from eta.models import Source, SourceStats, TitledModel, Operator, Stop, Station, Pole, StaticBundle
from eta.context import Context

async def get_source_stats(context: Context) -> list[SourceStats]:

    stats_by_id = {stats.source.id: stats for stats in context.static_db().get_source_stats()}

    return [stats_by_id.get(id, SourceStats(source=Source(id=id))) for id in context.source_ids()]

async def update_sources(context: Context, source_id: str | None = None, operator_name: str | None = None) -> list[StaticBundle]:

    if source_id is None:
        target_source_ids = context.source_ids()
    else:
        target_source_ids = [source_id]

    bundles: list[StaticBundle] = []
    for target_source_id in target_source_ids:
        provider = await context.provider(target_source_id)
        bundle = await provider.get_bundle(operator_name)
        if operator_name is None:
            context.static_db().save_source_bundle(bundle)
        else:
            context.static_db().save_operator_bundle(bundle)
        bundles.append(bundle)

    return bundles

def matches(target: TitledModel, query: str) -> bool:

    query = query.casefold()

    return any(query in title.casefold() for title in target.titles.values())

async def get_operators(context: Context, query: str | None, source_id: str | None = None) -> list[Operator]:

    if source_id is None:
        operators = context.static_db().get_operators()
    else:
        provider = await context.provider(source_id)
        operators = await provider.get_operators()

    if not query:
        return operators

    return [operator for operator in operators if matches(operator, query)]

async def get_operators_by_id(context: Context, stops: Sequence[Stop]) -> dict[str, Operator]:

    operators_by_id: dict[str, Operator] = {}
    for stop in stops:
        if stop.operator_id not in operators_by_id:
            operators_by_id[stop.operator_id] = context.static_db().get_operator_by_id(stop.operator_id)

    return operators_by_id

async def get_station_by_name(context: Context, name: str) -> Station:

    return context.static_db().get_station_by_name(name)

async def get_stations(context: Context, query: str | None) -> list[Station]:

    stations = context.static_db().get_stations()

    if not query:
        return stations

    return [station for station in stations if matches(station, query)]

async def get_pole_counts(context: Context) -> dict[str, int]:

    return context.static_db().get_pole_counts()

async def get_poles(context: Context, station: Station) -> list[Pole]:

    def order(pole: Pole) -> tuple[int, int, str]:
        if pole.platform is None:
            return (2, 0, pole.name)
        if pole.platform.isdigit():
            return (0, int(pole.platform), pole.name)
        return (1, 0, pole.platform)

    return sorted(context.static_db().get_poles(station.id), key=order)
