#!/usr/bin/env bash
require_python() {
  if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'Python 3.9 or newer is required.' >&2
    exit 3
  fi
}
