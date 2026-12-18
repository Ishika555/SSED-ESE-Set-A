# syntax=docker/dockerfile:1
# ---------- Stage 1: install production dependencies only ----------
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund && npm cache clean --force

# ---------- Stage 2: minimal runtime image ----------
FROM node:22-alpine AS runtime
LABEL org.opencontainers.image.title="bookstore-backend" \
      org.opencontainers.image.description="Online Bookstore Node.js/Express API" \
      org.opencontainers.image.source="https://github.com/Ishika555/SSED-ESE-Set-A"
ENV NODE_ENV=production \
    PORT=3000
WORKDIR /app
COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node package.json ./
COPY --chown=node:node src ./src
# Run as the unprivileged "node" user (uid 1000)
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD wget -qO- http://127.0.0.1:3000/health/live || exit 1
# DATABASE_URL must be supplied at runtime (compose env / Kubernetes Secret+ConfigMap)
CMD ["node", "src/server.js"]
