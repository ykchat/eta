from eta.models import Source, TitledModel, Operator, Stop
from eta.context import Context

async def get_sources(context: Context) -> list[Source]:

    sources_by_id = {source.id: source for source in context.static_db().get_sources()}

    return [sources_by_id.get(id, Source(id=id)) for id in context.source_ids()]

def matches(target: TitledModel, query: str) -> bool:

    query = query.casefold()

    return any(query in title.casefold() for title in target.titles.values())

async def get_operators(context: Context, query: str | None) -> list[Operator]:

    operators = context.static_db().get_operators()

    if not query:
        return operators

    return [operator for operator in operators if matches(operator, query)]

async def get_operators_by_id(context: Context, stops: list[Stop]) -> dict[str, Operator]:

    operators_by_id: dict[str, Operator] = {}
    for stop in stops:
        if stop.operator_id not in operators_by_id:
            operators_by_id[stop.operator_id] = context.static_db().get_operator_by_id(stop.operator_id)

    return operators_by_id

async def update_operators(context: Context, source_id: str | None = None) -> list[Operator]:

    if source_id is None:
        target_source_ids = context.source_ids()
    else:
        target_source_ids = [source_id]

    operators: list[Operator] = []
    for target_source_id in target_source_ids:
        provider = await context.provider(target_source_id)
        operators_from_source = await provider.get_operators()
        context.static_db().save_operators(target_source_id, operators_from_source)
        operators.extend(operators_from_source)

    return operators

async def get_station_by_name(context: Context, name: str) -> Stop:

    return context.static_db().get_station_by_name(name)

async def get_stations(context: Context, query: str | None) -> list[Stop]:

    stations = context.static_db().get_stations()

    if not query:
        return stations

    return [station for station in stations if matches(station, query)]

async def get_stops(context: Context, station: Stop) -> list[Stop]:

    def order(stop: Stop) -> tuple[int, int, str]:
        if stop.platform is None:
            return (2, 0, stop.name)
        if stop.platform.isdigit():
            return (0, int(stop.platform), stop.name)
        return (1, 0, stop.platform)

    return sorted(context.static_db().get_stops(station.id), key=order)

async def update_stops(context: Context, operator_name: str | None = None) -> list[Stop]:

    operators_by_source: dict[str, list[Operator]] = {}
    if operator_name is None:
        for source_id in context.source_ids():
            operators_by_source[source_id] = context.static_db().get_operators(source_id)
    else:
        operator = context.static_db().get_operator_by_name(operator_name)
        operators_by_source[context.static_db().get_source_id(operator)] = [operator]

    stops_by_operator: dict[str, list[Stop]] = {}
    for source_id, operators in operators_by_source.items():
        if len(operators) == 0:
            continue
        provider = await context.provider(source_id)
        stops_by_operator |= await provider.get_stops(operators)

    stops: list[Stop] = []
    for operator_id, operator_stops in stops_by_operator.items():
        context.static_db().save_stops(operator_id, operator_stops)
        stops.extend(operator_stops)

    return stops