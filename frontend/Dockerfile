# syntax=docker/dockerfile:1.7
# Контекст сборки — frontend/: docker build -f frontend/Dockerfile frontend

FROM node:24-alpine AS builder

# pnpm одной мажорной версии с локальной разработкой (packageManager нет в package.json).
RUN npm install -g pnpm@12.25.1

WORKDIR /app

COPY package.json pnpm-lock.yaml ./
RUN --mount=type=cache,target=/pnpm/store \
    pnpm install --frozen-lockfile --store-dir=/pnpm/store

COPY . .
RUN pnpm build


FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime

# Адрес backend для проксирования /api; переопределяется через environment.
ENV BACKEND_UPSTREAM=http://backend:8090

# Конфиг из шаблона подставляет entrypoint образа (/docker-entrypoint.d/20-envsubst-on-templates.sh).
# Каталог шаблонов создаём заранее: COPY --chmod при создании каталога снял бы бит x.
RUN rm -f /etc/nginx/conf.d/default.conf && mkdir -p /etc/nginx/templates
COPY --chmod=0644 nginx/default.conf.template /etc/nginx/templates/default.conf.template

COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
