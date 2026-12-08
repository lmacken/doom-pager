#!/bin/bash
#
# setup.sh - one-time setup for tests/run: the podman images it runs in
# (rootless; nothing is installed on the host). tools/setup.sh makes them,
# with the image that building uses; this is the same thing under the name
# the tests' notes know.
#
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../tools/setup.sh" "$@"
