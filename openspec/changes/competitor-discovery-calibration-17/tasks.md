# Tasks

## 1. Бэкенд

- [x] 1.1 Миграция `0007_discovery_calibration`: поле `competitor_discoveries.calibration` (JSONB, nullable), обратима; тест миграции добавлен. Backfill не выполняется: старые записи возвращают `calibration: null`.
- [x] 1.2 Модуль `services/competitor_calibration.py`: компоненты, веса, порог, штраф, `rescore`. Константы: `MIN_POSITIVES=3`, `MIN_NEGATIVES=3`, `BLEND_SAMPLES=10`, `MIN_WEIGHT=0.01`, `THRESHOLD_MIN=0.3`, `THRESHOLD_MAX=0.8`, `MAX_PENALTY=0.3` (множитель ≥ 0.7), `EPSILON=1e-9`.
- [x] 1.3 Схема `CompetitorCalibrationRead` и поле `calibration` в `CompetitorDiscoveryRead`.
- [x] 1.4 Сервис: `_history`, `_calibration`, метод `recalibrate` с аудитом `competitor.recalibrate`. Положительные: `accepted`, `auto_added` и кандидаты с доменом ручного конкурента; отрицательные: `rejected`.
- [x] 1.5 Opt-out `project.extra_features["competitor_calibration"] is False`: покрыт тестом.
- [x] 1.6 Применение калибровки при запуске и пересчёте: порог — середина медиан баллов принятых и отклонённых, зажата в `[0.3, 0.8]`, без медиан — глобальный порог; штраф `factor = 1 − 0.3·closeness`, `closeness = (d_pos − d_neg)/(d_pos + d_neg + EPSILON)`, в `reason` — «Похож на отклонённых: штраф N%.». При rescore прежний текст штрафа удаляется регулярным выражением, повторные пересчёты не суммируются.

## 2. API

- [x] 2.1 Эндпоинт `POST /api/projects/{project_id}/competitor-discovery/recalibrate` (`api/projects.py`); ответ `CompetitorDiscoveryDetail`; 404 при отсутствии запуска.
- [x] 2.2 Эндпоинт не вызывает провайдеров и не добавляет конкурентов; действие пишется в аудит. Покрыто тестом.

## 3. MCP

- [x] 3.1 Инструмент `recalibrate_competitor_discovery(project_id)` в `mcp-server/research_panel_mcp/tools/discovery.py`.
- [x] 3.2 Описание инструмента в `docs/mcp.md` (раздел «Автопоиск конкурентов»).

## 4. Фронтенд

- [x] 4.1 Строка «Калибровка: порог N%, по X принятым / Y отклонённым» или «Калибровка: мало данных».
- [x] 4.2 Кнопка «Пересчитать» и обновление списка кандидатов. Покрыто vitest-тестом.

## 5. Тесты

- [x] 5.1 Юнит-тесты `competitor_calibration.py`: веса при 3/3 и ниже порога, порог в границах `[0.3, 0.8]`, штраф в пределах `MAX_PENALTY`.
- [x] 5.2 Сервис: `recalibrate` не вызывает провайдеров, не меняет `accepted`/`manual`, пишет аудит.
- [x] 5.3 API: 404 без запуска, отключение через `extra_features`.

## 6. Документация и отчёт

- [x] 6.1 `docs/operations.md`: подраздел «Калибровка по истории проекта».
- [ ] 6.2 Эффект на w1do.ru (nvidia.com, sostav.ru, t-j.ru) не измерен: требуется проверка на живых данных после реального запуска поиска и пересчёта.
