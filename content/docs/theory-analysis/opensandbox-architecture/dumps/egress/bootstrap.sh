#!/bin/sh

# Copyright 2025 The OpenSandbox Authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

set -e

EXECD_WATCHDOG_PID=""
LIFECYCLE_STATUS_DIR=""
LIFECYCLE_STATUS_FILE=""
LIFECYCLE_WATCHDOG_TIMEOUT_FILE=""
LIFECYCLE_WATCHDOG_READY_FILE=""

_forward_signal() {
	sig="$1"
	pid="$2"
	if [ -z "$pid" ]; then
		return
	fi
	kill "-$sig" "$pid" 2>/dev/null || true
}

_process_state() {
	if [ -r "/proc/$1/stat" ]; then
		sed -e 's/^.*) //' -e 's/ .*$//' "/proc/$1/stat" 2>/dev/null || true
	else
		ps -o stat= -p "$1" 2>/dev/null \
			| sed -n '1{s/^[[:space:]]*//; s/^\(.\).*$/\1/; p;}' \
			|| true
	fi
}

_stop_execd_watchdog() {
	if [ -n "${EXECD_WATCHDOG_PID:-}" ]; then
		if [ -n "${LIFECYCLE_WATCHDOG_READY_FILE:-}" ] \
			&& [ ! -s "$LIFECYCLE_WATCHDOG_READY_FILE" ]; then
			kill -KILL "$EXECD_WATCHDOG_PID" 2>/dev/null || true
		else
			kill -TERM "$EXECD_WATCHDOG_PID" 2>/dev/null || true
		fi
		wait "$EXECD_WATCHDOG_PID" 2>/dev/null || true
		EXECD_WATCHDOG_PID=""
	fi
}

