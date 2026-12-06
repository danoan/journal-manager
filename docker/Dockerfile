FROM alpine:3.22.1

RUN apk add --update --no-cache \
    bash python3 py3-pip nodejs npm entr gcc python3-dev pipx musl-dev

WORKDIR /journals

RUN python -m venv venv
ENV PATH="/journals/venv/bin:${PATH}"
ENV JOURNAL_MANAGER_CONFIG_FOLDER="/journals/.config/journal-manager"

ARG JM_VERSION
ARG PIP_INDEX_URL
ARG PIP_TRUSTED_HOST
COPY docker/scripts/init-stage/install-journal-manager /journals/scripts/init-stage/install-journal-manager
COPY templates/quick-notes /journals/templates-temp/quick-notes
RUN /journals/scripts/init-stage/install-journal-manager/install-journal-manager.sh

# /journals/.config is expected to be mounted from the host, which hides the
# configuration written above. Keep a copy of it; the entrypoint restores
# whatever is missing from the mounted folder.
RUN cp -a /journals/.config /journals/config-defaults

# Web ui. journal-manager is already installed above, so only the web
# dependencies are fetched (from the default pip index).
COPY web /journals/web-src
RUN pip install /journals/web-src
ENV JOURNAL_MANAGER_WEB_SITE_FOLDER="/journals/site"

COPY docker/http-server/package.json /journals/http-server/package.json
RUN cd http-server && npm install
COPY docker/http-server/ /journals/http-server/

COPY docker/scripts/execution-stage /journals/scripts/execution-stage

# Fix file watcher on Mac (see: https://github.com/eradman/entr/issues/3)
ENV ENTR_INOTIFY_WORKAROUND=1

ENTRYPOINT ["scripts/execution-stage/entrypoint/entrypoint.sh"]
CMD ["scripts/execution-stage/start-script/start-script.sh"]
