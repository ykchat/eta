import functools
from collections.abc import Callable

import httpx
import typer
from rich.console import Console
from rich.table import Table
from rich.markup import escape

from eta.models import SourceStats, Operator, Station, Pole
from eta.errors import ConfigError, UnsupportedError

console = Console()

def handle_errors[**P, T](command: Callable[P, T]) -> Callable[P, T]:

    @functools.wraps(command)    # 引数の情報(Typer が読む)を、元の関数から写す
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return command(*args, **kwargs)
        except ConfigError as error:
            console.print(f"[red]{escape(str(error))}[/]")
            raise typer.Exit(1)
        except UnsupportedError as error:
            console.print(f"[red]{escape(str(error))}[/]")
            raise typer.Exit(1)
        except KeyError  as error:
            console.print(f"[red]{escape(str(error.args[0]))} が見つかりません[/]")
            raise typer.Exit(1)
        except httpx.HTTPStatusError as error:
            console.print(f"[dim]{escape(str(error).splitlines()[0])}[/]")
            raise typer.Exit(1)
        except httpx.HTTPError as error:
            console.print(f"[red]接続に失敗しました ({type(error).__name__})[/]")
            console.print(f"[dim]{escape(str(error.request.url))}[/]")
            raise typer.Exit(1)

    return wrapper

def show_sources(sources: list[SourceStats]) -> None:

    table = Table(
        title=f"取得元: {len(sources)} 件",
        title_justify="left",
        header_style="bold cyan",
    )
    table.add_column("取得元", style="bold")
    table.add_column("事業者数", justify="right")
    table.add_column("停留所数", justify="right")
    table.add_column("標柱数", justify="right")
    table.add_column("更新日時")

    for stats in sources:
        updated_at = stats.source.updated_at.astimezone().strftime("%Y-%m-%d %H:%M") if stats.source.updated_at else "-"
        table.add_row(
            escape(stats.source.id),
            str(stats.operator_count),
            str(stats.station_count),
            str(stats.pole_count),
            updated_at
        )

    console.print(table)

def show_operators(operators: list[Operator], query: str | None, source_id: str | None = None) -> None:

    where = f"({escape(source_id)})" if source_id else ""

    if not operators:
        what = f"「{escape(query)}」に一致する" if query else ""
        console.print(f"[yellow]{what}事業者{where}は見つかりません[/]")
        return

    table = Table(
        title=f"事業者{where}: {len(operators)} 件",
        title_justify="left",
        header_style="bold cyan",
    )
    table.add_column("名前", style="bold")
    table.add_column("事業者")
    table.add_column("English", style="dim")

    for operator in operators:
        table.add_row(
            escape(operator.name),
            escape(operator.title("ja") or "-"),
            escape(operator.title("en") or "-"),
        )

    console.print(table)

def show_stations(stations: list[Station], operators: dict[str, Operator], pole_counts: dict[str, int], query: str | None) -> None:

    if not stations:
        prefix = f"「{escape(query)}」に一致する" if query else ""
        console.print(f"[yellow]{prefix}停留所は見つかりません[/]")
        return

    table = Table(
        title=f"停留所: {len(stations)} 件",
        title_justify="left",
        header_style="bold cyan",
    )
    table.add_column("名前", style="bold", overflow="fold")
    table.add_column("停留所")
    table.add_column("かな")
    table.add_column("English", style="dim")
    table.add_column("事業者")
    table.add_column("標柱数", justify="right")

    for station in stations:
        operator = operators[station.operator_id]
        table.add_row(
            escape(station.name),
            escape(station.title("ja") or "-"),
            escape(station.title("ja-Hrkt") or "-"),
            escape(station.title("en") or "-"),
            escape(operator.title("ja") or operator.name),
            str(pole_counts.get(station.id, 0)),
        )

    console.print(table)

def show_poles(station: Station, operator: Operator, poles: list[Pole]) -> None:

    title = f"{station.title('ja') or station.name}({operator.title('ja') or operator.name})の標柱"

    if not poles:
        console.print(f"[yellow]{escape(title)}は見つかりません[/]")
        return

    table = Table(
        title=f"{escape(title)}: {len(poles)} 件",
        title_justify="left",
        header_style="bold cyan",
    )
    table.add_column("名前", style="bold", overflow="fold")
    table.add_column("のりば", justify="right")

    for stop in poles:
        table.add_row(
            escape(stop.name),
            escape(stop.platform or "-"),
        )

    console.print(table)