_start_execd_watchdog() {
	_watchdog_delay="$1"
	_watchdog_message="$2"
	_watchdog_mark_timeout="${3:-1}"
	_watchdog_grace_delay="${4:-0}"
	_watchdog_signal="${5-TERM}"
	_watchdog_execd_pid="$EXECD_PID"
	_watchdog_timeout_file="${LIFECYCLE_WATCHDOG_TIMEOUT_FILE:-}"
	_watchdog_ready_file="${LIFECYCLE_WATCHDOG_READY_FILE:-}"
	_stop_execd_watchdog
	if [ "$_watchdog_mark_timeout" -eq 1 ] \
		&& [ -n "$_watchdog_timeout_file" ] \
		&& [ -s "$_watchdog_timeout_file" ]; then
		return 1
	fi
	if [ -n "$_watchdog_ready_file" ] \
		&& ! ( : > "$_watchdog_ready_file" ) 2>/dev/null; then
		return 1
	fi
	(
		# This child must never run the parent's cleanup or shutdown traps.
		trap - EXIT TERM INT
		_watchdog_cancelled=0
		_watchdog_sleep_pid=""
		_watchdog_spawning_sleep=0
		trap '_watchdog_cancelled=1; if [ -n "${_watchdog_sleep_pid:-}" ]; then kill -KILL "$_watchdog_sleep_pid" 2>/dev/null || true; elif [ "${_watchdog_spawning_sleep:-0}" -eq 0 ]; then exit 0; fi' TERM INT
		if [ -n "$_watchdog_ready_file" ] \
			&& ! printf 'ready\n' > "$_watchdog_ready_file"; then
			exit 1
		fi
		_watchdog_sleep() {
			if [ "$_watchdog_cancelled" -ne 0 ]; then
				return 1
			fi
			_watchdog_spawning_sleep=1
			sleep "$1" &
			_watchdog_sleep_pid=$!
			_watchdog_spawning_sleep=0
			if [ "$_watchdog_cancelled" -ne 0 ]; then
				kill -KILL "$_watchdog_sleep_pid" 2>/dev/null || true
			fi
			wait "$_watchdog_sleep_pid" || true
			_watchdog_sleep_pid=""
			if [ "$_watchdog_cancelled" -ne 0 ]; then
				return 1
			fi
		}
		_watchdog_sleep "$_watchdog_delay" || exit 0
		if [ "$_watchdog_grace_delay" != "0" ]; then
			_watchdog_sleep "$_watchdog_grace_delay" || exit 0
		fi
		if [ "$_watchdog_cancelled" -ne 0 ]; then
			exit 0
		fi
		if [ "$_watchdog_mark_timeout" -eq 1 ] && [ -n "$_watchdog_timeout_file" ]; then
			if ! printf 'timed-out\n' > "$_watchdog_timeout_file"; then
				_forward_signal KILL "$_watchdog_execd_pid"
				echo "error: failed to record lifecycle startup watchdog timeout" >&2 || true
				exit 1
			fi
		fi
		if [ -n "$_watchdog_message" ]; then
			echo "error: $_watchdog_message" >&2 || true
		fi
		if [ -n "$_watchdog_signal" ]; then
			_forward_signal "$_watchdog_signal" "$_watchdog_execd_pid"
		fi
		_watchdog_sleep 10 || exit 0
		_forward_signal KILL "$_watchdog_execd_pid"
	) &
	EXECD_WATCHDOG_PID=$!
	if [ -n "$_watchdog_ready_file" ]; then
		_watchdog_ready_attempts=0
		_watchdog_ready_limit=100
		_watchdog_ready_delay=0.1
		while [ ! -s "$_watchdog_ready_file" ] && [ "$_watchdog_ready_attempts" -lt "$_watchdog_ready_limit" ]; do
			_watchdog_state="$(_process_state "$EXECD_WATCHDOG_PID")"
			if [ "$_watchdog_state" = "Z" ]; then
				break
			fi
			if ! kill -0 "$EXECD_WATCHDOG_PID" 2>/dev/null; then
				break
			fi
			if ! sleep "$_watchdog_ready_delay" 2>/dev/null; then
				# POSIX sleep only requires integer operands. Keep the same
				# ten-second total bound when fractional sleep is unavailable.
				_watchdog_ready_delay=1
				_watchdog_ready_limit=10
				sleep 1
			fi
			_watchdog_ready_attempts=$((_watchdog_ready_attempts + 1))
		done
		if [ ! -s "$_watchdog_ready_file" ]; then
			kill -KILL "$EXECD_WATCHDOG_PID" 2>/dev/null || true
			wait "$EXECD_WATCHDOG_PID" 2>/dev/null || true
			EXECD_WATCHDOG_PID=""
			return 1
		fi
	fi
}

_shutdown_children() {
	sig="$1"
	_stop_execd_watchdog
	_forward_signal "$sig" "${CMD_PID:-}"
	_forward_signal "$sig" "${EXECD_PID:-}"
	if [ -n "${EXECD_PID:-}" ] && [ -n "${LIFECYCLE_STATUS_FILE:-}" ]; then
		# The signal was already forwarded above; this watchdog only bounds
		# graceful shutdown before escalating to KILL.
		if ! _start_execd_watchdog 0 "" 0 0 ""; then
			_forward_signal KILL "$EXECD_PID"
		fi
	fi
	if [ -n "${CMD_PID:-}" ]; then
		wait "$CMD_PID" 2>/dev/null || true
	fi
	if [ -n "${EXECD_PID:-}" ]; then
		wait "$EXECD_PID" 2>/dev/null || true
	fi
	_cleanup_lifecycle_status
	exit 0
}

trap '_shutdown_children TERM' TERM
trap '_shutdown_children INT' INT

# Returns 0 if the value looks like a boolean "true" (1, true, yes, on).
is_truthy() {
	case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
	1 | true | yes | on) return 0 ;;
	*) return 1 ;;
	esac
}

