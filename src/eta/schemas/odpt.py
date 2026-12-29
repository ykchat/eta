from typing import Self

from pydantic import BaseModel, ConfigDict, Field

class ODPTModel(BaseModel):

    model_config = ConfigDict(extra="allow", frozen=True)

    owl_same_as: str = Field(alias="owl:sameAs")
    dc_title: str | None = Field(default=None, alias="dc:title")

    def name(self: Self) -> str:

        return self.owl_same_as.split(":", 1)[-1]

# 事業者 rdf:type = odpt:Operator
class ODPTOperator(ODPTModel):

    odpt_operator_title: dict[str, str] | None = Field(default=None, alias="odpt:operatorTitle")

# 標柱 rdf:type = odpt:BusstopPole
class ODPTBusstopPole(ODPTModel):

    title: dict[str, str] | None = None
    odpt_kana: str | None = Field(default=None, alias="odpt:kana")
    odpt_operator: list[str] = Field(default_factory=list, alias="odpt:operator")
    odpt_platform_number: str | None = Field(default=None, alias="odpt:platformNumber")
