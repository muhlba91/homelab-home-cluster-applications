#!/usr/bin/env bash
# regenerates snmp.yml from pinned standard and MikroTik MIBs using snmp-generator
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# renovate: datasource=github-releases packageName=librenms/librenms
LIBRENMS_VERSION="26.12.0"
# updated manually (no upstream Renovate datasource for MikroTik MIB URLs)
MIKROTIK_VERSION="7.22.1"
# renovate: datasource=docker packageName=prom/snmp-generator
SNMP_GENERATOR_VERSION="v0.31.0"

# clean up old MIBs and create directory for new ones
rm -rf mibs
mkdir -p mibs

# standard MIBs
for mib in \
  SNMPv2-SMI \
  SNMPv2-TC \
  INET-ADDRESS-MIB \
  SNMPv2-MIB \
  IF-MIB \
  IANAifType-MIB \
  HOST-RESOURCES-MIB \
  HOST-RESOURCES-TYPES; do
  wget -P mibs/ "https://raw.githubusercontent.com/librenms/librenms/${LIBRENMS_VERSION}/mibs/${mib}"
done

# MikroTik MIBs
wget -P mibs/ "https://download.mikrotik.com/routeros/${MIKROTIK_VERSION}/mikrotik.mib"

# generate snmp.yml
podman run --rm -v "${PWD}:/opt/" "prom/snmp-generator:${SNMP_GENERATOR_VERSION}" generate
