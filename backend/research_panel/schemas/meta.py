"""Region catalogue contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class GoogleRegionRead(BaseModel):
    """Параметры Google для региона."""

    model_config = ConfigDict(from_attributes=True)

    location: str = Field(
        description="Каноническое название локации для параметра `location` SerpAPI.",
        examples=["Moscow,Russia"],
    )
    gl: str = Field(
        description="Двухбуквенный код страны для параметра `gl` Google.",
        examples=["ru"],
    )
    hl: str = Field(
        description="Код языка интерфейса выдачи для параметра `hl` Google.",
        examples=["ru"],
    )
    google_domain: str = Field(
        description="Домен Google, по которому снимается выдача.",
        examples=["google.ru"],
    )


class YandexRegionRead(BaseModel):
    """Параметры Яндекса для региона."""

    model_config = ConfigDict(from_attributes=True)

    lr: int = Field(
        description="Числовой идентификатор региона Яндекса для параметра `lr`.",
        examples=[213],
    )
    yandex_domain: str = Field(
        description="Домен Яндекса, по которому снимается выдача.",
        examples=["yandex.ru"],
    )
    lang: str = Field(
        description="Код языка поиска для параметра `lang` Яндекса.",
        examples=["ru"],
    )


class RegionRead(BaseModel):
    """Запись справочника регионов: код, подписи и параметры поиска."""

    model_config = ConfigDict(from_attributes=True)

    code: str = Field(
        description="Код региона; он же код базы Keys.so.",
        examples=["msk"],
    )
    label: str = Field(
        description="Человекочитаемое название региона.",
        examples=["Москва"],
    )
    country: str = Field(
        description="Двухбуквенный код страны региона.",
        examples=["RU"],
    )
    keysso_base: str = Field(
        description="Региональная база Keys.so для этого региона.",
        examples=["msk"],
    )
    semrush_database: str = Field(
        description="Региональная база Semrush для этого региона.",
        examples=["ru"],
    )
    google: GoogleRegionRead = Field(description="Параметры съёма выдачи Google.")
    yandex: YandexRegionRead = Field(description="Параметры съёма выдачи Яндекса.")
