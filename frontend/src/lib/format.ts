export type DeltaTone = "positive" | "negative" | "neutral";

const deltaFormatter = new Intl.NumberFormat("ru-RU", {
  maximumFractionDigits: 1,
  signDisplay: "never",
});

export function formatDelta(value: number): string {
  if (!Number.isFinite(value) || value === 0) return "0";
  const sign = value > 0 ? "+" : "−";
  return `${sign}${deltaFormatter.format(Math.abs(value))}`;
}

/**
 * Тон дельты. Для позиций меньшее значение лучше, поэтому передавайте lowerIsBetter.
 */
export function deltaTone(delta: number, lowerIsBetter = false): DeltaTone {
  if (!Number.isFinite(delta) || delta === 0) return "neutral";
  const improved = lowerIsBetter ? delta < 0 : delta > 0;
  return improved ? "positive" : "negative";
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("ru-RU").format(value);
}

export function formatDateTime(value: string | null | undefined, timeZone?: string): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  try {
    return new Intl.DateTimeFormat("ru-RU", {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      ...(timeZone ? { timeZone } : {}),
    }).format(date);
  } catch {
    return new Intl.DateTimeFormat("ru-RU", {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  }
}

export function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" }).format(date);
}

export function pluralRu(count: number, forms: [string, string, string]): string {
  const mod100 = Math.abs(count) % 100;
  const mod10 = mod100 % 10;
  if (mod100 > 10 && mod100 < 20) return forms[2];
  if (mod10 === 1) return forms[0];
  if (mod10 >= 2 && mod10 <= 4) return forms[1];
  return forms[2];
}

/**
 * "deepseek-v4.1-flash" → "DeepSeek V4.1 Flash".
 */
const MODEL_BRANDS: Record<string, string> = {
  deepseek: "DeepSeek",
  opencode: "OpenCode",
  openai: "OpenAI",
  gpt: "GPT",
  llm: "LLM",
};

export function formatModelName(model: string | null | undefined): string {
  if (!model) return "Модель не задана";
  return model
    .split(/[-_]+/)
    .filter(Boolean)
    .map((part) => {
      if (/^v?\d/i.test(part)) return part.toUpperCase();
      const brand = MODEL_BRANDS[part.toLocaleLowerCase("ru-RU")];
      if (brand) return brand;
      return part.charAt(0).toLocaleUpperCase("ru-RU") + part.slice(1);
    })
    .join(" ");
}

export function formatPercent(value: number): string {
  return `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format(value)}%`;
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—";
  if (ms < 1000) return `${Math.round(ms)} мс`;
  const seconds = ms / 1000;
  return `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format(seconds)} с`;
}

export function formatParamValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.map((item) => String(item)).join(", ");
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return "—";
    }
  }
  return String(value);
}
