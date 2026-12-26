# 알파 아카데미 사용자 웹. 1단계 Node로 빌드 → 2단계 Nginx가 정적 파일을 서비스하고 /api/ 를 api 컨테이너로 넘긴다
FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 80
