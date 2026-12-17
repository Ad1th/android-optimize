#!/usr/bin/env bash
run_state() {
  local script_dir=$1
  shift
  exec python3 -I "$script_dir/lib/state.py" "$@"
}
