# syntax=docker/dockerfile:1
# ---------- Stage 1: build the React/Vite bundle ----------
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.js ./
COPY src ./src
# Empty = same-origin API calls (/api/*), proxied by nginx to the backend Service
ARG VITE_API_URL=""
ENV VITE_API_URL=${VITE_API_URL}
RUN npm run build

# ---------- Stage 2: serve static files with unprivileged nginx ----------
FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
LABEL org.opencontainers.image.title="bookstore-frontend" \
      org.opencontainers.image.description="Online Bookstore React frontend served by nginx" \
      org.opencontainers.image.source="https://github.com/Ishika555/SSED-ESE-Set-A"
# Backend address used by the /api reverse proxy (Kubernetes Service DNS name)
ENV BACKEND_URL=http://backend:3000
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD wget -qO- http://127.0.0.1:8080/nginx-health || exit 1
