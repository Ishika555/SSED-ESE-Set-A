# Frontend image — React + Vite, served by nginx
# Stage 1 (build): Node compiles the app into static files in /app/dist.
# Stage 2 (runtime): only those static files + nginx config. No Node, no
# node_modules, no source code in the final image.

FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm install --no-audit --no-fund
COPY . .
# Empty API URL = the browser calls /api/... on the same origin, and nginx
# proxies it to the backend Service. Override with --build-arg if needed.
ARG VITE_API_URL=""
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s \
  CMD wget -qO- http://127.0.0.1/health || exit 1
