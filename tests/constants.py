from eta.models import Source, Operator, Station, Pole, StaticBundle

# 事業者

TOEI = Operator(
        id="odpt.Operator:Toei",
        name="Toei",
        titles={"ja": "東京都交通局", "en": "Bureau of Transportation, Tokyo Metropolitan Government"},
    )
KEIO = Operator(
        id="odpt.Operator:Keio",
        name="Keio",
        titles={"ja": "京王電鉄"},
    )
RINKO = Operator(
        id="gtfs.Operator:川崎鶴見臨港バス株式会社",
        name="川崎鶴見臨港バス株式会社",
        titles={"ja": "川崎鶴見臨港バス株式会社"},
    )

# 都営(ODPT)の停留所と標柱

TOEI_POLE_1 = Pole(
        id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.1",
        name="Toei.ShinjukuStationNishiguchi.702.1",
        operator_id=TOEI.id,
        titles={"ja": "新宿駅西口", "en": "Shinjuku Sta. Nishiguchi (West Exit)", "ja-Hrkt": "しんじゅくえきにしぐち"},
        station_id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702",
        platform="36",
    )
TOEI_POLE_6 = Pole(
        id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702.6",
        name="Toei.ShinjukuStationNishiguchi.702.6",
        operator_id=TOEI.id,
        titles={"ja": "新宿駅西口", "ja-Hrkt": "しんじゅくえきにしぐち"},
        station_id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702",
    )
TOEI_STATION = Station(
        id="odpt.BusstopPole:Toei.ShinjukuStationNishiguchi.702",
        name="Toei.ShinjukuStationNishiguchi.702",
        operator_id=TOEI.id,
        titles={"ja": "新宿駅西口", "en": "Shinjuku Sta. Nishiguchi (West Exit)", "ja-Hrkt": "しんじゅくえきにしぐち"},
        poles=[TOEI_POLE_1, TOEI_POLE_6],
    )

# 臨港バス(GTFS)の停留所と標柱

RINKO_POLE_1 = Pole(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10.1",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10.1",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前", "en": "Kawasaki Sta.", "ja-Hrkt": "かわさきえきまえ"},
        station_id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
        platform="1",
    )
RINKO_POLE_2 = Pole(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10.2",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10.2",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前", "en": "Kawasaki Sta.", "ja-Hrkt": "かわさきえきまえ"},
        station_id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
        platform="2",
    )
RINKO_STATION = Station(
        id="gtfs.BusstopPole:川崎鶴見臨港バス株式会社.川崎駅前.10",
        name="川崎鶴見臨港バス株式会社.川崎駅前.10",
        operator_id=RINKO.id,
        titles={"ja": "川崎駅前", "en": "Kawasaki Sta.", "ja-Hrkt": "かわさきえきまえ"},
        poles=[RINKO_POLE_1, RINKO_POLE_2],
    )

# 取得元毎の静的データ
TOEI_BUNDLE = StaticBundle(source=Source(id="odpt_json"), operators=[TOEI], stations={TOEI.id: [TOEI_STATION]})
RINKO_BUNDLE = StaticBundle(source=Source(id="odpt_gtfs"), operators=[RINKO], stations={RINKO.id: [RINKO_STATION]})