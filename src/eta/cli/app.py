from enum import StrEnum
from typing import Annotated

import typer

from eta.cli import context, render
from eta import services

class Target(StrEnum):

    OPERATORS = "operators"
    STATIONS = "stations"
    POLES = "poles"

app = typer.Typer(
    help="Show bus arrival information.",
    add_completion=False,
    no_args_is_help=True,
    pretty_exceptions_show_locals=False
)

sources_app = typer.Typer(
    help="Manage data sources.",
    no_args_is_help=True
)
app.add_typer(sources_app, name="sources")

@app.command("search", help="Search by part of a name.")
@render.handle_errors
def search(
    target: Annotated[Target, typer.Argument(help="What to search")],
    query: Annotated[str | None, typer.Argument(help="Part of a name (all when omitted)")] = None,
    source_id: Annotated[str | None, typer.Option("--source", help="Source to search on the server (operators only)")] = None,
) -> None:

    if source_id is not None and target != Target.OPERATORS:
        raise typer.BadParameter("--source is only for operators")

    match target:

        case Target.OPERATORS:

            operators = context.call(services.get_operators, query, source_id)

            render.show_operators(operators, query, source_id)

        case Target.STATIONS:

            stations = context.call(services.get_stations, query)
            pole_counts = context.call(services.get_pole_counts)
            operators = context.call(services.get_operators_by_id, stations)

            render.show_stations(stations, operators, pole_counts, query)

        case Target.POLES:

            if query is None:
                raise typer.BadParameter("specify a station name")

            station = context.call(services.get_station_by_name, query)
            poles = context.call(services.get_poles, station)
            operators = context.call(services.get_operators_by_id, [station])

            render.show_poles(station, operators[station.operator_id], poles)

@sources_app.command("list", help="List data sources.")
@render.handle_errors
def list_sources() -> None:

    sources = context.call(services.get_source_stats)
    render.show_sources(sources)

@sources_app.command("update", help="Import data from sources.")
@render.handle_errors
def update_sources(
    source_id: Annotated[str | None, typer.Argument(metavar="SOURCE", help="Source to import (all when omitted)")] = None,
    operator_name: Annotated[str | None, typer.Option("--operator", help="Operator to import (needs a source)")] = None,
) -> None:

    if operator_name is not None and source_id is None:
        raise typer.BadParameter("--operator needs a source")

    bundles = context.call(services.update_sources, source_id, operator_name)

    operator_count = 0
    station_count = 0
    pole_count = 0
    for bundle in bundles:
        operator_count += len(bundle.operators)
        for stations in bundle.stations.values():
            station_count += len(stations)
            for station in stations:
                pole_count += len(station.poles)

    render.console.print(f"事業者を {operator_count} 件、停留所を {station_count} 件、標柱を {pole_count} 件取り込みました")