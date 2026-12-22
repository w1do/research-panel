# Модули провайдеров

Модуль — подключаемый внешний сервис с манифестом: роли в пайплайне (`capabilities`), приоритет фолбэка, схема настроек и состояние. Реализация: `backend/research_panel/modules/manifest.py` (манифесты, `Capability`, `SettingType`), `modules/service.py` (`ModuleService`), `providers/registry.py` (сборка `ProviderSet` и маршруты), `services/service_config.py` (действующие значения и дефолты из манифестов). API — `api/modules.py`, `schemas/modules.py`; MCP — `mcp-server/research_panel_mcp/tools/modules.py`.

## Манифест

`ModuleManifest` (`modules/manifest.py`):

- `id` — `ServiceName`: `serpapi`, `keysso`, `semrush`, `llm`;
- `name`, `description` — для интерфейса и MCP;
- `capabilities` — роли в ресерче: `serp` (выдача), `demand` (спрос), `keywords` (ключи доменов), `competitors` (конкуренты), `related` (похожие запросы), `questions` (вопросы), `llm` (генерация текста), `insights` (углублённые данные SemRush v4);
- `priority` — меньше значит выше в порядке фолбэка; сортировка `manifests_for_capability` по `(priority, id)`; `llm` использует `priority` 10;
- `settings` — кортеж `SettingField(key, label, type, default, required, hint, options, write_only)`.

Типы `SettingType`: `secret` (write-only секрет), `url` (абсолютный URL), `text`, `select` (со `options`), `number`, `boolean`. Секреты возвращаются только масками (`mask_secret`, для прокси — `mask_proxy_url` в `core/security.py`). Значения по умолчанию `base_url` и `model` живут в манифестах; `ServiceConfigService` подставляет их, если в БД значение не задано.

Хранилище `service_settings` поддерживает ключи `api_key` (шифруется в `api_key_encrypted`), `base_url`, `model` (только `llm`), `proxy_url` (шифруется в `extra`), `enabled`, а также любые поля манифеста: секреты пишутся в `extra["<key>_encrypted"]` (шифрование `SecretCipher`), `select`, `boolean`, `number` и `text` — в `extra[key]`. `null` в `PATCH` сбрасывает значение: секрет очищается, `select` возвращается к `default` манифеста; неизвестный ключ, значение вне `options` или неверный тип дают `422 validation_failed` и не меняют настройки. Для SemRush: `api_key_v4` → `extra.api_key_v4_encrypted`, `api_version` (`auto`/`v4`/`v3`, по умолчанию `auto`) → `extra.api_version`. `ServiceConfig` учитывает версию: в `auto` настроен v4 при заданном ключе v4, иначе v3 при ключе v3; в `v4`/`v3` нужен ключ соответствующей версии.

## Модули

| id | Название | priority | capabilities | base_url по умолчанию | Настройки |
|---|---|---|---|---|---|
| `serpapi` | SerpAPI | 30 | `serp`, `demand`, `related`, `questions` | `https://serpapi.com` | `api_key` (secret, обязателен), `base_url` (url), `proxy_url` (secret) |
| `keysso` | Keys.so | 20 | `demand`, `keywords`, `competitors`, `related`, `questions` | `https://api.keys.so` | `api_key` (secret, обязателен), `base_url` (url), `proxy_url` (secret) |
| `semrush` | SemRush | 10 | `demand`, `keywords`, `competitors`, `related`, `questions`, `insights` | `https://api.semrush.com` | `api_key` (secret, необязателен, ключ v3, устарел), `api_key_v4` (secret, необязателен, ключ v4), `api_version` (select `auto`/`v4`/`v3`, по умолчанию `auto`), `base_url` (url), `proxy_url` (secret) |
| `llm` | LLM (OpenCode Go) | 10 | `llm` | `https://opencode.ai/inference/go/openai/v1` | `api_key` (secret, обязателен), `base_url` (url), `model` (text, по умолчанию `deepseek-v4.1-flash`), `proxy_url` (secret) |

