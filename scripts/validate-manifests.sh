#!/usr/bin/env bash
# Validates what each site deploys: starts at sites/<site>/app-of-apps, follows every Flux Kustomization
# (spec.path, postBuild.substitute, cluster-configuration) and validates the built paths with flux-schema.
set -euo pipefail

for tool in flux-schema yq; do
  command -v "${tool}" >/dev/null || { echo "error: ${tool} not found in PATH" >&2; exit 1; }
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG="${SCRIPT_DIR}/flux-schema.yaml"
cd "${SCRIPT_DIR}/.."
WORK=$(mktemp -d "${TMPDIR:-/tmp}/validate-manifests-XXXXXX")
trap 'rm -rf "${WORK}"' EXIT

failures=0
validated=0

validate_path() {
  local path=$1 env_file=$2 out
  local cmd=(flux-schema validate "${path}" --config "${CONFIG}")
  if [[ -n "${env_file}" ]]; then
    cmd+=(--envsubst-file "${env_file}" --envsubst-strict)
  fi
  if out=$("${cmd[@]}" 2>&1); then
    echo "ok    ${path}"
    validated=$((validated + 1))
    return 0
  else
    echo "fail  ${path}"
    awk '{print "        " $0}' <<<"${out}"
    failures=$((failures + 1))
    return 1
  fi
}

for site_dir in sites/*/; do
  site=$(basename "${site_dir}")
  echo "site: ${site}"

  # the cluster configuration is the substituteFrom source of every Flux Kustomization
  cluster_json="${WORK}/${site}.json"
  yq eval -o=json '.data' "${site_dir}app-of-apps/cluster-configuration.yaml" >"${cluster_json}"

  : >"${WORK}/visited"
  queue=("{\"path\": \"sites/${site}/app-of-apps\", \"vars\": {}, \"no_cluster_sub\": false}")
  for ((i = 0; i < ${#queue[@]}; i++)); do
    entry="${queue[$i]}"
    grep -qxF -- "${entry}" "${WORK}/visited" && continue
    echo "${entry}" >>"${WORK}/visited"
    path=$(yq eval '.path' - <<<"${entry}")
    if [[ ! -d "${path}" ]]; then
      echo "fail  '${path}': not found"
      failures=$((failures + 1))
      continue
    fi

    no_cluster_sub=$(yq eval '.no_cluster_sub' - <<<"${entry}")
    yq eval '.vars' - <<<"${entry}" >"${WORK}/vars.json"
    env_file="${WORK}/${site}-${i}.env"

    if [[ "${no_cluster_sub}" == "true" ]]; then
      has_vars=$(yq eval 'length > 0' "${WORK}/vars.json")
      if [[ "${has_vars}" == "true" ]]; then
        yq eval -o=props '.' "${WORK}/vars.json" | sed 's/ = /=/' >"${env_file}"
      else
        env_file=""
      fi
    else
      # postBuild.substitute overrides the cluster configuration
      # shellcheck disable=SC2016 # yq expression
      yq eval-all -o=props '. as $item ireduce({}; . * $item)' "${cluster_json}" "${WORK}/vars.json" | sed 's/ = /=/' >"${env_file}"
    fi

    if ! validate_path "${path}" "${env_file}"; then
      continue
    fi

    # other sources than this repository are fetched by Flux, not built here
    build_cmd=(flux-schema build "${path}")
    if [[ -n "${env_file}" ]]; then
      build_cmd+=(--envsubst-file "${env_file}")
    fi
    if ! children=$("${build_cmd[@]}" \
      | yq eval-all -o=json -I=0 'select(.apiVersion == "kustomize.toolkit.fluxcd.io/v1" and .kind == "Kustomization" and .spec.sourceRef.name == "cluster-applications") | {"path": ((.spec.path // "./") | sub("^\./"; "") | sub("/$"; "")), "vars": (.spec.postBuild.substitute // {}), "no_cluster_sub": ((.metadata.labels["substitution.flux.home.arpa/disabled"] // "false") == "true")}' -); then
      echo "fail  ${path}: child discovery failed"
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
