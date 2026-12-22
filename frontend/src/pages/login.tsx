import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Eye, EyeOff, Loader2, LockKeyhole, Radar, Sparkles, TrendingUp } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useLocation, useNavigate } from "react-router";
import { z } from "zod";

import { BrandMark } from "@/components/layout/brand-mark";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLogin } from "@/api/hooks/use-auth";
import { getErrorMessage } from "@/lib/errors";
import { useAuth } from "@/providers/auth-context";

const loginSchema = z.object({
  email: z.email("Введите корректный email"),
  password: z.string().min(1, "Введите пароль"),
});

type LoginFormValues = z.infer<typeof loginSchema>;

const FEATURES = [
  {
    icon: Radar,
    title: "Три источника в одном прогоне",
    text: "SerpAPI, Keys.so и SemRush собираются параллельно, с явным статусом каждого.",
  },
  {
    icon: Sparkles,
    title: "Рекомендации под главный запрос",
    text: "Тайтл, дескрипшен и план контента на основе анализа выдачи и семантики.",
  },
  {
    icon: TrendingUp,
    title: "Мониторинг с историей",
    text: "Ежедневные снимки, изменения позиций, мета-тегов и состава ключей.",
  },
] as const;

export function LoginPage() {
  const { isAuthenticated, signIn } = useAuth();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  if (isAuthenticated) return <Navigate to="/" replace />;

  const redirectTo =
    (location.state as { from?: string } | null)?.from ?? "/";

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      const response = await login.mutateAsync(values);
      signIn(response.access_token);
      navigate(redirectTo, { replace: true });
    } catch (error) {
      setServerError(getErrorMessage(error));
    }
  });

  return (
    <div className="min-h-dvh bg-background text-foreground">
      <div className="mx-auto grid grid-cols-1 min-h-dvh max-w-[1240px] items-center gap-12 px-5 py-12 lg:grid-cols-[1.05fr_0.95fr] lg:px-10">
        <section className="hidden lg:block">
          <div className="flex items-center gap-3">
            <BrandMark />
            <div>
              <p className="text-[13px] font-semibold text-foreground">Research Panel</p>
              <p className="text-[10px] text-subtle">SEO workspace</p>
            </div>
          </div>

          <h1 className="mt-14 max-w-xl text-[32px] font-medium leading-[1.12] tracking-[-0.02em] text-foreground">
            Исследование выдачи
            <br />
            без разрозненных таблиц
          </h1>
          <p className="mt-5 max-w-lg text-sm leading-relaxed text-muted-foreground">
            Проекты, конкуренты, семантика и рекомендации для контента — в одном
            рабочем пространстве. Результаты прогонов сохраняются и сравниваются
            во времени.
          </p>

          <div className="mt-12 space-y-5 border-t border-border pt-8">
            {FEATURES.map((feature) => (
              <div key={feature.title} className="flex gap-4">
                <div className="flex size-8 shrink-0 items-center justify-center rounded-[10px] border border-border bg-surface-2">
                  <feature.icon className="size-4 text-subtle" strokeWidth={1.75} />
                </div>
                <div>
                  <p className="text-[13px] font-medium text-foreground">{feature.title}</p>
                  <p className="mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
                    {feature.text}
                  </p>
                </div>
              </div>
            ))}
          </div>

          <p className="mt-12 text-[10px] text-subtle">
            Локальный контур · доступ для администратора
          </p>
        </section>

        <main className="mx-auto w-full max-w-[420px]">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <BrandMark />
            <div>
              <p className="text-[13px] font-semibold text-foreground">Research Panel</p>
              <p className="text-[10px] text-subtle">SEO workspace</p>
            </div>
          </div>

          <div className="panel-strong p-7 sm:p-8">
            <div className="mb-7">
              <p className="eyebrow">Вход</p>
              <h2 className="mt-2 text-[22px] font-medium tracking-[-0.02em] text-foreground">
                Панель ресерча
              </h2>
              <p className="mt-2 text-base leading-relaxed text-muted-foreground nav:text-xs">
                Используйте данные администратора из окружения сервера.
              </p>
            </div>

            <form onSubmit={onSubmit} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <Label htmlFor="email">Email</Label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="username"
                  placeholder="you@agency.ru"
                  aria-invalid={Boolean(errors.email)}
                  {...register("email")}
                />
                {errors.email ? (
                  <p className="text-[11px] text-red">{errors.email.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="password">Пароль</Label>
                <div className="relative">
                  <Input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder="••••••••"
                    className="pr-10"
                    aria-invalid={Boolean(errors.password)}
                    {...register("password")}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    className="tap-target absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1.5 text-subtle transition-colors hover:text-foreground focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-white"
                    aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}
                  >
                    {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
                {errors.password ? (
                  <p className="text-[11px] text-red">{errors.password.message}</p>
                ) : null}
              </div>

              {serverError ? (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-xl border border-destructive/25 bg-destructive/[0.06] px-3 py-2.5 text-xs text-red"
                >
                  <LockKeyhole className="mt-0.5 size-3.5 shrink-0" />
                  <span>{serverError}</span>
                </div>
              ) : null}

              <Button type="submit" size="lg" className="mt-2 w-full" disabled={login.isPending}>
                {login.isPending ? <Loader2 className="size-4 animate-spin" /> : null}
                Войти в панель
                {!login.isPending ? <ArrowRight className="size-4" /> : null}
              </Button>
            </form>
          </div>

          <p className="mt-5 text-center text-xs leading-relaxed text-subtle nav:text-[10px]">
            Сессия хранится локально в браузере. При истечении токена потребуется
            повторный вход.
          </p>
        </main>
      </div>
    </div>
  );
}
