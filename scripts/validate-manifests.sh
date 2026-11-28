#!/usr/bin/env bash
# Validates what each site deploys: starts at sites/<site>/app-of-apps, follows every Flux Kustomization
# (spec.path, postBuild.substitute, cluster-configuration) and validates the built paths with flux-schema.
set -euo pipefail

for tool in flux-schema yq; do
  command -v "${tool}" >/dev/null || { echo "ERROR: ${tool} not found in PATH" >&2; exit 1; }
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG="${SCRIPT_DIR}/flux-schema.yaml"
cd "${SCRIPT_DIR}/.."
WORK=$(mktemp -d /tmp/validate-manifests-XXXXXX)
trap 'rm -rf "${WORK}"' EXIT

failures=0
validated=0

validate_path() {
  local path=$1 env_file=$2 out
  if out=$(flux-schema validate "${path}" --config "${CONFIG}" --envsubst-file "${env_file}" --envsubst-strict 2>&1); then
    echo "ok    ${path}"
    validated=$((validated + 1))
  else
    echo "FAIL  ${path}"
    awk '{print "        " $0}' <<<"${out}"
    failures=$((failures + 1))
  fi
}

for site_dir in sites/*/; do
  site=$(basename "$site_dir")
  echo "site: ${site}"

  # the cluster configuration is the substituteFrom source of every Flux Kustomization
  cluster_json="${WORK}/${site}.json"
  yq eval -o=json '.data' "${site_dir}app-of-apps/cluster-configuration.yaml" >"${cluster_json}"

  : >"${WORK}/visited"
  queue=("{\"path\": \"sites/${site}/app-of-apps\", \"vars\": {}}")
  for ((i = 0; i < ${#queue[@]}; i++)); do
    entry="${queue[$i]}"
    grep -qxF -- "${entry}" "${WORK}/visited" && continue
    echo "${entry}" >>"${WORK}/visited"
    path=$(yq eval '.path' - <<<"${entry}")
    if [[ ! -d "${path}" ]]; then
      echo "FAIL  '${path}': not found"
      failures=$((failures + 1))
      continue
    fi

    # postBuild.substitute overrides the cluster configuration
    yq eval '.vars' - <<<"${entry}" >"${WORK}/vars.json"
    env_file="${WORK}/${site}-${i}.env"
    # shellcheck disable=SC2016 # yq expression
    yq eval-all -o=props '. as $item ireduce({}; . * $item)' "${cluster_json}" "${WORK}/vars.json" | sed 's/ = */=/' >"${env_file}"

    validate_path "${path}" "${env_file}"

    # other sources than this repository are fetched by Flux, not built here
    if ! children=$(flux-schema build "${path}" --envsubst-file "${env_file}" \
      | yq eval-all -o=json -I=0 'select(.apiVersion == "kustomize.toolkit.fluxcd.io/v1" and .kind == "Kustomization" and .spec.sourceRef.name == "cluster-applications") | {"path": ((.spec.path // "./") | sub("^\./"; "") | sub("/$"; "")), "vars": (.spec.postBuild.substitute // {})}' -); then
      echo "FAIL  ${path}: child discovery failed"
      failures=$((failures + 1))
      continue
    fi
    while IFS= read -r child; do
      [[ -n "${child}" ]] && queue+=("${child}")
    done <<<"${children}"
  done
done

if [[ "${failures}" -gt 0 ]]; then
  echo "failed: ${failures} path(s), ${validated} ok"
  exit 1
fi
echo "all sites valid: ${validated} paths"
