# Support-Ticket Sentiment Classifier -- frontend container
#
# Two stages: build the static Vite bundle with Node, then serve it with a
# tiny static file server. The build stage's node_modules (hundreds of MB)
# never ends up in the final image -- only the compiled dist/ output does.

FROM node:20-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# VITE_API_BASE_URL is baked in at build time (Vite inlines env vars into the
# bundle, unlike a server-rendered app) -- override it here if the backend
# will not be reachable at the default http://localhost:8000/api/v1.
ARG VITE_API_BASE_URL=http://localhost:8000/api/v1
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM node:20-slim AS serve
WORKDIR /app
RUN npm install -g serve@14
COPY --from=build /app/dist ./dist
EXPOSE 3000
CMD ["serve", "-s", "dist", "-l", "3000"]
