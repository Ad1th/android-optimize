#!/usr/bin/env bash
run_android_optimize() {
  local script_dir=$1
  shift
  # shellcheck source=scripts/lib/catalog.sh
  source "$script_dir/lib/catalog.sh"
  # shellcheck source=scripts/lib/preflight.sh
  source "$script_dir/lib/preflight.sh"
  # shellcheck source=scripts/lib/device.sh
  source "$script_dir/lib/device.sh"

  export LC_ALL=C
  umask 077
  require_python
  run_state "$script_dir" "$(catalog_path "$script_dir")" "$@"
}
