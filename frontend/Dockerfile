# ── Stage 1: build the static SPA ─────────────────────────────────────────────
FROM node:20-slim AS builder

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm install

COPY . .
RUN npm run build


# ── Stage 2: serve with nginx ─────────────────────────────────────────────────
FROM nginx:1.27-alpine AS runtime

# Default matches the docker-compose in-network service name. Override via the
# BACKEND_URL environment variable on Railway/Fly/Render with the backend's
# public URL — nginx:alpine runs envsubst on *.template files at startup and
# writes the result to /etc/nginx/conf.d/, no rebuild required.
ENV BACKEND_URL=http://backend:8000

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -q -O- http://localhost/ > /dev/null || exit 1

CMD ["nginx", "-g", "daemon off;"]
