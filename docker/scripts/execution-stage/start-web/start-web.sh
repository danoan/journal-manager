#! /usr/bin/env bash

# Start the journal-manager web ui. It must run in a container that shares
# the journals, site and configuration folders with the other services.

exec jm-web --host 0.0.0.0 --port "${JM_WEB_PORT:-8000}"
