#!/bin/sh
# POSIX installer for bloodgate (https://github.com/adonm/bloodgate).
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/adonm/bloodgate/main/install.sh | sh -s -- --version v0.3.1
#
# Environment variables:
#   BLOODGATE_VERSION      Release tag to install (default: latest)
#   BLOODGATE_INSTALL_DIR  Destination bin directory (default: $HOME/.local/bin)
#   BLOODGATE_SKILL_DIR    Destination skills directory (default: ${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills)
#   BLOODGATE_NO_SKILL     Set to 1 to skip installing the agent skill
#   BLOODGATE_REPO         GitHub repository (default: adonm/bloodgate)
set -eu

REPO="${BLOODGATE_REPO:-adonm/bloodgate}"
VERSION="${BLOODGATE_VERSION:-latest}"
INSTALL_DIR="${BLOODGATE_INSTALL_DIR:-${HOME}/.local/bin}"
SKILL_DIR="${BLOODGATE_SKILL_DIR:-${XDG_CONFIG_HOME:-${HOME}/.config}/opencode/skills}"
NO_SKILL="${BLOODGATE_NO_SKILL:-0}"

say() { printf '%s\n' "$*"; }
err() { printf 'bloodgate-install: %s\n' "$*" >&2; }
die() { err "$*"; exit 1; }

usage() {
  cat <<'EOF'
usage: install.sh [options]
  --version TAG     Release tag to install (e.g. v0.3.1 or latest; default: latest)
  --dir DIR         Install directory (default: $BLOODGATE_INSTALL_DIR or $HOME/.local/bin)
  --skill-dir DIR   Agent skills directory (default: ${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills)
  --no-skill        Skip installing the bloodgate agent skill (SKILL.md)
  --repo OWNER/REPO GitHub repository (default: adonm/bloodgate)
  -h, --help        Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --version)   [ $# -ge 2 ] || die "--version requires a value"; VERSION=$2; shift 2 ;;
    --dir)       [ $# -ge 2 ] || die "--dir requires a value"; INSTALL_DIR=$2; shift 2 ;;
    --skill-dir) [ $# -ge 2 ] || die "--skill-dir requires a value"; SKILL_DIR=$2; shift 2 ;;
    --no-skill)  NO_SKILL=1; shift 1 ;;
    --repo)      [ $# -ge 2 ] || die "--repo requires a value"; REPO=$2; shift 2 ;;
    -h|--help)   usage; exit 0 ;;
    *) die "unknown option: $1 (run with --help)" ;;
  esac
done

detect_target() {
  os=$(uname -s)
  arch=$(uname -m)
  case "${os} ${arch}" in
    "Linux x86_64"|"Linux amd64")   printf '%s\n' "linux-x86_64" ;;
    "Linux aarch64"|"Linux arm64")  printf '%s\n' "linux-arm64" ;;
    "Darwin arm64")                 printf '%s\n' "macos-arm64" ;;
    *) die "unsupported platform: ${os} ${arch} (supported: linux-x86_64, linux-arm64, macos-arm64)" ;;
  esac
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print tolower($1)}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print tolower($1)}'
  else
    die "neither sha256sum nor shasum found on PATH"
  fi
}

curl_fetch() {
  curl --proto '=https' --tlsv1.2 --connect-timeout 30 --max-time 300 -fsSL "$@"
}

resolve_latest_tag() {
  # Follow https://github.com/<repo>/releases/latest redirect to obtain the tag without API rate limits.
  url=$(curl --proto '=https' --tlsv1.2 --connect-timeout 30 --max-time 30 -fsSL -o /dev/null -w '%{url_effective}' "https://github.com/${REPO}/releases/latest") \
    || die "failed to resolve latest release for ${REPO}"
  tag=${url##*/}
  case "$tag" in
    v*) printf '%s\n' "$tag" ;;
    *) die "unexpected release tag from ${url}" ;;
  esac
}

TARGET=$(detect_target)
if [ "$VERSION" = "latest" ]; then
  TAG=$(resolve_latest_tag)
else
  case "$VERSION" in
    v*) TAG=$VERSION ;;
    *)  TAG="v${VERSION}" ;;
  esac
fi

ARCHIVE="bloodgate-${TAG}-${TARGET}.tar.gz"
BASE_URL="https://github.com/${REPO}/releases/download/${TAG}"

TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/bloodgate-install.XXXXXX")
trap 'rm -rf "$TMP_DIR"' EXIT HUP INT TERM

say "Downloading ${ARCHIVE} (${TAG})..."
curl_fetch -o "${TMP_DIR}/SHA256SUMS.txt" "${BASE_URL}/SHA256SUMS.txt" \
  || die "failed to download SHA256SUMS.txt from ${BASE_URL}"
curl_fetch -o "${TMP_DIR}/${ARCHIVE}" "${BASE_URL}/${ARCHIVE}" \
  || die "failed to download ${ARCHIVE} from ${BASE_URL}"

EXPECTED=$(awk -v name="$ARCHIVE" '$2 == name || $2 == "*"name {print tolower($1); exit}' "${TMP_DIR}/SHA256SUMS.txt")
[ -n "$EXPECTED" ] || die "no SHA-256 entry found for ${ARCHIVE} in SHA256SUMS.txt"
ACTUAL=$(sha256_of "${TMP_DIR}/${ARCHIVE}")
[ "$ACTUAL" = "$EXPECTED" ] || die "SHA-256 mismatch for ${ARCHIVE}: expected ${EXPECTED}, got ${ACTUAL}"

tar -xzf "${TMP_DIR}/${ARCHIVE}" -C "${TMP_DIR}"
[ -f "${TMP_DIR}/bloodgate" ] || die "archive ${ARCHIVE} did not contain bloodgate binary"

mkdir -p "$INSTALL_DIR"
install -m 0755 "${TMP_DIR}/bloodgate" "${INSTALL_DIR}/bloodgate"

INSTALLED_VER=$("${INSTALL_DIR}/bloodgate" --version 2>/dev/null || true)
say "Installed ${INSTALLED_VER:-bloodgate} (${TARGET}) to ${INSTALL_DIR}/bloodgate"

if [ "$NO_SKILL" != "1" ]; then
  if [ -f "${TMP_DIR}/skills/bloodgate/SKILL.md" ]; then
    mkdir -p "${SKILL_DIR}/bloodgate"
    install -m 0644 "${TMP_DIR}/skills/bloodgate/SKILL.md" "${SKILL_DIR}/bloodgate/SKILL.md"
    say "Installed bloodgate agent skill to ${SKILL_DIR}/bloodgate/SKILL.md"
  else
    "${INSTALL_DIR}/bloodgate" skill install --dir "${SKILL_DIR}" 2>/dev/null || true
  fi
fi

case ":${PATH}:" in
  *":${INSTALL_DIR}:"*) ;;
  *) say "Add ${INSTALL_DIR} to your PATH to run 'bloodgate' directly." ;;
esac
