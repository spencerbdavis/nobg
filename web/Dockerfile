# nobg-web: Next.js standalone build for Coolify on ks2 (built on ks1).
# Small runtime image (~node + server.js + traced deps) instead of the full node_modules.
# Coolify passes --build-arg SOURCE_COMMIT; it's declared late so earlier layers stay cached across commits
# (the app's inject_build_args_to_dockerfile is off).
FROM node:24-slim AS base
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm install -g --no-fund --no-audit pnpm@11.2.2
WORKDIR /app

FROM base AS deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,id=nobg-web-pnpm,target=/root/.cache/pnpm \
    pnpm install --frozen-lockfile --store-dir /root/.cache/pnpm/store

FROM base AS build
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG SOURCE_COMMIT
RUN --mount=type=cache,id=nobg-web-next,target=/app/.next/cache \
    NEXT_DEPLOYMENT_ID=$SOURCE_COMMIT pnpm run build

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build /app/public ./public
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
ARG SOURCE_COMMIT
ENV SOURCE_COMMIT=$SOURCE_COMMIT
EXPOSE 3000
# deploykit (mounted at /deploykit on ks2) does the asset union, warm-up and drain. Without it, run the server directly.
CMD ["sh", "-c", "if [ -f /deploykit/run.sh ]; then exec sh /deploykit/run.sh nobg-web .next/static node server.js; else exec node server.js; fi"]
