export type LlmErrorAction = "settings" | "retry" | "none";

export interface LlmErrorInfo {
  title: string;
  description: string;
  action: LlmErrorAction;
  showRaw?: boolean;
}

const SETTINGS_CODES = new Set([
  "llm_not_configured",
  "not_configured",
  "model_not_found",
  "auth_failed",
  "forbidden",
  "quota_exceeded",
]);

const RETRY_CODES = new Set(["unavailable", "timeout", "invalid_response"]);

export function describeLlmError(
  code: string | null | undefined,
  message?: string | null,
): LlmErrorInfo {
  if (code && SETTINGS_CODES.has(code)) {
    const descriptions: Record<string, string> = {
      llm_not_configured: "Добавьте ключ LLM и выберите модель — без этого бриф не сгенерировать.",
      not_configured: "Добавьте ключ LLM и выберите модель в настройках.",
      model_not_found: "Выбранной модели нет у провайдера. Выберите другую модель в настройках LLM.",
      auth_failed: "Провайдер отклонил ключ. Проверьте ключ LLM в настройках.",
      forbidden: "Провайдер запретил доступ к модели. Проверьте тариф и ключ.",
      quota_exceeded: "Закончилась квота провайдера. Проверьте лимиты и тариф.",
    };
    return {
      title:
        code === "model_not_found"
          ? "Модель недоступна"
          : code === "quota_exceeded"
            ? "Закончилась квота LLM"
            : code === "auth_failed" || code === "forbidden"
              ? "LLM отклонила доступ"
              : "LLM не настроена",
      description: descriptions[code] ?? "Проверьте настройки LLM.",
      action: "settings",
    };
  }

  if (code && RETRY_CODES.has(code)) {
    return {
      title:
        code === "invalid_response"
          ? "Модель вернула некорректный ответ"
          : "LLM временно недоступна",
      description:
        code === "invalid_response"
          ? "Ответ не прошёл проверку структуры. Можно повторить генерацию — ошибка сохранена."
          : "Провайдер не ответил или превысил таймаут. Попробуйте ещё раз.",
      action: "retry",
      showRaw: code === "invalid_response",
    };
  }

  if (code === "snapshot_not_found") {
    return {
      title: "Снимок недоступен",
      description: "Снимок прогона удалён политикой хранения или ещё не готов.",
      action: "none",
    };
  }

  if (code === "validation_failed") {
    return {
      title: "Некорректные данные",
      description: message || "Проверьте параметры и попробуйте снова.",
      action: "none",
    };
  }

  return {
    title: "Не удалось получить результат",
    description: message || "Попробуйте повторить генерацию.",
    action: "retry",
    showRaw: false,
  };
}
