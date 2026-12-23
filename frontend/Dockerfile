FROM node:22-alpine AS build
WORKDIR /app/frontend
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
COPY raw_task/mock.json /app/raw_task/mock.json
COPY raw_task/deal.schema.json raw_task/contact.schema.json /app/raw_task/
RUN npm run build

FROM nginx:stable-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
EXPOSE 80
