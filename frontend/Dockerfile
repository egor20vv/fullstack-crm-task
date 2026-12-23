FROM node:22-alpine AS build
WORKDIR /app/frontend
RUN npm install --global pnpm@11.25.0
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/pnpm/store pnpm --network-concurrency=4 --fetch-timeout=60000 install --frozen-lockfile --store-dir=/pnpm/store
COPY frontend/ ./
COPY docs/raw_task/mock.json /app/docs/raw_task/mock.json
COPY docs/raw_task/deal.schema.json docs/raw_task/contact.schema.json /app/docs/raw_task/
RUN pnpm run build

FROM nginx:stable-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
EXPOSE 80
