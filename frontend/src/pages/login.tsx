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
    <div className="relative min-h-dvh overflow-hidden">
      <div className="pointer-events-none absolute inset-0 grid-lines opacity-60" aria-hidden />
      <div className="pointer-events-none absolute inset-0 noise opacity-50" aria-hidden />
      <div
        className="pointer-events-none absolute -left-40 top-1/4 size-[520px] rounded-full bg-primary/[0.07] blur-[130px] animate-pulse-glow"
        aria-hidden
      />
      <div
        className="pointer-events-none absolute -right-40 -top-24 size-[460px] rounded-full bg-accent/[0.09] blur-[140px] animate-pulse-glow"
        aria-hidden
      />

      <div className="relative mx-auto grid min-h-dvh max-w-[1240px] items-center gap-12 px-5 py-12 lg:grid-cols-[1.05fr_0.95fr] lg:px-10">
        <section className="hidden lg:block">
          <div className="flex items-center gap-3">
            <BrandMark />
            <div>
              <p className="font-display text-[13px] font-semibold tracking-[0.16em] text-foreground">
                RESEARCH PANEL
              </p>
              <p className="text-[11px] text-muted-foreground">SEO workspace</p>
            </div>
          </div>

          <h1 className="mt-14 max-w-xl font-display text-[44px] font-semibold leading-[1.08] tracking-[-0.04em]">
            <span className="text-gradient">Исследование выдачи</span>
            <br />
            без разрозненных таблиц
          </h1>
          <p className="mt-5 max-w-lg text-[15px] leading-relaxed text-muted-foreground">
            Проекты, конкуренты, семантика и рекомендации для контента — в одном
            рабочем пространстве. Результаты прогонов сохраняются и сравниваются
            во времени.
          </p>

          <div className="mt-12 space-y-5 border-t border-white/[0.07] pt-8">
            {FEATURES.map((feature) => (
              <div key={feature.title} className="flex gap-4">
                <div className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.03]">
                  <feature.icon className="size-4 text-primary" />
                </div>
                <div>
                  <p className="text-sm font-medium text-foreground">{feature.title}</p>
                  <p className="mt-1 max-w-md text-sm leading-relaxed text-muted-foreground">
                    {feature.text}
                  </p>
                </div>
              </div>
            ))}
          </div>

          <p className="mt-12 text-[11px] uppercase tracking-[0.16em] text-muted-foreground/60">
            Локальный контур · доступ для администратора
          </p>
        </section>

        <section className="mx-auto w-full max-w-[430px]">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <BrandMark />
            <div>
              <p className="font-display text-[13px] font-semibold tracking-[0.16em] text-foreground">
                RESEARCH PANEL
              </p>
              <p className="text-[11px] text-muted-foreground">SEO workspace</p>
            </div>
          </div>

          <div className="glass-panel-strong relative overflow-hidden p-7 sm:p-8">
            <div
              className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-primary/60 to-transparent"
              aria-hidden
            />
            <div className="mb-7">
              <p className="eyebrow">Вход</p>
              <h2 className="mt-2 font-display text-2xl font-semibold tracking-[-0.03em]">
                Панель ресерча
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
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
                  <p className="text-xs text-destructive">{errors.email.message}</p>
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
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-muted-foreground transition-colors hover:text-foreground"
                    aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}
                  >
                    {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
                {errors.password ? (
                  <p className="text-xs text-destructive">{errors.password.message}</p>
                ) : null}
              </div>

              {serverError ? (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-destructive/25 bg-destructive/[0.07] px-3 py-2.5 text-sm text-destructive"
                >
                  <LockKeyhole className="mt-0.5 size-4 shrink-0" />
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

          <p className="mt-5 text-center text-[11px] leading-relaxed text-muted-foreground/60">
            Сессия хранится локально в браузере. При истечении токена потребуется
            повторный вход.
          </p>
        </section>
      </div>
    </div>
  );
}
