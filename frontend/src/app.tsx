import { QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";
import { createBrowserRouter, RouterProvider } from "react-router";
import { Toaster } from "sonner";

import { PageHeaderSkeleton } from "@/components/common/skeletons";
import { RequireAuth } from "@/components/common/require-auth";
import { AppShell } from "@/components/layout/app-shell";
import { Skeleton } from "@/components/ui/skeleton";
import { queryClient } from "@/lib/query-client";
import { AuthProvider } from "@/providers/auth-provider";

const LoginPage = lazy(() =>
  import("@/pages/login").then((module) => ({ default: module.LoginPage })),
);
const WorkspacePage = lazy(() =>
  import("@/pages/workspace").then((module) => ({ default: module.WorkspacePage })),
);
const CompetitorsPage = lazy(() =>
  import("@/pages/competitors").then((module) => ({ default: module.CompetitorsPage })),
);
const ResearchPage = lazy(() =>
  import("@/pages/research").then((module) => ({ default: module.ResearchPage })),
);
const MonitoringPage = lazy(() =>
  import("@/pages/monitoring").then((module) => ({ default: module.MonitoringPage })),
);
const ModulesPage = lazy(() =>
  import("@/pages/modules").then((module) => ({ default: module.ModulesPage })),
);
const SettingsPage = lazy(() =>
  import("@/pages/settings").then((module) => ({ default: module.SettingsPage })),
);
const NotFoundPage = lazy(() =>
  import("@/pages/not-found").then((module) => ({ default: module.NotFoundPage })),
);

function PageFallback() {
  return (
    <div className="space-y-6">
      <PageHeaderSkeleton />
      <Skeleton className="h-36 w-full rounded-2xl" />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <Skeleton className="h-64 w-full rounded-2xl" />
        <Skeleton className="h-64 w-full rounded-2xl" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    </div>
  );
}

function lazyElement(Component: LazyExoticComponent<ComponentType>) {
  return (
    <Suspense fallback={<PageFallback />}>
      <Component />
    </Suspense>
  );
}

const router = createBrowserRouter([
  {
    path: "/login",
    element: lazyElement(LoginPage),
  },
  {
    path: "/",
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { index: true, element: lazyElement(WorkspacePage) },
      { path: "competitors", element: lazyElement(CompetitorsPage) },
      { path: "research", element: lazyElement(ResearchPage) },
      { path: "monitoring", element: lazyElement(MonitoringPage) },
      { path: "modules", element: lazyElement(ModulesPage) },
      { path: "settings", element: lazyElement(SettingsPage) },
      { path: "*", element: lazyElement(NotFoundPage) },
    ],
  },
]);

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
        <Toaster
          theme="dark"
          position="top-right"
          closeButton
          toastOptions={{
            style: {
              background: "#111113",
              border: "1px solid #2a2a2c",
              borderRadius: "14px",
              color: "#ffffff",
              fontSize: "12px",
            },
          }}
        />
      </AuthProvider>
    </QueryClientProvider>
  );
}
