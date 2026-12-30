from typing import Self

from pydantic import BaseModel, ConfigDict

class ODPTGTFSFeed(BaseModel):

    model_config = ConfigDict(frozen=True)

    operator: str
    name: str
    date: str

    def id(self: Self) -> str:

        return f"odpt_gtfs.{self.operator}.{self.name}"

class ODPTGTFSFeeds(BaseModel):

    feeds: list[ODPTGTFSFeed] = []