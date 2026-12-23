#!/usr/bin/env bash
# Explicit checks also work when the caller invokes these functions inside `if`.
preserve_failed_outputs() {
  # Keep unverified images away from the validated OUT_DIR and Release globs.
  [ -f "$DIAG_DIR/compile.ok" ] || return 0
  local binary="$SRC_DIR/bin/targets/airoha/$SOC" file
  mkdir -p "$DIAG_DIR/unverified-images"
  for file in "$binary"/*.itb "$binary"/*.manifest "$binary/profiles.json" "$binary/sha256sums"; do
    if [ -f "$file" ]; then cp "$file" "$DIAG_DIR/unverified-images/" || return; fi
  done
  if [ -f "$SRC_DIR/files/etc/ponwrt-version" ]; then
    cp "$SRC_DIR/files/etc/ponwrt-version" "$DIAG_DIR/unverified-images/"
  fi
  printf '%s\n' 'Collection or validation failed. These images are diagnostic evidence, not approved firmware.' \
    > "$DIAG_DIR/unverified-images/README.txt"
}

logged_make() {
  local name="$1"
  shift
  local -a statuses
  if make "$@" 2>&1 | tee "$DIAG_DIR/$name.log"; then
    return 0
  else
    statuses=("${PIPESTATUS[@]}")
    printf 'make_exit=%s tee_exit=%s\n' "${statuses[0]}" "${statuses[1]}" >> "$DIAG_DIR/$name.status"
    if (( statuses[0] != 0 )); then return "${statuses[0]}"; fi
    return "${statuses[1]}"
  fi
}

# Let Rust bootstrap use its cache and retry the real download first.
# Only a failed LLVM download warrants reconfiguring the Rust host build.
build_world() {
  local mode rc recipe=feeds/packages/lang/rust/Makefile
  for mode in parallel serial; do
    local jobs=1
    if [[ "$mode" == parallel ]]; then jobs="$NJOBS"; fi
    if logged_make "world-$mode" -j"$jobs" V=s; then
      return 0
    else
      rc=$?
    fi
    if grep -Fq 'ERROR: failed to download llvm from ci' "$DIAG_DIR/world-$mode.log"; then
      echo 'Rust CI LLVM unavailable. Rebuilding only the Rust host toolchain from source before resuming world.'
      grep -Fq -- '--set=llvm.download-ci-llvm=true' "$recipe" || return "$rc"
      sed -i 's/--set=llvm[.]download-ci-llvm=true/--set=llvm.download-ci-llvm=false/' "$recipe" || return
      grep -Fq -- '--set=llvm.download-ci-llvm=false' "$recipe" || return "$rc"
      logged_make rust-host-clean -j1 V=s package/feeds/packages/rust/host/clean || return
      run_make world-local-llvm
      return $?
    fi
  done
  return "$rc"
}

run_make() {
  local phase="$1" rc
  shift
  if logged_make "$phase-parallel" -j"$NJOBS" V=s "$@"; then
    return 0
  else
    rc=$?
    printf '\nParallel %s failed (exit %s); retrying once with -j1 V=s, without cleaning.\n' "$phase" "$rc"
  fi
  # No grep and no clean: unknown errors and target/linux always reach diagnosis.
  if logged_make "$phase-serial" -j1 V=s "$@"; then
    return 0
  else
    rc=$?
    printf 'Detailed %s failed (exit %s). See %s/%s-serial.log\n' "$phase" "$rc" "$DIAG_DIR" "$phase"
    return "$rc"
  fi
}
