#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
    echo 'Установите Python 3.11 или новее с https://www.python.org/downloads/'
    exit 1
fi
exec python3 -X utf8 -m psyforge.studio "$@"
