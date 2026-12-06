#! /usr/bin/env bash
set -euo pipefail

# Required environment (passed as docker build args):
#   JM_INSTALL_FROM   "index" (default) or "source"
# With "index":
#   JM_VERSION        journal-manager version to install
#   PIP_INDEX_URL     private index that hosts journal-manager
#   PIP_TRUSTED_HOST  host of the private index (optional, needed for http)
#   The public PyPI is used as an extra index so that dependencies resolve.
# With "source", journal-manager is built from the source code copied to
# JM_SOURCE_DIR and the dependencies are taken from the default pip index.

JM_SOURCE_DIR="/journals/journal-manager-src"

case "${JM_INSTALL_FROM:-index}" in
    index)
        : "${JM_VERSION:?JM_VERSION is required}"
        : "${PIP_INDEX_URL:?PIP_INDEX_URL is required}"

        PIP_ARGS=(--index-url "${PIP_INDEX_URL}" --extra-index-url "https://pypi.org/simple")
        if [[ -n "${PIP_TRUSTED_HOST:-}" ]]
        then
            PIP_ARGS+=(--trusted-host "${PIP_TRUSTED_HOST}")
        fi

        pip install "${PIP_ARGS[@]}" "journal-manager==${JM_VERSION}"
        ;;
    source)
        pip install "${JM_SOURCE_DIR}"
        ;;
    *)
        echo "JM_INSTALL_FROM must be index or source, got: ${JM_INSTALL_FROM}" >&2
        exit 1
        ;;
esac

# During the building of the docker image, the paths are relative to workdir.
# Absolute paths are used below because those are stored and used later
# by the journal-manager app.

echo "Initializing journal-manager"
jm setup init --default-journal-folder "/journals/journals-files" --default-template-folder "/journals/templates" --default-text-editor "vim"
jm template register quick-notes "/journals/templates-temp/quick-notes"
rm -rf "/journals/templates-temp"
