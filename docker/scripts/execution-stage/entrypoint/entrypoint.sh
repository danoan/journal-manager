#! /usr/bin/env bash
set -euo pipefail

# Seed the journal-manager configuration and run the given command.
#
# /journals/.config is usually a folder mounted from the host. The defaults
# produced by `jm setup init` at image build time are kept in
# /journals/config-defaults. Files that are missing in the mounted folder are
# copied from there. Existing files (e.g. journal_data.toml, which holds the
# registered journals) are never overwritten.

DEFAULTS_FOLDER="/journals/config-defaults"
CONFIG_FOLDER="/journals/.config"

mkdir -p "${CONFIG_FOLDER}"

# Not `cp -rn`: the busybox version skips everything when the destination
# folder already exists, which is always the case for a mounted folder.
while IFS= read -r -d '' file
do
    relative_path="${file#./}"
    destination="${CONFIG_FOLDER}/${relative_path}"
    if [[ ! -e "${destination}" ]]
    then
        mkdir -p "$(dirname "${destination}")"
        cp "${DEFAULTS_FOLDER}/${relative_path}" "${destination}"
    fi
done < <(cd "${DEFAULTS_FOLDER}" && find . -type f -print0)

exec "$@"
