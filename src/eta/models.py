from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field

# 取得元
class Source(BaseModel):

    model_config = ConfigDict(frozen=True)

    id: str
    start_on: str | None = None
    updated_at: datetime | None = None

# 取得元の集計
class SourceStats(BaseModel):

    model_config = ConfigDict(frozen=True)

    source: Source
    operator_count: int = 0
    station_count: int = 0
    pole_count: int = 0

# 名前を言語ごとに持つモデル
class TitledModel(BaseModel):

    model_config = ConfigDict(frozen=True)

    titles: dict[str, str] = Field(default_factory=dict)

    def title(self: Self, locale: str) -> str | None:

        return self.titles.get(locale)

# 事業者
class Operator(TitledModel):

    id: str
    name: str

# 停留所・標柱
class Stop(TitledModel):

    id: str
    name: str
    operator_id: str

# 標柱
class Pole(Stop):

    station_id: str                 # 属する停留所
    platform: str | None = None     # のりば番号

# 停留所
class Station(Stop):

    poles: list[Pole] = Field(default_factory=list[Pole])

# 取得元毎の静的データ
class StaticBundle(BaseModel):

    model_config = ConfigDict(frozen=True)

    source: Source
    operators: list[Operator]
    stations: dict[str, list[Station]]
