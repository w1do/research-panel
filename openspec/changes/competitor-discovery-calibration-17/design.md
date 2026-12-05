# Design: калибровка автоподбора конкурентов (#17)

Статус: **реализовано.** Фактические значения констант: `MIN_POSITIVES=3`, `MIN_NEGATIVES=3`, `BLEND_SAMPLES=10`, `MIN_WEIGHT=0.01`, `THRESHOLD_MIN=0.3`, `THRESHOLD_MAX=0.8`, `MAX_PENALTY=0.3`, `EPSILON=1e-9`.

## 1. Сбор истории

Функция `_history(candidates, manual_domains)` в `competitor_discovery_service.py`:

- положительные: кандидаты `accepted`, а также домены вручную добавленных конкурентов (`CompetitorSource.MANUAL`);
- отрицательные: кандидаты `rejected`;
- `pending` и `auto_added` в историю не входят.

## 2. Компоненты сигнала

`signal_components(signals)` в `competitor_calibration.py` приводит сигналы к `[0, 1]`:

| компонент | источник в `signals` | нормировка |
|---|---|---|
| `serp_frequency` | `serp_frequency` | как есть, с обрезкой |
| `theme` | `theme` | `/ 50` |
| `common_keywords` | `common_keywords` | `/ 20` |
| `position` | `avg_position` | `1 − (pos − 1) / 9` |

Отсутствующие компоненты пропускаются; баллы перенормируются по доступным весам (`weighted_score`).

## 3. Веса

Для `calibrate(history, global_threshold, enabled)`:

- `n_pos`, `n_neg` — число примеров. Если `enabled = false` или `n_pos < 3` или `n_neg < 3`, возвращаются веса по умолчанию и `active = false`.
- По каждому компоненту: `raw = max(mean(pos) − mean(neg), MIN_WEIGHT)`. Если нет значений одной из сторон, компонент берёт вес по умолчанию.
- `raw` нормируются на сумму, затем смешиваются:
  `w = round((1 − α) · w_default + α · w_norm, 6)`, `α = n / (n + 10)`, `n = n_pos + n_neg`.

Значения: `DEFAULT_WEIGHTS = {serp_frequency: 0.45, theme: 0.25, common_keywords: 0.15, position: 0.15}`, `MIN_WEIGHT = 0.01`, `EPSILON = 1e-9` (subject to implementation report).

## 4. Порог

- Если есть медианы баллов обеих сторон: `threshold = clamp((median(pos) + median(neg)) / 2, 0.3, 0.8)`.
- Иначе — глобальный порог `competitor_autoadd_threshold` (`app_settings`, по умолчанию `0.5`).

Границы `THRESHOLD_MIN = 0.3`, `THRESHOLD_MAX = 0.8` (subject to implementation report).

## 5. Штраф за сходство

`similarity_penalty(signals, history)`:

- центроиды принятых и отклонённых считаются по общим компонентам;
- если кандидат ближе к отклонённым (`distance_neg < distance_pos`), `closeness = (d_pos − d_neg) / (d_pos + d_neg + ε)`, `penalty = MAX_PENALTY · clamp(closeness)`, множитель `1 − penalty`;
- `MAX_PENALTY = 0.3`, то есть множитель не ниже `0.7` (subject to implementation report).

В `reason` добавляется «Похож на отклонённых: штраф N%.». Штраф применяется только при `active = true`.

## 6. Пересчёт

`CompetitorDiscoveryService.recalibrate(project_id, actor)`:

1. Берёт последний запуск проекта; если его нет — `NotFound`.
2. Считает калибровку по всей истории проекта и `rescore` для кандидатов со статусом `pending` этого запуска.
3. Пишет `discovery.calibration = calibration.payload()` и запись аудита `competitor.recalibrate` (`entity = project`, `payload = {discovery_id, candidates}`).
4. Провайдеры не вызываются; автодобавление не выполняется.

Эндпоинт: `POST /api/projects/{id}/competitor-discovery/recalibrate` (ответ — `CompetitorDiscoveryDetail`). MCP: `recalibrate_competitor_discovery(project_id)`.

## 7. Opt-out

`project.extra_features["competitor_calibration"] is False` отключает калибровку: `enabled = false`, применяются веса и порог по умолчанию. Значение по умолчанию (поле отсутствует) — калибровка включена.

## 8. Хранение

Миграция `0007_discovery_calibration` (`backend/alembic/versions/0007_discovery_calibration.py`) добавляет `competitor_discoveries.calibration` (JSONB, nullable). Старые записи — `null`, в API это `calibration: null`.

Поля `CompetitorCalibrationRead`: `weights`, `threshold`, `n_pos`, `n_neg`, `active`.

## 9. UI

На странице «Конкуренты» (`frontend/src/components/competitors/competitor-discovery.tsx`):

- строка «Калибровка: порог X, по N принятым / M отклонённым» (при `active = false` — пояснение, что примеров недостаточно);
- кнопка «Пересчитать» вызывает эндпоинт `recalibrate` и обновляет список кандидатов.

## 10. Открытые вопросы

- Влияние на w1do.ru не измерено; требуется проверка на живых данных (nvidia.com, sostav.ru, t-j.ru).
- Порог эвристики «портал» (`design.md:91` в #13) не калибруется этим изменением.
