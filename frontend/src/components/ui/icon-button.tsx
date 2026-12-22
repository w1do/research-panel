import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

import { Button } from "./button";

interface IconButtonProps extends ComponentProps<typeof Button> {
  label: string;
}

export function IconButton({ label, className, children, ...props }: IconButtonProps) {
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={label}
      title={label}
      className={cn("text-subtle hover:text-foreground", className)}
      {...props}
    >
      {children}
    </Button>
  );
}