Прокси для входа в SemRush используется для обхода географической блокировки; API v4, маппинг v3/v4 и проверка ключей описаны в [providers.md](providers.md).

### Capability-маршруты

`ProviderSet.for_capability(capability)` возвращает включённые и настроенные модули в порядке `priority`, затем `id`. Фактические маршруты по манифестам:

| Capability | Порядок модулей | Где используется |
|---|---|---|
| `serp` | `serpapi` | `_stage_serp` (`services/research.py`) |
| `demand` | `semrush` → `keysso` → `serpapi` | `_stage_demand`: SemRush — спрос и вопросы, Keys.so — спрос, дашборд, похожие; выключенный SemRush заменяется вопросами из похожих Keys.so |
| `keywords` | `semrush` → `keysso` | авто-ключи конкурентов в автопоиске (`_run_keywords`) и ключи доменов в `_stage_competitors` |
| `competitors` | `semrush` → `keysso` | `_stage_competitors`, сбор доменов в автопоиске |
| `related` / `questions` | `semrush` → `keysso` → `serpapi` | спрос, вопросы, похожие запросы |
| `llm` | `llm` | рекомендации (`services/recommendation.py`) и брифы (`services/brief.py`) через `build_llm_provider` |
| `insights` | `semrush` | данные возможностей SemRush v4 (обзоры домена, бэклинки, разрывы, страницы, ключи URL, изменения позиций). Доступна только при включённом и настроенном SemRush с ключом v4 и версии не `v3`; иначе сервис отвечает `module_not_available` |

