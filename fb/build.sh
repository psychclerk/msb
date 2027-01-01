#!/bin/sh
# ABasic FreeBASIC port - Linux build (logic-only tests; GUI is Windows-only).
# Requires fbc 1.10.1 on PATH.
set -e
cd "$(dirname "$0")"
mkdir -p bin
fbc -w all src/spike.bas -x bin/spike
exec ./bin/spike
