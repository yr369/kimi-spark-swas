# SWAS mk-4 Frontend Dockerfile
# Build: node:20-alpine → Serve: nginx:alpine

FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