Если модуль выключен или не настроен, он не попадает в маршрут; при выключенном SemRush прогон продолжается на Keys.so и SerpAPI и сохраняет статус не хуже `partial` ([providers.md](providers.md#отказ-источника-и-деградация)).

## Состояния

`ModuleRead.state` (`schemas/modules.py`):

| state | Условие |
|---|---|
| `paused` | Активна пауза (cooldown провайдера) или модуль выключен (`enabled=false`). Действующая пауза отражена в `cooldown_until`. |
| `unconfigured` | Модуль включён, но нет ключа: `configured=false`. |
| `error` | Включён и настроен, последняя проверка `last_check.status != "ok"`. |
| `ok` | Включён, настроен, активной паузы нет и последняя проверка успешна (или её не было). |

Поля ответа модуля: `id`, `name`, `description`, `capabilities`, `priority`, `enabled`, `configured`, `state`, `settings`, `last_check`, `cooldown_until`. В `settings` каждый элемент: `key`, `label`, `type`, `value` (для несекретных), `masked` (только для секретов), `default`, `required`, `hint`, `options`.

Cooldown (`providers/breaker.py`): после фатальной ошибки провайдер ставится на паузу; снимается успешной проверкой `test_module`/`test_service_connection` или обновлением настроек модуля. `rate_limit`, `unavailable` и таймауты паузу не включают. Для SemRush cooldown общий для v3 и v4 по источнику `semrush`: `auth`/`quota` — 6 часов, `spend_limit` — до начала следующего месяца UTC; активная пауза видна в `cooldown_until` и `state="paused"`, а SemRush-инсайты отвечают `provider_error` с `details.code="cooldown"`.

## Выключение модуля

Выключение (`enabled=false` через `PATCH /api/modules/{id}`, MCP `update_module`, UI `/modules` или старый `update_service_settings`) действует без перезапуска:

- `ConfiguredProviderFactory` не создаёт адаптер выключенного модуля; проверка `configured` учитывает `enabled`;
- в прогоне выключенный модуль не вызывается, таймаут не ждётся, cooldown не читается и не пишется; источник получает статус `disabled` (`duration_ms = null`), `_run_status` не считает это ошибкой, а `degradation.py` помечает потерю метрик как деградацию (`degraded: true`) без ошибки прогона;
- `ensure_sources_configured` требует хотя бы один включённый и настроенный источник из `serpapi`, `keysso`, `semrush`; иначе `422 sources_not_configured`;
- автопоиск `mode=combined` идёт по оставшимся включённым источникам, выключенный получает `disabled`; `mode=semrush` при выключенном или ненастроенном SemRush отклоняется `422 module_not_available` (`details.module = "semrush"`);
- стадия авто-ключей пропускает выключенный модуль и идёт по следующему в capability `keywords`; если активных модулей нет, статус `disabled`/`skipped`;
- форма настроек в `/modules` показывается только у включённого модуля; проверка `test_module` работает и для выключенного.

## REST API

Все эндпоинты требуют авторизации администратора. Секреты только на запись. Ошибки: неизвестный модуль — `404 not_found`, нарушение схемы — `422 validation_failed`.

| Метод и путь | Назначение |
|---|---|
| `GET /api/modules` | `{"items": [ModuleRead, ...]}` в порядке манифестов |
| `GET /api/modules/{module_id}` | Один модуль |
| `PATCH /api/modules/{module_id}` | Частично: `enabled` и/или `settings` |
| `POST /api/modules/{module_id}/test` | Проверка подключения с сохранёнными настройками; всегда `200`, итог в теле |

`PATCH` принимает тело `ModuleUpdate`: `enabled` (`true`/`false`, `null` недопустим), `settings` — объект с ключами настроек модуля. `null` в `settings` сбрасывает значение: `api_key` — очищает ключ (`clear_api_key`), `api_key_v4` — очищает ключ v4, `api_version` — возвращает `auto`, `proxy_url` — удаляет прокси, `base_url` и `model` — возвращают значение по умолчанию из манифеста. Маски секретов возвращаются в `masked`, значения — в `value` только для несекретных полей. Ответ — сохранённый модуль с масками.

Пример:

```http
PATCH /api/modules/llm
Content-Type: application/json
Authorization: Bearer <token>

{
  "enabled": true,
  "settings": {
    "api_key": "sk-live-0123456789",
    "model": "deepseek-v4.1-flash",
    "proxy_url": null
  }
}
```

Ответ (сокращённо):

```json
{
  "id": "llm",
  "name": "LLM (OpenCode Go)",
  "capabilities": ["llm"],
  "priority": 10,
  "enabled": true,
  "configured": true,
  "state": "ok",
  "settings": [
    {"key": "api_key", "label": "API-ключ", "type": "secret", "value": null, "masked": "sk-…6789", "default": null, "required": true, "hint": "Ключ OpenCode Go для доступа к LLM", "options": []},
    {"key": "base_url", "label": "Базовый URL", "type": "url", "value": "https://opencode.ai/inference/go/openai/v1", "masked": null, "default": "https://opencode.ai/inference/go/openai/v1", "required": false, "hint": "Адрес OpenAI-совместимого API без завершающего слэша", "options": []},
    {"key": "model", "label": "Модель", "type": "text", "value": "deepseek-v4.1-flash", "masked": null, "default": "deepseek-v4.1-flash", "required": false, "hint": "Идентификатор модели из /api/settings/services/llm/models", "options": []},
    {"key": "proxy_url", "label": "Прокси", "type": "secret", "value": null, "masked": null, "default": null, "required": false, "hint": "Прокси для запросов к LLM", "options": []}
  ],
  "last_check": null,
  "cooldown_until": null
}
```

Проверка:

```http
POST /api/modules/serpapi/test
Authorization: Bearer <token>
```

```json
{"status": "ok", "message": "Ключ принят", "latency_ms": 420}
```

`status` — `ok`, `warning` (например, ключ не задан — `not_configured`) или `error`; результат сохраняется в `last_check`, обновление и проверка пишутся в `audit_log` действиями `settings.service.update` и `settings.service.test`.

## MCP

Инструменты (`tools/modules.py`), изменения от `actor=mcp`:

- `list_modules()` — `{"items": [...]}`, тот же контракт, что `GET /api/modules`.
- `get_module(module_id | id)` — один модуль; нет модуля — `not_found`.
- `update_module(module_id | id, enabled=None, settings=None)` — включение и настройки по схеме; неизвестный ключ или неверный тип — `validation_failed`; ответ — модуль с масками.
- `test_module(module_id | id)` — `{"status", "message", "latency_ms"}`, работает и для выключенного модуля.

Старые MCP-инструменты `list_service_settings`, `get_service_settings`, `update_service_settings`, `test_service_connection` и REST `/api/settings/services/*` сохранены для совместимости и работают через `SettingsService`/`ServiceConfigService` с теми же манифестами.

## Добавление нового модуля

1. Добавить значение в `ServiceName` (`models/enums.py`), если модуль новый; для новой роли — значение в `Capability` (`modules/manifest.py`).
2. Описать манифест в `modules/manifest.py`: `id`, `name`, `description`, `capabilities`, `priority`, кортеж `SettingField`; добавить в `MANIFESTS` (и при необходимости `DEFAULT_BASE_URLS` в `services/service_config.py` собирается автоматически из манифестов). Форма `/modules` и API/MCP подхватят схему из манифеста.
3. Реализовать адаптер в `providers/<name>.py` по протоколу из `providers/base.py`; добавить сборку в `providers/registry.py`: `build_check_provider`, ветку в `ConfiguredProviderFactory.build`, поле в `ProviderSet` и `ProviderSet.provider`, при `llm` — `build_llm_provider`. HTTP-вызовы делать через `HttpTransport`, чтобы работали кэш, повторы, расходы, маскирование секретов.
4. Если появилась новая capability — добавить её в `Capability`, проставить в манифестах и использовать `providers.for_capability(capability)` в стадии (`services/research.py` или сервисе). Для существующих ролей маршрут подхватится по `priority`.
5. Для новых полей настроек манифеста достаточно объявить поле типа `secret`/`select`/`boolean`/`number`/`text`: `ModuleService._apply_setting` и `SettingsService.update_service` сохраняют их в `extra`; схема `service_settings` не меняется. Для новых данных — миграция Alembic (примеры — `0009_provider_modules`, `0010_semrush_v4`) и запись в `ARCHITECTURE.md`.
6. Покрыть тестами (`backend/tests/test_modules.py`, `mcp-server/tests/test_modules.py`): схема манифеста, маршрут и фолбэк, выключенный модуль, API/MCP-контракт, маскирование секретов. Обновить [docs/providers.md](providers.md), [docs/mcp.md](mcp.md), `MAP.md`.

## Что заменено

- Вместо вкладок сервисов на `/settings` появился раздел «Модули» (`/modules`): список модулей, состояния, переключатель, форма настроек из манифеста (секретные поля только на запись, «Сохранить», «Проверить»). Для SemRush форма показывает `api_key`, `api_key_v4` (маска и «Очистить»), `api_version` (`auto — авто`, `v4`, `v3 (устарел)`), `base_url`, `proxy_url`; «Проверить» выводит результат `last_check`. Старые адреса `/settings?tab=serpapi|keysso|semrush|llm` перенаправляются на `/modules?tab=...`.
- На странице «Настройки» остались прикладные параметры: хранение истории, настройки автопоиска конкурентов, расходы провайдеров и ссылка на «Модули».
- Старые REST-эндпоинты и MCP-инструменты настроек сервисов оставлены без изменения контракта.
- Миграция `0009_provider_modules` добавляет `competitor_discoveries.mode` (`combined` по умолчанию); `service_settings` не менялась.
- Миграция `0010_semrush_v4` добавляет таблицы `keyword_metrics`, `domain_metrics_monthly`, `domain_backlinks`, `semrush_insights` с уникальными ключами и индексами, обратима downgrade; существующие таблицы не меняются. Настройки `api_key_v4`/`api_version` хранятся в `service_settings.extra` без миграции.
