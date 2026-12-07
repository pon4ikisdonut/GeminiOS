#!/usr/bin/env bash
# Only create a NEW release for an existing, matching source tag. Never replace assets.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(sed -n 's/^VERSION_ID="\(.*\)"/\1/p' config/os-release)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
tag="v$version"
iso="out/GeminiOS-$version-NetInstall-x86_64.iso"
notes=${1:?Pass a path to the release notes}
[[ -s "$notes" ]]
[[ $(git rev-parse "$tag^{commit}") == "$(git rev-parse HEAD)" ]]
git diff --exit-code HEAD -- config src build.sh tools tests
python3 tests/verify_iso.py --iso "$iso"
(cd out && sha256sum -c "$(basename "$iso").sha256")
gh release create "$tag" "$iso" "$iso.sha256" --verify-tag \
  --title "GeminiOS $version «Aurora» · NetInstall" --notes-file "$notes"
