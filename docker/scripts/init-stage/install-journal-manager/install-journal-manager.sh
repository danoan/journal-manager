#! /usr/bin/env bash
set -euo pipefail

# Required environment (passed as docker build args):
#   JM_VERSION        journal-manager version to install
#   PIP_INDEX_URL     private index that hosts journal-manager
#   PIP_TRUSTED_HOST  host of the private index (optional, needed for http)
# The public PyPI is used as an extra index so that dependencies resolve.

: "${JM_VERSION:?JM_VERSION is required}"
: "${PIP_INDEX_URL:?PIP_INDEX_URL is required}"

PIP_ARGS=(--index-url "${PIP_INDEX_URL}" --extra-index-url "https://pypi.org/simple")
if [[ -n "${PIP_TRUSTED_HOST:-}" ]]
then
    PIP_ARGS+=(--trusted-host "${PIP_TRUSTED_HOST}")
fi

pip install "${PIP_ARGS[@]}" "journal-manager==${JM_VERSION}"

# During the building of the docker image, the paths are relative to workdir.
# Absolute paths are used below because those are stored and used later
# by the journal-manager app.

echo "Initializing journal-manager"
jm setup init --default-journal-folder "/journals/journals-files" --default-template-folder "/journals/templates" --default-text-editor "vim"
jm template register quick-notes "/journals/templates-temp/quick-notes"
rm -rf "/journals/templates-temp"
