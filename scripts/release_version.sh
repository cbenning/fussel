#!/usr/bin/env bash
# Print the PEP 440 package version for a release tag, or fail if the tag is not a version.
#
# Accepts X.Y.Z with an optional "v" prefix and an optional pre-release, written either the
# PEP 440 way (3.4.0rc1, 3.4.0a1, 3.4.0b2) or the SemVer way the Docker workflow also accepts
# (3.4.0-rc.1, 3.4.0-alpha.1, 3.4.0-beta.2). SemVer pre-releases are normalised to PEP 440.
#
# Usage: scripts/release_version.sh v3.4.0-rc.1   # prints 3.4.0rc1
set -euo pipefail

TAG="${1-}"
VERSION="${TAG#v}"
re='^([0-9]+\.[0-9]+\.[0-9]+)([-.]?(a|alpha|b|beta|rc)[-.]?([0-9]+))?$'

if ! [[ "$VERSION" =~ $re ]]; then
  echo "Release tag '$TAG' is not a version like 3.3.0, v3.3.0, v3.4.0rc1 or v3.4.0-rc.1" >&2
  exit 1
fi

release="${BASH_REMATCH[1]}"
pre=""
case "${BASH_REMATCH[3]}" in
  a | alpha) pre="a${BASH_REMATCH[4]}" ;;
  b | beta) pre="b${BASH_REMATCH[4]}" ;;
  rc) pre="rc${BASH_REMATCH[4]}" ;;
esac

echo "${release}${pre}"
