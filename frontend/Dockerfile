FROM node:26-alpine AS build
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# A configuração do Nginx é montada por fora, no docker-compose.yml.
FROM nginx:1.31-alpine
COPY --from=build /srv/dist /usr/share/nginx/html
