# Backend image — Node.js/Express API
# Stage 1 installs only production dependencies; stage 2 copies them into a
# clean image so npm's cache and build leftovers never reach the final layer.

FROM node:20-alpine AS deps
WORKDIR /app
COPY package*.json ./
RUN npm install --omit=dev --no-audit --no-fund && npm cache clean --force

FROM node:20-alpine
WORKDIR /app
ENV NODE_ENV=production \
    PORT=3000
COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node package.json ./
COPY --chown=node:node src ./src
# Run as the unprivileged "node" user that ships with the image.
USER node
EXPOSE 3000
# DATABASE_URL is injected at runtime (Kubernetes Secret), never baked in.
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s \
  CMD wget -qO- http://127.0.0.1:3000/health || exit 1
CMD ["node", "src/server.js"]
