import { Compass } from "lucide-react";
import { Link } from "react-router";

import { ROUTES } from "@/lib/routes";
import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";

export function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <EmptyState
        icon={Compass}
        title="Страница не найдена"
        description="Такого раздела нет. Вернитесь в рабочее пространство и выберите проект."
        action={
          <Button asChild>
            <Link to={ROUTES.workspace}>В Workspace</Link>
          </Button>
        }
      />
    </div>
  );
}
