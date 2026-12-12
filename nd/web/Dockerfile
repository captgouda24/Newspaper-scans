# nd web: the dashboard, the row browser and the read-only API (Bun + React). Built from nd/web.
FROM oven/bun:1.3 AS build
WORKDIR /app
COPY package.json bun.lock ./
RUN bun install --frozen-lockfile
COPY . .
RUN bun run build

FROM oven/bun:1.3-slim
ENV NODE_ENV=production ND_DATA=/data PORT=3000
WORKDIR /app
COPY --from=build /app/dist ./dist
COPY server.ts ./
COPY api ./api
USER 1000
EXPOSE 3000
HEALTHCHECK --interval=60s --timeout=5s CMD bun -e "const r = await fetch('http://127.0.0.1:3000/api/v1/progress'); process.exit(r.ok ? 0 : 1)"
CMD ["bun", "run", "server.ts"]
