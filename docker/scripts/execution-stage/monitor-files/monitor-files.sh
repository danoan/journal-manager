#! /usr/bin/env bash

SCRIPT_PATH="$( cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_PATH="${SCRIPT_PATH%/journals/*}/journals"

JOURNALS_FILES="${PROJECT_PATH}/journals-files"
CHECK_INTERVAL="${NEW_JOURNALS_CHECK_INTERVAL:-5}"

list_journal_folders() {
    find "${JOURNALS_FILES}" -mindepth 1 -maxdepth 1 -type d | sort
}

# entr only watches the files that existed when it started and it does not
# exit when a new folder is created. Journals created later (e.g. from the
# web ui) would not be rebuilt on edition. To handle that, the list of
# journal folders is polled and entr is stopped whenever it changes. The
# loop then builds the index page again and restarts entr, which now watches
# the new journal.
while true
do
    echo "Directory has changed. Building index page."
    "${PROJECT_PATH}/scripts/execution-stage/build-index-page/build-index-page.sh"

    journal_folders="$(list_journal_folders)"

    find "${JOURNALS_FILES}" -type f | entr -n -d "${PROJECT_PATH}/scripts/execution-stage/rebuild-modified-journals/rebuild-modified-journals.sh" /_ &
    entr_pid=$!

    while kill -0 "${entr_pid}" 2>/dev/null
    do
        sleep "${CHECK_INTERVAL}"
        if [[ "$(list_journal_folders)" != "${journal_folders}" ]]
        then
            echo "A journal folder was added or removed. Restarting the file monitor."
            kill "${entr_pid}" 2>/dev/null
            break
        fi
    done

    wait "${entr_pid}" 2>/dev/null
done