has_lifecycle_config() {
	# Keep this in sync with pkg/lifecycle/config.go's transport env, explicit
	# path env, and default persisted path.
	if [ -n "$(printf '%s' "${OPENSANDBOX_LIFECYCLE:-}" | tr -d '[:space:]')" ]; then
		return 0
	fi
	if [ -n "${EXECD_LIFECYCLE_CONFIG:-}" ]; then
		return 0
	fi
	if [ -n "${HOME:-}" ] && [ -e "$HOME/.execd/lifecycle.toml" ]; then
		return 0
	fi
	return 1
}

_cleanup_lifecycle_status() {
	_stop_execd_watchdog
	if [ -n "${LIFECYCLE_STATUS_FILE:-}" ]; then
		rm -f "$LIFECYCLE_STATUS_FILE"
		LIFECYCLE_STATUS_FILE=""
	fi
	if [ -n "${LIFECYCLE_WATCHDOG_TIMEOUT_FILE:-}" ]; then
		rm -f "$LIFECYCLE_WATCHDOG_TIMEOUT_FILE"
		LIFECYCLE_WATCHDOG_TIMEOUT_FILE=""
	fi
	if [ -n "${LIFECYCLE_WATCHDOG_READY_FILE:-}" ]; then
		rm -f "$LIFECYCLE_WATCHDOG_READY_FILE"
		LIFECYCLE_WATCHDOG_READY_FILE=""
	fi
	if [ -n "${LIFECYCLE_STATUS_DIR:-}" ]; then
		rmdir "$LIFECYCLE_STATUS_DIR" 2>/dev/null || true
		LIFECYCLE_STATUS_DIR=""
	fi
}

trap '_cleanup_lifecycle_status' EXIT

_sudo() {
	if [ "$(id -u)" -eq 0 ]; then
		"$@"
	elif command -v sudo >/dev/null 2>&1; then
		sudo -n "$@"
	else
		"$@"
	fi
}

# Install mitm CA into the system trust store (for non-Python programs)
# and set OPENSANDBOX_MERGED_CA to a PEM bundle containing a full root
# set + mitm CA (for env vars like REQUESTS_CA_BUNDLE that *replace*
# rather than append to the default roots).
OPENSANDBOX_MERGED_CA=""
trust_mitm_ca() {
	cert="$1"
	merged="${OPENSANDBOX_MERGED_CA_PATH:-/opt/opensandbox/merged-ca-certificates.pem}"
	# A failed update invocation is transient (watch_mitm_ca retries it);
	# missing tooling is a permanent image property and only warns.
	_trust_failed=""

	# 1) Try to install into the system trust store (best-effort).
	if command -v update-ca-certificates >/dev/null 2>&1; then
		if ! { _sudo mkdir -p /usr/local/share/ca-certificates \
			&& _sudo cp "$cert" /usr/local/share/ca-certificates/opensandbox-mitmproxy-ca.crt \
			&& _sudo update-ca-certificates; }; then
			echo "warning: update-ca-certificates failed; system trust store may not include mitm CA" >&2
			_trust_failed=1
		fi
	elif command -v update-ca-trust >/dev/null 2>&1; then
		if ! { _sudo mkdir -p /etc/pki/ca-trust/source/anchors \
			&& _sudo cp "$cert" /etc/pki/ca-trust/source/anchors/opensandbox-mitmproxy-ca.pem \
			&& { _sudo update-ca-trust extract || _sudo update-ca-trust; }; }; then
			echo "warning: update-ca-trust failed; system trust store may not include mitm CA" >&2
			_trust_failed=1
		fi
	else
		echo "warning: no system trust-store tooling found (need update-ca-certificates or update-ca-trust)" >&2
	fi

	# 2) Build a merged bundle (complete root set + mitm CA).
	#    Prefer certifi (full Mozilla root set) over system bundles which
	#    may be incomplete in minimal Docker images.
	certifi_ca=""
	if command -v python3 >/dev/null 2>&1; then
		certifi_ca="$(python3 -c 'import certifi; print(certifi.where())' 2>/dev/null)" || certifi_ca=""
	elif command -v python >/dev/null 2>&1; then
		certifi_ca="$(python -c 'import certifi; print(certifi.where())' 2>/dev/null)" || certifi_ca=""
	fi

	for candidate in \
		"$certifi_ca" \
		/etc/ssl/certs/ca-certificates.crt \
		/etc/pki/tls/certs/ca-bundle.crt \
		/etc/ssl/cert.pem \
		/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem; do
		if [ -n "$candidate" ] && [ -f "$candidate" ] && [ -s "$candidate" ]; then
			mkdir -p "$(dirname "$merged")" 2>/dev/null || true
			# Atomic replace: clients read this path concurrently via
			# REQUESTS_CA_BUNDLE/SSL_CERT_FILE and must never see a
			# truncated bundle.
			_merged_tmp="$merged.tmp.$$"
			if cat "$candidate" "$cert" > "$_merged_tmp" && mv "$_merged_tmp" "$merged"; then
				OPENSANDBOX_MERGED_CA="$merged"
				if [ -n "$_trust_failed" ]; then
					return 1
				fi
				return 0
			fi
			rm -f "$_merged_tmp" 2>/dev/null || true
			echo "warning: failed to write merged CA bundle at $merged" >&2
			_trust_failed=1
		fi
	done

	echo "warning: could not locate any CA bundle to merge with mitm CA" >&2
	if [ -n "$_trust_failed" ]; then
		return 1
	fi
	return 0
}

