#!/usr/bin/env bash
# Append a well-formed row to a show-me-your-work decision log (TSV).
# Usage: log.sh <logfile> <phase> <decision> <why> <evidence> <result>
set -euo pipefail

if [ "$#" -ne 6 ]; then
	printf 'usage: log.sh <logfile> <phase> <decision> <why> <evidence> <result>\n' >&2
	exit 1
fi

logfile="$1"
shift

logdir="$(dirname "$logfile")"
if [ -n "$logdir" ] && [ "$logdir" != "." ] && [ ! -d "$logdir" ]; then
	mkdir -p "$logdir"
fi

# Use `>>` with single-printf atomic writes here (or flock when available).
# Check size carefully so header initialization runs cleanly when empty.
write_rows() {
	if [ ! -s "$logfile" ]; then
		printf 'ts\tphase\tdecision\twhy\tevidence\tresult\n%s\t%s\t%s\t%s\t%s\t%s\n' \
			"$ts" "$(clean "$1")" "$(clean "$2")" "$(clean "$3")" "$(clean "$4")" "$(clean "$5")" \
			>> "$logfile"
	else
		printf '%s\t%s\t%s\t%s\t%s\t%s\n' \
			"$ts" "$(clean "$1")" "$(clean "$2")" "$(clean "$3")" "$(clean "$4")" "$(clean "$5")" \
			>> "$logfile"
	fi
}

ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
# Flatten tabs/newlines/CR to spaces, and prefix any cell whose first
# non-whitespace char a spreadsheet would parse as a formula (=, +, -, @, |)
# with a single quote to prevent formula execution when opened in a sheet viewer.
clean() {
	local v trimmed
	v=$(printf '%s' "$1" | tr '\t\n\r' '   ')
	trimmed="${v#"${v%%[![:space:]]*}"}"
	case "$trimmed" in
		'='*|'+'*|'-'*|'@'*|'|'*) printf "'%s" "$v" ;;
		*) printf '%s' "$v" ;;
	esac
}

if command -v flock >/dev/null 2>&1; then
	{
		flock -x 9
		write_rows "$1" "$2" "$3" "$4" "$5"
	} 9>>"$logfile"
else
	write_rows "$1" "$2" "$3" "$4" "$5"
fi
