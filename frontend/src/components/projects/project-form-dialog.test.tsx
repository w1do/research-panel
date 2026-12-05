import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Project, Region } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ProjectFormDialog } from "./project-form-dialog";

const regions: Region[] = [
  {
    code: "ru",
    label: "Россия",
    country: "RU",
    keysso_base: "ru",
    semrush_database: "ru",
    google: { location: "Russia", gl: "ru", hl: "ru", google_domain: "google.ru" },
    yandex: { lr: 225, yandex_domain: "yandex.ru", lang: "ru" },
  },
];

const project: Project = {
  id: 5,
  name: "Новостройки Сочи",
  description: "Продвижение жилых комплексов",
  region: "ru",
  city: "Сочи",
  language: "ru",
  serp_type: "organic",
  search_engine: "google",
  device: "desktop",
  competitor_criteria: null,
  site_url: "https://oursite.ru",
  site_domain: "oursite.ru",
  extra_features: {},
  main_query_id: 1,
  monitoring_enabled: false,
  created_at: "2026-11-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
  queries: [{ id: 1, text: "купить квартиру в Сочи", position: 1, is_main: true }],
  last_run: null,
  competitors_count: 12,
  competitors_ready: true,
  warnings: [],
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubApi(createResponse?: () => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/meta/regions")) return jsonResponse(regions);
      if (url.endsWith("/projects") && init?.method === "POST") {
        return createResponse ? createResponse() : jsonResponse(project, 201);
      }
      return jsonResponse([]);
    }),
  );
}

describe("ProjectFormDialog", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает регион из каталога GET /meta/regions", async () => {
    stubApi();
    renderWithProviders(
      <ProjectFormDialog open onOpenChange={vi.fn()} project={project} />,
    );

    const regionTrigger = await screen.findByRole("combobox", { name: "Регион" });
    await waitFor(() => expect(regionTrigger).toHaveTextContent("Россия"));
    expect(screen.getByLabelText("Сайт проекта")).toHaveValue("https://oursite.ru");
  });

  it("раскладывает validation_failed по полям формы", async () => {
    stubApi(() =>
      jsonResponse(
        {
          error: {
            code: "validation_failed",
            message: "Некорректные данные запроса",
            details: [{ field: "body.name", message: "Название проекта обязательно" }],
          },
        },
        422,
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<ProjectFormDialog open onOpenChange={vi.fn()} />);

    await user.type(screen.getByLabelText("Название"), "Новый проект");
    await user.type(screen.getByLabelText("Ключевые запросы"), "купить квартиру в Сочи");
    await user.click(screen.getByRole("button", { name: "Создать проект" }));

    expect(await screen.findByText("Название проекта обязательно")).toBeInTheDocument();
  });
});
