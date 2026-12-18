# C2C web app image. Built from the repository root by GitHub Actions (.github/workflows/images.yml)
# and run by Render, so Render spends no build minutes.
# NEXT_PUBLIC_* values are fixed into the browser code at build time, so they are build arguments.
# They are public by design (every visitor's browser receives them). Server-only settings
# (API_BASE_URL, PREVIEW_PASSWORD) are read when the server starts, from the host's environment.
FROM node:24-slim AS build
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 NEXT_TELEMETRY_DISABLED=1 NEXT_OUTPUT=standalone
RUN corepack enable
WORKDIR /repo
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
RUN pnpm install --frozen-lockfile --filter web
COPY apps/web apps/web
ARG NEXT_PUBLIC_SITE_URL
ARG NEXT_PUBLIC_SUPABASE_URL
ARG NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
# Public booking calendar link (optional): the booking page and its security rules are fixed at build time.
ARG CAL_BOOKING_URL
RUN test -n "$NEXT_PUBLIC_SITE_URL" && test -n "$NEXT_PUBLIC_SUPABASE_URL" && test -n "$NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY" \
  && pnpm --filter web build

FROM node:24-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=10000
WORKDIR /app
COPY --from=build --chown=node:node /repo/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /repo/apps/web/.next/static ./apps/web/.next/static
USER node
EXPOSE 10000
CMD ["node", "apps/web/server.js"]
