from eta.models import Source, Operator, Stop
from eta.context import Context

async def get_sources(context: Context) -> list[Source]:

    sources_by_id = {source.id: source for source in context.static_db().get_sources()}

    return [sources_by_id.get(id, Source(id=id)) for id in context.source_ids()]

def matches(operator: Operator, query: str) -> bool:

    query = query.casefold()
    targets = (operator.title("ja"), operator.title("en"), operator.name)

    return any(query in target.casefold() for target in targets if target)

async def get_operators(context: Context, query: str | None) -> list[Operator]:

    operators = context.static_db().get_operators()

    if not query:
        return operators

    return [operator for operator in operators if matches(operator, query)]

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

async def update_stops(context: Context, operator_name: str | None = None) -> list[Stop]:

    operators_by_source: dict[str, list[Operator]] = {}
    if operator_name is None:
        for source_id in context.source_ids():
            operators_by_source[source_id] = context.static_db().get_operators(source_id)
    else:
        operator = context.static_db().get_operator(operator_name)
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