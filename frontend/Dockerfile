# ===== Dockerfile multi-stage — Frontend (React) =====

# Stage 1 : build
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json yarn.lock* ./
RUN yarn install --frozen-lockfile || yarn install
COPY . .
ARG REACT_APP_BACKEND_URL
ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL
RUN yarn build

# Stage 2 : service statique léger (optimisé basse-bande, gzip)
FROM nginx:1.27-alpine AS runtime
COPY --from=build /app/build /usr/share/nginx/html
RUN printf 'server {\n\
  listen 3000;\n\
  gzip on;\n\
  gzip_types text/plain text/css application/json application/javascript;\n\
  location / {\n\
    root /usr/share/nginx/html;\n\
    try_files $uri /index.html;\n\
  }\n\
}\n' > /etc/nginx/conf.d/default.conf
EXPOSE 3000
CMD ["nginx", "-g", "daemon off;"]
