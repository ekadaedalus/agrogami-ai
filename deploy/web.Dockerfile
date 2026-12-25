# The Next.js web app. Build context: the frontend folder.
FROM node:26-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The build stores this address. It matters only when a browser opens port 3000 directly; on the public site
# Cloudflare sends these paths straight to the API.
ARG AGROGAMI_API_URL=http://api:8000
ENV AGROGAMI_API_URL=$AGROGAMI_API_URL
RUN npm run build && chown -R node:node .next
USER node
EXPOSE 3000
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
