from typing import Self

from pydantic import BaseModel, ConfigDict, Field

class ODPTModel(BaseModel):

    model_config = ConfigDict(populate_by_name=True, extra="allow", frozen=True)

    id: str = Field(alias="owl:sameAs")
    title: str | None = Field(default=None, alias="dc:title")

    def name(self: Self) -> str:

        return self.id.split(":", 1)[-1]

# 事業者 rdf:type = odpt:Operator
class ODPTOperator(ODPTModel):

    titles: dict[str, str] | None = Field(default=None, alias="odpt:operatorTitle")

# 標柱 rdf:type = odpt:BusstopPole
class ODPTBusstopPole(ODPTModel):

    titles: dict[str, str] | None = Field(default=None, alias="title")
    kana: str | None = Field(default=None, alias="odpt:kana")
    operators: list[str] = Field(default_factory=list, alias="odpt:operator")
    platform_number: str | None = Field(default=None, alias="odpt:platformNumber")
