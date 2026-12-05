"""Content brief fixtures."""

from __future__ import annotations

from typing import Any


def brief_payload(**overrides: Any) -> dict[str, Any]:
    """Return a valid content brief payload."""
    payload: dict[str, Any] = {
        "target_keyword": "пластиковые окна",
        "secondary_keywords": ["окна пвх", "пластиковые окна цена"],
        "long_tail_keywords": ["пластиковые окна под ключ"],
        "search_intent": "commercial",
        "search_intent_reason": "Пользователь выбирает подрядчика и сравнивает цены.",
        "page_type": "service",
        "url_slug": "/uslugi/plastikovye-okna",
        "meta_title": "Пластиковые окна под ключ: цены и монтаж",
        "meta_description": "Установка пластиковых окон под ключ: замер, монтаж и гарантия.",
        "h1": "Пластиковые окна под ключ",
        "outline": [
            {
                "h2": "Этапы монтажа",
                "h3": ["Замер", "Установка"],
                "key_points": ["Сроки", "Гарантия"],
                "keywords_to_use": ["монтаж пластиковых окон"],
                "word_count": 400,
            }
        ],
        "total_word_count": 1800,
        "total_word_count_reason": "Средняя длина страниц топа — 1700–2000 слов.",
        "entities_and_topics": ["ПВХ", "стеклопакет"],
        "faq": [{"question": "Сколько стоит монтаж?", "answer_hint": "Указать диапазон цен."}],
        "competitor_analysis": [
            {
                "domain": "site1.ru",
                "position": 1,
                "covers": "Цены и кейсы",
                "weaknesses": "Нет калькулятора",
                "improvement": "Добавить калькулятор",
            }
        ],
        "differentiation": ["Показать калькулятор и сроки"],
        "internal_links": [{"anchor": "остекление балконов", "target_hint": "/uslugi/balkony"}],
        "media_and_elements": ["Таблица цен", "Калькулятор"],
        "eeat_signals": ["Сертификаты монтажников"],
        "schema_markup": ["Service", "FAQPage"],
        "checklist": ["Проверить title", "Добавить FAQ"],
    }
    payload.update(overrides)
    return payload