# Chromium/Chrome on Linux do not use only the system trust store: they also honor the per-user
# NSS database at $HOME/.pki/nssdb. Import the same mitm CA there so the browser trusts it.
# Requires certutil (e.g. Alpine: nss-tools, Debian/Ubuntu: libnss3-tools).
trust_mitm_ca_nss() {
	cert="$1"
	[ -f "$cert" ] || return 0
	if ! command -v certutil >/dev/null 2>&1; then
		echo "warning: certutil not found; Chromium/Chrome may not trust the mitm CA in NSS (install nss-tools on Alpine or libnss3-tools on Debian/Ubuntu)" >&2
		return 0
	fi
	[ -n "${HOME:-}" ] && [ -d "$HOME" ] || return 0
	pki="${HOME}/.pki/nssdb"
	if ! mkdir -p "$pki" 2>/dev/null; then
		return 0
	fi
	if [ -f "$pki/cert9.db" ]; then
		nssdb="sql:$pki"
	elif [ -f "$pki/cert8.db" ]; then
		nssdb="dbm:$pki"
	else
		nssdb="sql:$pki"
		if ! certutil -N -d "$nssdb" --empty-password 2>/dev/null; then
			[ -f "$pki/cert9.db" ] || return 0
		fi
	fi
	nick="opensandbox-mitmproxy"
	certutil -D -d "$nssdb" -n "$nick" 2>/dev/null || true
	if ! certutil -A -d "$nssdb" -n "$nick" -t "C,," -i "$cert"; then
		echo "warning: failed to import mitm CA into NSS at $pki (Chrome may still distrust); need certutil" >&2
		return 0
	fi
	return 0
}

