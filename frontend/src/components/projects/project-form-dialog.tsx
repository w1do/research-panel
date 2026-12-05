import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, Plus, Trash2 } from "lucide-react";
import { useEffect } from "react";
import { Controller, useFieldArray, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { QueryManager } from "@/components/projects/query-manager";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { Textarea } from "@/components/ui/textarea";
import { useCreateProject, useUpdateProject } from "@/api/hooks/use-projects";
import { useRegions } from "@/api/hooks/use-regions";
import type { Project, ProjectUpdatePayload } from "@/api/types";
import { getApiError, getErrorMessage } from "@/lib/errors";
import { applyApiFieldErrors } from "@/lib/forms";
import { formatParamValue } from "@/lib/format";
import { parseQueries } from "@/lib/parse";
import { cn } from "@/lib/utils";

const projectFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Укажите название проекта")
    .max(200, "Не более 200 символов"),
  site_url: z.string().max(2048, "Не более 2048 символов"),
  description: z.string().max(2000, "Не более 2000 символов"),
  queriesText: z.string(),
  region: z.string().max(120, "Не более 120 символов"),
  city: z.string().max(120, "Не более 120 символов"),
  language: z.string().max(8, "Не более 8 символов"),
  serp_type: z.enum(["organic"]),
  search_engine: z.enum(["google", "yandex"]),
  device: z.enum(["desktop", "mobile"]),
  competitor_criteria: z.string().max(1000, "Не более 1000 символов"),
  extra_features: z
    .array(
      z.object({
        key: z.string().max(80, "Ключ слишком длинный"),
        value: z.string().max(300, "Значение слишком длинное"),
      }),
    )
    .max(20, "Не более 20 признаков"),
  monitoring_enabled: z.boolean(),
});

type ProjectFormValues = z.infer<typeof projectFormSchema>;

const NO_REGION = "__none__";

function extraFeatureValue(value: unknown): string {
  return typeof value === "string" ? value : formatParamValue(value);
}

function toDefaults(project: Project | null): ProjectFormValues {
  if (!project) {
    return {
      name: "",
      site_url: "",
      description: "",
      queriesText: "",
      region: "",
      city: "",
      language: "ru",
      serp_type: "organic",
      search_engine: "google",
      device: "desktop",
      competitor_criteria: "",
      extra_features: [],
      monitoring_enabled: false,
    };
  }

  return {
    name: project.name,
    site_url: project.site_url ?? "",
    description: project.description ?? "",
    queriesText: project.queries.map((query) => query.text).join("\n"),
    region: project.region ?? "",
    city: project.city ?? "",
    language: project.language,
    serp_type: "organic",
    search_engine: project.search_engine,
    device: project.device,
    competitor_criteria: project.competitor_criteria ?? "",
    extra_features: Object.entries(project.extra_features ?? {}).map(([key, value]) => ({
      key,
      value: extraFeatureValue(value),
    })),
    monitoring_enabled: project.monitoring_enabled,
  };
}

interface ProjectFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  project?: Project | null;
  onSaved?: (project: Project) => void;
}

