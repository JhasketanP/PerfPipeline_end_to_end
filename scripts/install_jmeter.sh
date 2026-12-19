#!/usr/bin/env bash
# For Linux CI agents. Java must already be installed.
set -euo pipefail
destination="${1:?Usage: install_jmeter.sh TARGET_DIRECTORY}"
mkdir -p "$destination"
destination="$(cd "$destination" && pwd)"
version=5.6.3
archive="apache-jmeter-$version.tgz"
curl --fail --silent --show-error --location --retry 3 --connect-timeout 20 \
  "https://archive.apache.org/dist/jmeter/binaries/$archive" -o "$destination/$archive"
# Pin the checksum of the published Apache release for repeatable downloads.
echo "5978a1a35edb5a7d428e270564ff49d2b1b257a65e17a759d259a9283fc17093e522fe46f474a043864aea6910683486340706d745fcdf3db1505fd71e689083  $destination/$archive" | sha512sum --check
tar -xzf "$destination/$archive" -C "$destination"
rm "$destination/$archive"
