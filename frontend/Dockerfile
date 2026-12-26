# Built from the repository root: docker compose build
FROM node:22-slim AS build
WORKDIR /srv/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run --silent build && npm prune --omit=dev --no-fund --no-audit

FROM node:22-slim
WORKDIR /srv/frontend
COPY --from=build --chown=node /srv/frontend/.next ./.next
COPY --from=build /srv/frontend/public ./public
COPY --from=build /srv/frontend/node_modules ./node_modules
COPY --from=build /srv/frontend/package.json /srv/frontend/next.config.ts ./
USER node
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
EXPOSE 3000
CMD ["npx", "next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
