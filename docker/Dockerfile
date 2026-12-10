# Pinned so builds are repeatable. Dependabot opens PRs for new versions.
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

# Stage 1: build the web app. Only its output, fussel/web_dist, is used later.
FROM alpine:3.25 AS web

RUN apk add --no-cache nodejs npm

WORKDIR /src/fussel/web
# Lockfiles first, so the npm ci layer is reused until the dependencies change
COPY fussel/web/package.json fussel/web/package-lock.json ./
RUN npm ci
COPY fussel/web/ ./
RUN npm run build

# Stage 2: install fussel and its locked runtime dependencies into /fussel/.venv
FROM alpine:3.25 AS build

COPY --from=uv /uv /usr/local/bin/
RUN apk add --no-cache python3

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/bin/python3 \
    UV_PROJECT_ENVIRONMENT=/fussel/.venv

WORKDIR /src
# Dependencies first, so this layer is reused until pyproject.toml or uv.lock change
# --extra docker installs jinja2-cli, which generate_config.sh runs
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --extra docker --no-editable --no-install-project

COPY README.md LICENSE ./
COPY fussel/ fussel/
COPY --from=web /src/fussel/web_dist/ fussel/web_dist/
RUN uv sync --locked --no-dev --extra docker --no-editable

# Stage 3: the runtime image, with Python and the virtualenv but no build tools
FROM alpine:3.25

LABEL org.opencontainers.image.source=https://github.com/cbenning/fussel
LABEL org.opencontainers.image.description="A static photo gallery generator "
LABEL org.opencontainers.image.licenses=MIT

RUN apk add --no-cache python3 bash setpriv tini

COPY --from=build /fussel/.venv /fussel/.venv
COPY docker/start.sh docker/generate_config.sh docker/template_config.yml /

WORKDIR /

# tini runs as PID 1 and forwards signals to the whole process group (the generator and its workers),
# so `docker stop` ends a run promptly instead of waiting for the kill timeout.
ENTRYPOINT ["/sbin/tini", "-g", "--"]
CMD ["/start.sh"]