export function ProjectFormDialog({
  open,
  onOpenChange,
  project = null,
  onSaved,
}: ProjectFormDialogProps) {
  const isEdit = project !== null;
  const createProject = useCreateProject();
  const updateProject = useUpdateProject(project?.id ?? 0);
  const regionsQuery = useRegions();
  const form = useForm<ProjectFormValues>({
    resolver: zodResolver(projectFormSchema),
    defaultValues: toDefaults(project),
  });
  const { fields, append, remove } = useFieldArray({
    control: form.control,
    name: "extra_features",
  });

  useEffect(() => {
    if (open) form.reset(toDefaults(project));
    // Сбрасываем форму только при открытии/смене проекта, но не при обновлении
    // списка запросов после мутаций.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, project?.id, form]);

  const queriesPreview = parseQueries(form.watch("queriesText"));
  const isPending = createProject.isPending || updateProject.isPending;
  const regions = regionsQuery.data ?? [];

  const onSubmit = form.handleSubmit(async (values) => {
    const queries = parseQueries(values.queriesText);
    if (!isEdit && queries.length === 0) {
      form.setError("queriesText", {
        type: "manual",
        message: "Добавьте хотя бы один ключевой запрос",
      });
      return;
    }

    const extraFeatures = values.extra_features.reduce<Record<string, string>>(
      (accumulator, row) => {
        const key = row.key.trim();
        if (key) accumulator[key] = row.value.trim();
        return accumulator;
      },
      {},
    );

    const payload: ProjectUpdatePayload = {
      name: values.name.trim(),
      description: values.description.trim(),
      region: values.region.trim() || null,
      city: values.city.trim() || null,
      language: values.language.trim() || "ru",
      serp_type: values.serp_type,
      search_engine: values.search_engine,
      device: values.device,
      competitor_criteria: values.competitor_criteria.trim() || null,
      site_url: values.site_url.trim() || null,
      extra_features: extraFeatures,
      monitoring_enabled: values.monitoring_enabled,
    };

    try {
      const saved = isEdit
        ? await updateProject.mutateAsync(payload)
        : await createProject.mutateAsync({
            name: payload.name ?? values.name.trim(),
            description: payload.description ?? values.description.trim(),
            queries,
            region: payload.region,
            city: payload.city,
            language: values.language.trim() || "ru",
            serp_type: values.serp_type,
            search_engine: values.search_engine,
            device: values.device,
            competitor_criteria: payload.competitor_criteria,
            site_url: payload.site_url,
            extra_features: extraFeatures,
            monitoring_enabled: values.monitoring_enabled,
          });
      toast.success(isEdit ? "Проект обновлён" : "Проект создан");
      onOpenChange(false);
      onSaved?.(saved);
    } catch (error) {
      if (getApiError(error)?.code === "run_in_progress") return;
      const applied = applyApiFieldErrors(error, form.setError, {
        queries: "queriesText",
      });
      if (!applied) toast.error(getErrorMessage(error));
    }
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="h-[min(90vh,900px)] max-w-3xl grid-rows-[auto_minmax(0,1fr)_auto] overflow-hidden p-0">
        <DialogHeader className="border-b border-white/[0.06] px-6 py-5">
          <DialogTitle>{isEdit ? "Настройки проекта" : "Новый проект"}</DialogTitle>
          <DialogDescription>
            {isEdit
              ? "Параметры поиска и список запросов. Изменения вступают в силу для следующих прогонов."
              : "Название и ключевые запросы обязательны. Остальные параметры можно задать позже."}
          </DialogDescription>
        </DialogHeader>

        <form id="project-form" onSubmit={onSubmit} className="min-h-0 flex-1 overflow-y-auto">
          <div className="space-y-6 px-6 py-5">
            <div className="space-y-2">
              <Label htmlFor="project-name">Название</Label>
              <Input
                id="project-name"
                placeholder="Сайт агентства · Москва"
                aria-invalid={Boolean(form.formState.errors.name)}
                {...form.register("name")}
              />
              {form.formState.errors.name ? (
                <p className="text-xs text-destructive">{form.formState.errors.name.message}</p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="project-site-url">Сайт проекта</Label>
              <Input
                id="project-site-url"
                placeholder="https://example.ru"
                aria-invalid={Boolean(form.formState.errors.site_url)}
                {...form.register("site_url")}
              />
              <p className="text-[11px] text-muted-foreground">
                Нужен, чтобы отметить наш домен в выдаче и мониторинге.
              </p>
              {form.formState.errors.site_url ? (
                <p className="text-xs text-destructive">{form.formState.errors.site_url.message}</p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="project-description">Описание</Label>
              <Textarea
                id="project-description"
                placeholder="Что продвигаем, для кого и какой результат считаем целевым"
                className="min-h-[72px]"
                {...form.register("description")}
              />
              {form.formState.errors.description ? (
                <p className="text-xs text-destructive">
                  {form.formState.errors.description.message}
                </p>
              ) : null}
            </div>

            {!isEdit ? (
              <div className="space-y-2">
                <div className="flex items-baseline justify-between gap-3">
                  <Label htmlFor="project-queries">Ключевые запросы</Label>
                  <span className="text-[11px] text-muted-foreground">
                    {queriesPreview.length > 0
                      ? `${queriesPreview.length} после дедупликации`
                      : "по одному на строку или через запятую"}
                  </span>
                </div>
                <Textarea
                  id="project-queries"
                  placeholder={"купить квартиру в Сочи\nновостройки Сочи с отделкой\nапартаменты у моря"}
                  className={cn(
                    "min-h-[104px]",
                    form.formState.errors.queriesText && "border-destructive/50",
                  )}
                  {...form.register("queriesText")}
                />
                {form.formState.errors.queriesText ? (
                  <p className="text-xs text-destructive">
                    {form.formState.errors.queriesText.message}
                  </p>
                ) : null}
                {queriesPreview.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {queriesPreview.slice(0, 12).map((query) => (
                      <span
                        key={query}
                        className="rounded-full border border-white/[0.08] bg-white/[0.03] px-2.5 py-1 text-xs text-foreground/80"
                      >
                        {query}
                      </span>
                    ))}
                    {queriesPreview.length > 12 ? (
                      <span className="rounded-full border border-white/[0.08] px-2.5 py-1 text-xs text-muted-foreground">
                        +{queriesPreview.length - 12}
                      </span>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : (
              <QueryManager project={project} />
            )}

            <div className="space-y-3 border-t border-white/[0.06] pt-5">
              <div>
                <p className="text-sm font-medium">Параметры поиска</p>
                <p className="text-xs text-muted-foreground">
                  Регион из каталога задаёт параметры SerpAPI, Keys.so и SemRush.
                </p>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="project-region">Регион</Label>
                  <Controller
                    control={form.control}
                    name="region"
                    render={({ field }) => {
                      const hasValue =
                        field.value !== "" && regions.some((region) => region.code === field.value);
                      const selectedLabel =
                        regions.find((region) => region.code === field.value)?.label ?? field.value;
                      return (
                        <Select
                          value={field.value || NO_REGION}
                          onValueChange={(value) => field.onChange(value === NO_REGION ? "" : value)}
                          disabled={regionsQuery.isLoading && regions.length === 0}
                        >
                          <SelectTrigger id="project-region" aria-label="Регион">
                            <SelectValue placeholder={regionsQuery.isLoading ? "Загрузка…" : "Не задан"}>
                              {field.value ? selectedLabel : undefined}
                            </SelectValue>
                          </SelectTrigger>
                          <SelectContent className="max-h-80">
                            <SelectItem value={NO_REGION}>Не задан</SelectItem>
                            {field.value && !hasValue ? (
                              <SelectItem value={field.value}>{field.value}</SelectItem>
                            ) : null}
                            {regions.map((region) => (
                              <SelectItem key={region.code} value={region.code}>
                                {region.label}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      );
                    }}
                  />
                  {regionsQuery.error ? (
                    <p className="text-[11px] text-destructive">
                      Не удалось загрузить каталог регионов
                    </p>
                  ) : null}
                  {form.formState.errors.region ? (
                    <p className="text-xs text-destructive">{form.formState.errors.region.message}</p>
                  ) : null}
                </div>
                <div className="space-y-2">
                  <Label htmlFor="project-city">Город</Label>
                  <Input id="project-city" placeholder="Сочи" {...form.register("city")} />
                  {form.formState.errors.city ? (
                    <p className="text-xs text-destructive">{form.formState.errors.city.message}</p>
                  ) : null}
                </div>
                <div className="space-y-2">
                  <Label htmlFor="project-language">Язык</Label>
                  <Input id="project-language" placeholder="ru" {...form.register("language")} />
                  {form.formState.errors.language ? (
                    <p className="text-xs text-destructive">
                      {form.formState.errors.language.message}
                    </p>
                  ) : null}
                </div>
                <div className="space-y-2">
                  <Label>Тип выдачи</Label>
                  <Select value="organic" disabled>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="organic">Органическая</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label>Поисковая система</Label>
                  <Controller
                    control={form.control}
                    name="search_engine"
                    render={({ field }) => (
                      <Select value={field.value} onValueChange={field.onChange}>
                        <SelectTrigger aria-label="Поисковая система">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="google">Google</SelectItem>
                          <SelectItem value="yandex">Яндекс</SelectItem>
                        </SelectContent>
                      </Select>
                    )}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Устройство</Label>
                  <Controller
                    control={form.control}
                    name="device"
                    render={({ field }) => (
                      <Select value={field.value} onValueChange={field.onChange}>
                        <SelectTrigger aria-label="Устройство">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="desktop">Десктоп</SelectItem>
                          <SelectItem value="mobile">Мобильные</SelectItem>
                        </SelectContent>
                      </Select>
                    )}
                  />
                </div>
              </div>
            </div>

            <div className="space-y-3">
              <div>
                <Label htmlFor="project-criteria">Критерии поиска конкурентов</Label>
                <p className="mt-1 text-xs text-muted-foreground">
                  Например: только коммерческие сайты, без агрегаторов и маркетплейсов.
                </p>
              </div>
              <Textarea
                id="project-criteria"
                placeholder="Опишите, кого считать конкурентом в выдаче"
                className="min-h-[64px]"
                {...form.register("competitor_criteria")}
              />
              {form.formState.errors.competitor_criteria ? (
                <p className="text-xs text-destructive">
                  {form.formState.errors.competitor_criteria.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-medium">Дополнительные признаки</p>
                  <p className="text-xs text-muted-foreground">
                    Пары ключ-значение для контекста ресерча.
                  </p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => append({ key: "", value: "" })}
                >
                  <Plus />
                  Добавить
                </Button>
              </div>
              {fields.length > 0 ? (
                <div className="space-y-2">
                  {fields.map((field, index) => (
                    <div key={field.id} className="flex gap-2">
                      <Input
                        placeholder="Ключ"
                        aria-label={`Ключ признака ${index + 1}`}
                        {...form.register(`extra_features.${index}.key`)}
                      />
                      <Input
                        placeholder="Значение"
                        aria-label={`Значение признака ${index + 1}`}
                        {...form.register(`extra_features.${index}.value`)}
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        onClick={() => remove(index)}
                        aria-label={`Удалить признак ${index + 1}`}
                      >
                        <Trash2 className="text-muted-foreground" />
                      </Button>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>

            <div className="flex items-center justify-between gap-4 rounded-xl border border-white/[0.07] bg-white/[0.02] px-4 py-3">
              <div>
                <p className="text-sm font-medium">Ежедневный мониторинг</p>
                <p className="text-xs text-muted-foreground">
                  Ночной снимок позиций, выдачи и ключей в 00:00.
                </p>
              </div>
              <Controller
                control={form.control}
                name="monitoring_enabled"
                render={({ field }) => (
                  <Switch
                    checked={field.value}
                    onCheckedChange={field.onChange}
                    aria-label="Ежедневный мониторинг"
                  />
                )}
              />
            </div>
          </div>
        </form>

        <DialogFooter className="border-t border-white/[0.06] px-6 py-4">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            Отмена
          </Button>
          <Button type="submit" form="project-form" disabled={isPending}>
            {isPending ? <Loader2 className="size-4 animate-spin" /> : null}
            {isEdit ? "Сохранить" : "Создать проект"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
