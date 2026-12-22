import { Eye, EyeOff, Loader2, Save, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useUpdateModule } from "@/api/hooks/use-modules";
import type { Module, ModuleSetting } from "@/api/types";
import { getErrorMessage } from "@/lib/errors";

type FieldValue = string | boolean;

function buildDefaults(module: Module): Record<string, FieldValue> {
  return Object.fromEntries(
    module.settings.map((field) => {
      if (field.type === "secret") return [field.key, ""];
      if (field.type === "boolean") {
        return [field.key, Boolean(field.value ?? field.default ?? false)];
      }
      if (field.type === "select") {
        return [field.key, field.value == null ? defaultText(field) ?? "" : String(field.value)];
      }
      return [field.key, field.value == null ? "" : String(field.value)];
    }),
  );
}

function defaultText(field: ModuleSetting): string | undefined {
  if (field.default == null || field.default === "") return undefined;
  return String(field.default);
}

function originalText(field: ModuleSetting): string {
  return field.value == null ? "" : String(field.value);
}

function optionLabel(field: ModuleSetting, option: string): string {
  if (field.key === "api_version") {
    if (option === "auto") return "auto — авто";
    if (option === "v3") return "v3 (устарел)";
    return option;
  }
  return option;
}

export function ModuleSettingsForm({ module }: { module: Module }) {
  const updateModule = useUpdateModule();
  const [values, setValues] = useState<Record<string, FieldValue>>(() => buildDefaults(module));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [visibleSecrets, setVisibleSecrets] = useState<Record<string, boolean>>({});

  const setValue = (fieldKey: string, value: FieldValue) => {
    setValues((current) => ({ ...current, [fieldKey]: value }));
    if (errors[fieldKey]) {
      setErrors((current) =>
        Object.fromEntries(Object.entries(current).filter(([key]) => key !== fieldKey)),
      );
    }
  };

  const handleClearSecret = async (field: ModuleSetting) => {
    try {
      const updated = await updateModule.mutateAsync({
        id: module.id,
        payload: { settings: { [field.key]: null } },
      });
      setValues(buildDefaults(updated));
      toast.success(`${field.label} очищен`, { description: module.name });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const settings: Record<string, unknown> = {};
    const nextErrors: Record<string, string> = {};

    for (const field of module.settings) {
      const raw = values[field.key];

      if (field.type === "boolean") {
        const current = Boolean(raw);
        if (current !== Boolean(field.value ?? field.default ?? false)) {
          settings[field.key] = current;
        }
        continue;
      }

      const text = String(raw ?? "").trim();

      if (field.type === "secret") {
        if (!text) continue;
        if (text.length > 1024) {
          nextErrors[field.key] = "Слишком длинное значение";
          continue;
        }
        settings[field.key] = text;
        continue;
      }

      if (field.type === "url") {
        if (text && !/^https?:\/\/\S+$/.test(text)) {
          nextErrors[field.key] = "Нужен абсолютный URL http(s)";
          continue;
        }
        if (text !== originalText(field)) settings[field.key] = text || null;
        continue;
      }

      if (field.type === "select") {
        if (field.required && !text) {
          nextErrors[field.key] = "Выберите значение";
          continue;
        }
        if (text && field.options.length > 0 && !field.options.includes(text)) {
          nextErrors[field.key] = "Недопустимое значение";
          continue;
        }
        if (text !== originalText(field)) settings[field.key] = text || null;
        continue;
      }

      if (field.type === "number") {
        if (!text) {
          if (field.value != null) settings[field.key] = null;
          continue;
        }
        const parsed = Number(text);
        if (!Number.isFinite(parsed)) {
          nextErrors[field.key] = "Введите число";
          continue;
        }
        const original = field.value == null ? null : Number(field.value);
        if (original === null || parsed !== original) settings[field.key] = parsed;
        continue;
      }

      if (field.type === "text") {
        if (text.length > 500) {
          nextErrors[field.key] = "Слишком длинное значение";
          continue;
        }
        if (text !== originalText(field)) settings[field.key] = text || null;
      }
    }

    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      return;
    }

    setErrors({});
    if (Object.keys(settings).length === 0) {
      toast.info("Нет изменений для сохранения");
      return;
    }

    try {
      const updated = await updateModule.mutateAsync({
        id: module.id,
        payload: { settings },
      });
      setValues(buildDefaults(updated));
      toast.success("Настройки модуля сохранены", { description: module.name });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const isBusy = updateModule.isPending;

  const fieldLabel = (field: ModuleSetting) => (
    <div className="flex items-center justify-between gap-2">
      <Label htmlFor={`module-${module.id}-${field.key}`}>
        {field.label}
        {field.required ? (
          <span className="text-warning" aria-hidden>
            {" "}
            *
          </span>
        ) : null}
      </Label>
      {field.type === "secret" && field.masked ? (
        <button
          type="button"
          onClick={() => void handleClearSecret(field)}
          disabled={isBusy}
          aria-label={`Очистить ${field.label}`}
          title={`Очистить ${field.label}`}
          className="tap-target inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[10px] text-subtle transition-colors hover:text-destructive disabled:opacity-50"
        >
          <Trash2 className="size-3.5" aria-hidden />
          Очистить
        </button>
      ) : null}
    </div>
  );

  const fieldHint = (field: ModuleSetting) =>
    field.hint ? (
      <p className="text-[11px] leading-relaxed text-muted-foreground">{field.hint}</p>
    ) : null;

  const fieldError = (field: ModuleSetting) =>
    errors[field.key] ? (
      <p id={`module-${module.id}-${field.key}-error`} className="text-xs text-destructive">
        {errors[field.key]}
      </p>
    ) : null;

  const renderField = (field: ModuleSetting) => {
    const id = `module-${module.id}-${field.key}`;
    const raw = values[field.key];

    if (field.type === "boolean") {
      return (
        <div
          key={field.key}
          className="flex items-center justify-between gap-4 rounded-xl border border-border bg-surface-2 px-4 py-3 sm:col-span-2"
        >
          <div className="min-w-0 space-y-1">
            <Label htmlFor={id} className="text-foreground">
              {field.label}
            </Label>
            {fieldHint(field)}
          </div>
          <Switch
            id={id}
            checked={Boolean(raw)}
            onCheckedChange={(checked) => setValue(field.key, checked)}
            disabled={isBusy}
            aria-label={field.label}
          />
        </div>
      );
    }

    if (field.type === "select") {
      return (
        <div key={field.key} className="space-y-2">
          {fieldLabel(field)}
          <Select
            value={raw ? String(raw) : undefined}
            onValueChange={(value) => setValue(field.key, value)}
            disabled={isBusy}
          >
            <SelectTrigger id={id} aria-label={field.label}>
              <SelectValue placeholder={defaultText(field) ?? "Выберите значение"} />
            </SelectTrigger>
            <SelectContent>
              {field.options.map((option) => (
                <SelectItem key={option} value={option}>
                  {optionLabel(field, option)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {fieldHint(field)}
          {fieldError(field)}
        </div>
      );
    }

    if (field.type === "secret") {
      const visible = Boolean(visibleSecrets[field.key]);
      return (
        <div key={field.key} className="space-y-2">
          {fieldLabel(field)}
          <div className="relative">
            <Input
              id={id}
              aria-label={field.label}
              type={visible ? "text" : "password"}
              autoComplete="off"
              value={String(raw ?? "")}
              onChange={(event) => setValue(field.key, event.target.value)}
              placeholder={field.masked ?? "Не задан"}
              disabled={isBusy}
              aria-invalid={Boolean(errors[field.key])}
              aria-describedby={errors[field.key] ? `${id}-error` : undefined}
              className="pr-10 font-mono text-xs"
            />
            <button
              type="button"
              onClick={() =>
                setVisibleSecrets((current) => ({ ...current, [field.key]: !visible }))
              }
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-subtle transition-colors hover:text-foreground"
              aria-label={visible ? `Скрыть ${field.label}` : `Показать ${field.label}`}
            >
              {visible ? (
                <EyeOff className="size-3.5" aria-hidden />
              ) : (
                <Eye className="size-3.5" aria-hidden />
              )}
            </button>
          </div>
          {field.masked ? (
            <p className="text-[11px] text-muted-foreground">
              Сохранённое значение: <span className="font-mono">{field.masked}</span>
            </p>
          ) : null}
          {fieldHint(field)}
          {fieldError(field)}
        </div>
      );
    }

    return (
      <div key={field.key} className="space-y-2">
        {fieldLabel(field)}
        <Input
          id={id}
          aria-label={field.label}
          type={field.type === "number" ? "number" : "text"}
          value={String(raw ?? "")}
          onChange={(event) => setValue(field.key, event.target.value)}
          placeholder={defaultText(field)}
          disabled={isBusy}
          aria-invalid={Boolean(errors[field.key])}
          aria-describedby={errors[field.key] ? `${id}-error` : undefined}
          className={field.type === "url" ? "font-mono text-xs" : undefined}
        />
        {fieldHint(field)}
        {fieldError(field)}
      </div>
    );
  };

  return (
    <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">{module.settings.map(renderField)}</div>

      {module.settings.length === 0 ? (
        <p className="text-xs text-muted-foreground">У модуля нет настроек подключения.</p>
      ) : null}

      <div className="flex flex-col-reverse gap-2 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-[11px] text-subtle">
          Секреты хранятся зашифрованными и не возвращаются в открытом виде.
        </p>
        <Button type="submit" disabled={isBusy}>
          {updateModule.isPending ? <Loader2 className="animate-spin" /> : <Save />}
          Сохранить
        </Button>
      </div>
    </form>
  );
}
