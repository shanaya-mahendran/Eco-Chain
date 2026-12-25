# Household PWA: static export, served by nginx. Build context is the repository root.
FROM node:22-alpine AS build
ARG NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
ARG NEXT_PUBLIC_COLLECTOR_URL=http://localhost:3001
ARG NEXT_PUBLIC_LANDING_URL=http://localhost:3003
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_PUBLIC_COLLECTOR_URL=$NEXT_PUBLIC_COLLECTOR_URL NEXT_PUBLIC_LANDING_URL=$NEXT_PUBLIC_LANDING_URL NEXT_TELEMETRY_DISABLED=1
WORKDIR /repo
COPY package.json package-lock.json ./
COPY apps ./apps
COPY packages ./packages
RUN npm ci
RUN npm run build -w @eco/household

FROM nginx:alpine
COPY infra/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/apps/household/out /usr/share/nginx/html
EXPOSE 80
