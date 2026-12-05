import { CornerDownLeft, Loader2, Plus, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  useAddQueries,
  useDeleteQuery,
  useUpdateQuery,
} from "@/api/hooks/use-projects";
import type { KeyQuery, Project } from "@/api/types";
import { getErrorMessage } from "@/lib/errors";
import { parseQueries } from "@/lib/parse";

export function QueryManager({ project }: { project: Project }) {
  const [value, setValue] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<KeyQuery | null>(null);
  const addQueries = useAddQueries(project.id);
  const updateQuery = useUpdateQuery(project.id);
  const deleteQuery = useDeleteQuery(project.id);

  const isBusy =
    addQueries.isPending || updateQuery.isPending || deleteQuery.isPending;

  const handleAdd = async () => {
    const queries = parseQueries(value);
    if (queries.length === 0) return;
    try {
      const result = await addQueries.mutateAsync({ queries });
      setValue("");
      toast.success(`Добавлено запросов: ${result.added.length}`, {
        description:
          result.duplicates.length > 0
            ? `Пропущено дублей: ${result.duplicates.length}`
            : `Всего в проекте: ${result.total}`,
      });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleMain = async (query: KeyQuery) => {
    try {
      await updateQuery.mutateAsync({ queryId: query.id, payload: { is_main: true } });
      toast.success("Главный запрос обновлён");
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await deleteQuery.mutateAsync(deleteTarget.id);
      toast.success("Запрос удалён");
      setDeleteTarget(null);
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-end justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-foreground">Ключевые запросы</p>
          <p className="text-xs text-muted-foreground">
            {project.queries.length > 0
              ? `${project.queries.length} в проекте · главный отмечен звездой`
              : "Добавьте первый запрос"}
          </p>
        </div>
      </div>

      <div className="flex gap-2">
        <Input
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              void handleAdd();
            }
          }}
          placeholder="Например: купить квартиру в Сочи"
          aria-label="Новый ключевой запрос"
        />
        <Button
          type="button"
          variant="secondary"
          onClick={() => void handleAdd()}
          disabled={isBusy || parseQueries(value).length === 0}
        >
          {addQueries.isPending ? <Loader2 className="size-4 animate-spin" /> : <Plus />}
          Добавить
        </Button>
      </div>

      {project.queries.length > 0 ? (
        <ul className="max-h-56 space-y-1 overflow-y-auto rounded-lg border border-white/[0.06] bg-black/20 p-1.5">
          {project.queries.map((query) => (
            <li
              key={query.id}
              className="group flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-white/[0.03]"
            >
              <span className="w-6 text-right text-[11px] tabular-nums text-muted-foreground/60">
                {query.position}
              </span>
              <span className="flex-1 truncate text-sm text-foreground">{query.text}</span>
              {query.is_main ? (
                <span className="rounded-full border border-primary/25 bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                  Главный
                </span>
              ) : null}
              <button
                type="button"
                onClick={() => void handleMain(query)}
                disabled={isBusy || query.is_main}
                className="rounded-md p-1 text-muted-foreground/40 transition-colors hover:text-primary disabled:cursor-not-allowed"
                aria-label={`Сделать главным: ${query.text}`}
                title="Сделать главным"
              >
                <Star className={query.is_main ? "size-3.5 fill-primary text-primary" : "size-3.5"} />
              </button>
              <button
                type="button"
                onClick={() => setDeleteTarget(query)}
                disabled={isBusy}
                className="rounded-md p-1 text-muted-foreground/40 transition-colors hover:text-destructive"
                aria-label={`Удалить запрос: ${query.text}`}
                title="Удалить"
              >
                <Trash2 className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="rounded-lg border border-dashed border-white/10 px-3 py-4 text-center text-xs text-muted-foreground">
          Запросов пока нет. Добавьте хотя бы один — без него ресерч не запустится.
        </p>
      )}

      <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground/60">
        <CornerDownLeft className="size-3" />
        Enter добавляет запрос. Можно вставить несколько через запятую.
      </p>

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title="Удалить запрос?"
        description={
          <span>
            Запрос «{deleteTarget?.text}» будет удалён из проекта. История прогонов
            сохранится.
          </span>
        }
        onConfirm={() => void handleDelete()}
        isLoading={deleteQuery.isPending}
      />
    </div>
  );
}
