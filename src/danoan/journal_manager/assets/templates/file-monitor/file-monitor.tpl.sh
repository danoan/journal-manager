#! /usr/bin/env bash

SCRIPT_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

function handler_signal_int() {
	echo "Exiting file-monitor"
	exit 0
}

trap handler_signal_int SIGINT

# entr exits with status 2 when the directory contents change. Re-scan
# the journal roots on every such exit, including empty directories so
# that additions inside them are detected too.
while true; do
	echo "Refreshing monitored paths"
	{
{% for journal_files_folder in data.journals_files_folder %}
		find "{{journal_files_folder}}" -type f -o -type d
{% endfor %}
		:
	} | entr -n -d -p "${SCRIPT_PATH}/file-monitor-action.sh" /_
	STATUS=$?
	if [[ ${STATUS} -ne 2 ]]; then
		exit "${STATUS}"
	fi
done