# Import the mitm CA into every JDK trust store found on the system so that Java
# tooling (Maven, Gradle, HttpClient) trusts the credential-proxy MITM cert.
# Best-effort: missing keytool or import failure only warns, never blocks.
_jdk_import_ca() {
	jh="$1"
	cert="$2"
	kt="$jh/bin/keytool"
	[ -x "$kt" ] || return 0

	alias_name="opensandbox-mitmproxy"

	# Locate the cacerts keystore — JDK 9+ supports -cacerts flag,
	# JDK 8 and some vendors require an explicit -keystore path.
	ks=""
	if [ -f "$jh/lib/security/cacerts" ]; then
		ks="$jh/lib/security/cacerts"
	elif [ -f "$jh/jre/lib/security/cacerts" ]; then
		ks="$jh/jre/lib/security/cacerts"
	else
		return 0
	fi

	# Different JDK installations can link to the same system trust store.
	# Bound the walk so a symlink cycle cannot hang bootstrap.
	link_depth=0
	while :; do
		ks_dir="$(cd "$(dirname "$ks")" 2>/dev/null && pwd -P)" || return 0
		ks="$ks_dir/$(basename "$ks")"
		[ -L "$ks" ] || break
		[ "$link_depth" -lt 40 ] || break
		link_depth=$((link_depth + 1))
		link_target="$(readlink "$ks" 2>/dev/null)" || break
		case "$link_target" in
		/*) ks="$link_target" ;;
		*) ks="$ks_dir/$link_target" ;;
		esac
	done
	case "
${_SEEN_JDK_STORES:-}" in
	*"
$ks
"*) return 0 ;;
	esac

	# Compare certificate content, not just the alias: a rotated CA must replace
	# the old certificate. PEM normalization avoids an openssl dependency.
	if current_cert="$("$kt" -exportcert -rfc -alias "$alias_name" -keystore "$ks" -storepass changeit 2>/dev/null)"; then
		current_cert="$(printf '%s\n' "$current_cert" | sed -n '/-----BEGIN CERTIFICATE-----/,/-----END CERTIFICATE-----/p' | tr -d '[:space:]')"
		incoming_cert="$(sed -n '/-----BEGIN CERTIFICATE-----/,/-----END CERTIFICATE-----/p' "$cert" | tr -d '[:space:]')"
		if [ -n "$incoming_cert" ] && [ "$current_cert" = "$incoming_cert" ]; then
			_SEEN_JDK_STORES="${_SEEN_JDK_STORES:-}$ks
"
			return 0
		fi
		_sudo "$kt" -delete -alias "$alias_name" -keystore "$ks" -storepass changeit >/dev/null 2>&1
	elif "$kt" -list -alias "$alias_name" -keystore "$ks" -storepass changeit >/dev/null 2>&1; then
		# An alias can exist without an exportable certificate (e.g. SecretKeyEntry).
		_sudo "$kt" -delete -alias "$alias_name" -keystore "$ks" -storepass changeit >/dev/null 2>&1
	fi

	if _sudo "$kt" -importcert -noprompt -trustcacerts \
		-alias "$alias_name" \
		-file "$cert" \
		-keystore "$ks" \
		-storepass changeit >/dev/null 2>&1; then
		echo "imported mitm CA into JDK trust store at $ks"
		_SEEN_JDK_STORES="${_SEEN_JDK_STORES:-}$ks
"
	else
		echo "warning: failed to import mitm CA into $ks" >&2
	fi
}

_SEEN_JDKS=""
_try_jdk() {
	candidate="$1"
	cert="$2"
	[ -d "$candidate" ] || return 0
	# Resolve to real path for dedup (POSIX: cd + pwd -P).
	real="$(cd "$candidate" 2>/dev/null && pwd -P)" || return 0
	case " $_SEEN_JDKS " in
	*" $real "*) return 0 ;;
	esac
	_SEEN_JDKS="$_SEEN_JDKS $real"
	_jdk_import_ca "$real" "$cert"
}

trust_mitm_ca_jdk() {
	cert="$1"
	[ -f "$cert" ] || return 0
	_SEEN_JDKS=""
	_SEEN_JDK_STORES=""

	# 1) $JAVA_HOME if set.
	if [ -n "${JAVA_HOME:-}" ]; then
		_try_jdk "$JAVA_HOME" "$cert"
	fi

	# 2) Scan well-known JDK directories.
	for search_dir in /usr/lib/jvm /usr/java /opt/java; do
		if [ -d "$search_dir" ]; then
			for d in "$search_dir"/*/; do
				[ -d "$d" ] && _try_jdk "${d%/}" "$cert"
			done
		fi
	done
	# Standalone tarball installs (e.g. /opt/jdk, /opt/jdk-21).
	for d in /opt/jdk*; do
		[ -d "$d" ] && _try_jdk "$d" "$cert"
	done

	# 3) Fallback: resolve `java` on PATH to its JAVA_HOME.
	if command -v java >/dev/null 2>&1; then
		java_bin="$(command -v java)"
		# Follow symlinks (POSIX-portable loop).
		while [ -L "$java_bin" ]; do
			link_target="$(ls -l "$java_bin" 2>/dev/null | sed 's/.* -> //')"
			case "$link_target" in
			/*) java_bin="$link_target" ;;
			*) java_bin="$(dirname "$java_bin")/$link_target" ;;
			esac
		done
		# java_bin is now e.g. /usr/lib/jvm/java-17/bin/java → JAVA_HOME = grandparent
		jh_candidate="$(dirname "$(dirname "$java_bin")")"
		_try_jdk "$jh_candidate" "$cert"
	fi

	_SEEN_JDKS=""
	_SEEN_JDK_STORES=""
	return 0
}

# Content fingerprint for CA-rotation detection (sha256sum -> md5sum -> cksum).
# Empty output on failure; never errors under inherited set -e/pipefail.
_ca_fingerprint() {
	if command -v sha256sum >/dev/null 2>&1; then
		{ sha256sum "$1" 2>/dev/null || true; } | awk '{print $1}'
	elif command -v md5sum >/dev/null 2>&1; then
		{ md5sum "$1" 2>/dev/null || true; } | awk '{print $1}'
	else
		{ cksum "$1" 2>/dev/null || true; } | awk '{print $1 "-" $2}'
	fi
	return 0
}

# Wait until the exported mitm CA is safe to trust. Egress purges and
# re-exports this file on every restart (issue #1370), so a file present when
# polling starts may be stale from a previous generation: it is trusted only
# after an observed purge or content change, or after surviving a full
# unchanged stabilization window. A file seen absent at least once is fresh on
# (re)appearance and trusted immediately. An egress starting later than the
# window can still win the race; watch_mitm_ca heals that. Tunables:
# MITM_CA_WAIT_TIMEOUT (300s), MITM_CA_STABILIZE_WINDOW (15s),
# MITM_CA_POLL_INTERVAL (0.5s). Sets MITM_CA_WAIT_SECONDS; 1 on timeout.
wait_for_trustworthy_mitm_ca() {
	ca="$1"
	_wait_timeout="${MITM_CA_WAIT_TIMEOUT:-300}"
	_stabilize="${MITM_CA_STABILIZE_WINDOW:-15}"
	_poll="${MITM_CA_POLL_INTERVAL:-0.5}"
	_start="$(date +%s)"
	_deadline=$((_start + _wait_timeout))
	MITM_CA_WAIT_SECONDS=0

	_purge_seen=""
	_wait_baseline_fp=""
	while :; do
		_now="$(date +%s)"
		if [ "$_now" -ge "$_deadline" ]; then
			return 1
		fi
		if [ -f "$ca" ] && [ -s "$ca" ]; then
			_fp="$(_ca_fingerprint "$ca")"
			[ -n "$_fp" ] || _fp="<unfingerprintable>"
			if [ -n "$_purge_seen" ]; then
				# (re)appearance after a purge: fresh export
				break
			elif [ -z "$_wait_baseline_fp" ]; then
				# first sighting: start the stabilization window
				_wait_baseline_fp="$_fp"
				_baseline_since="$_now"
			elif [ "$_fp" != "$_wait_baseline_fp" ]; then
				# replaced in place: treat as fresh
				break
			elif [ $((_now - _baseline_since)) -ge "$_stabilize" ]; then
				# unch