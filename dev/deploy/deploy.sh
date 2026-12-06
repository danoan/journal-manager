#! /usr/bin/env bash
set -euo pipefail

# Publish the package to the private index and trigger the service deploy.
#
#   usage: deploy.sh [test|production] [start|stop]
#
# Required environment:
#   PIP_UPLOAD_URL   upload url of the private index (used by twine)
#   DEPLOY_HOST      ssh target of the server, e.g. user@host
#   DEPLOY_SCRIPT    path of the service's scripts/deploy.sh on the server
# Optional environment:
#   SSH_PORT         default 22
#   SKIP_UPLOAD      set to 1 to skip the package upload. Use it when the
#                    service builds journal-manager from source
#                    (JM_INSTALL_FROM=source in its .env).
#
# Bumping the version in pyproject.toml and tagging the release are manual.
# The service picks up the new version through JM_VERSION / JM_REF in its .env.

SCRIPT_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_PATH="${SCRIPT_PATH%journal-manager*}journal-manager"

BUILD_MODE="${1:-test}"     # test or production
DEPLOY_ACTION="${2:-start}" # start or stop

: "${DEPLOY_HOST:?DEPLOY_HOST is required}"
: "${DEPLOY_SCRIPT:?DEPLOY_SCRIPT is required}"
SSH_PORT="${SSH_PORT:-22}"

pushd "${PROJECT_PATH}" >/dev/null

source .venv/bin/activate

if [[ "${DEPLOY_ACTION}" = "start" && "${SKIP_UPLOAD:-0}" != "1" ]]; then
    : "${PIP_UPLOAD_URL:?PIP_UPLOAD_URL is required}"
    command -v twine >/dev/null || { echo "twine is not installed in .venv (pip install twine)."; exit 1; }

    bash "dev/clean/clean.sh"
    bash "dev/extract-sdist/extract-sdist.sh"

    echo "Uploading package to ${PIP_UPLOAD_URL}"
    twine upload --repository-url "${PIP_UPLOAD_URL}" dev/extract-sdist/output/dist/*
fi

ssh -p "${SSH_PORT}" "${DEPLOY_HOST}" "export PATH=\$PATH:/usr/local/bin; ${DEPLOY_SCRIPT} ${BUILD_MODE} ${DEPLOY_ACTION}"
popd >/dev/null
