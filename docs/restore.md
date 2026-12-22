# Restore Runbook

How data comes back after data loss or on a fresh cluster. Git holds every manifest; the mechanisms below restore **data**.

- **CloudNativePG** (immich, mealie, litellm, librechat RAG, Home Assistant): barman-cloud WAL and daily base backup. [Restoring PostgreSQL Databases](#restoring-postgresql-databases-automatic).
- **Percona MongoDB** (librechat, omada-controller): PBM logical backup, daily. [Restoring MongoDB Databases](#restoring-mongodb-databases-manual).
- **App PVCs** (immich `data`, mealie `data`, influxdb, grafana, `home-assistant-rethink` `data`, omada-controller `data`): Velero kopia file-system backup, daily. [Restoring Application Volumes](#restoring-application-volumes-manual).
- **Home Assistant, Z-Wave JS UI, Ring MQTT**: S3 backup via `CronJob`, `initContainer` and `Job`. [Restoring the Home Assistant Stack](#restoring-the-home-assistant-stack-automatic).

> [!CAUTION]
> Archiving from a restore test into the same CNPG `ObjectStore` and `serverName` mixes the test's WAL and history files into the production archive.
> Always point restore tests at a separate `ObjectStore` or S3 path.

## Prerequisites

- `kubectl` configured against the target cluster
- `flux` CLI (for suspending and resuming Kustomizations and HelmReleases)
- `velero` CLI (for volume restores)
- `aws` CLI with Scaleway S3 credentials (for cold-cluster MongoDB backup listing)

Placeholders used below:

- `<app>`: the Flux Kustomization and HelmRelease name (for example `mealie`, `immich`, `home-assistant-rethink`)
- `<namespace>`: the Kubernetes namespace where the app runs (usually matches `<app>`)
- `<site>`: the site name from `cluster-configuration.yaml` (for example `vie`)
- `<date>`: a suffix for backup and restore names (for example `20261224`)

---

## Backing Up Before a Wipe

The scheduled backups run once a day; only PostgreSQL archives continuously. Take fresh backups right before the wipe, in this order. The apps keep writing until step 4 stops them, so do steps 2 and 3 as late as possible:

> [!CAUTION]
> The wipe destroys every volume without a backup: opsbot, Gatus, EMQX, Meilisearch, Ollama, VictoriaMetrics, VictoriaLogs, Trivy and the Immich machine learning cache.
> Copy anything to keep off the cluster first.

1. Stop uploads to Immich: pause the phone and desktop sync, then suspend Flux and stop Samba:

   ```bash
   # suspend flux and stop samba
   flux suspend ks immich
   flux suspend ks immich-extensions
   flux suspend hr immich
   kubectl scale deployment/immich-samba-daniel deployment/immich-samba-kasia -n immich --replicas=0
   ```

1. Back up the application volumes; the apps keep running, because the file-system backup reads volumes through their pods:

   ```bash
   # run each schedule once and wait for it
   for schedule in grafana home-assistant-rethink immich influxdb mealie omada-controller; do
     velero backup create "$schedule-pre-wipe-<date>" --from-schedule "$schedule" --wait
   done
   ```

1. Upload the Home Assistant, Z-Wave JS UI and Ring MQTT state to S3. The Home Assistant script uploads while `secrets.yaml` exists in the data directory and restores only into an empty one, so it is safe on the running pod:

   ```bash
   # upload the home assistant state from the running pod
   kubectl exec -n home-assistant-home-assistant home-assistant-home-assistant-main-0 -c home-assistant -- /scripts/backup_restore.sh

   # start the z-wave and ring mqtt backup jobs and wait for them
   kubectl create job -n home-assistant-zwave --from=cronjob/home-assistant-zwave-backup pre-wipe-<date>
   kubectl create job -n home-assistant-ring-mqtt --from=cronjob/home-assistant-ring-mqtt-backup pre-wipe-<date>
   kubectl wait -n home-assistant-zwave --for=condition=complete job/pre-wipe-<date> --timeout=10m
   kubectl wait -n home-assistant-ring-mqtt --for=condition=complete job/pre-wipe-<date> --timeout=10m
   ```

1. Stop the apps which write to a database:

   ```bash
   # stop flux from scaling the apps up again
   for app in home-assistant-home-assistant librechat litellm mealie; do
     flux suspend ks "$app"
     flux suspend ks "$app-extensions"
     flux suspend hr "$app"
   done

   # scale the apps to zero
   kubectl scale statefulset/home-assistant-home-assistant-main -n home-assistant-home-assistant --replicas=0
   kubectl scale deployment/immich-main -n immich --replicas=0
   kubectl scale deployment/librechat-main deployment/librechat-rag-api -n librechat --replicas=0
   kubectl scale deployment/litellm -n litellm --replicas=0
   kubectl scale deployment/mealie-main -n mealie --replicas=0
   ```

1. Back up both MongoDB clusters:

   ```bash
   # create a backup per cluster and wait until it is ready
   for app in librechat omada-controller; do
     kubectl apply -f - <<EOF
   apiVersion: psmdb.percona.com/v1
   kind: PerconaServerMongoDBBackup
   metadata:
     name: pre-wipe-<date>
     namespace: $app
   spec:
     clusterName: $app-mongodb
     storageName: scaleway
     type: logical
   EOF
     kubectl wait -n "$app" --for=jsonpath='{.status.state}'=ready perconaservermongodbbackup/pre-wipe-<date> --timeout=10m
   done
   ```

1. Archive the last WAL segment of each PostgreSQL cluster; `last_archived_wal` has to reach the printed segment:

   ```bash
   # switch the segment, then print the last archived one
   for db in home-assistant-home-assistant/home-assistant immich/immich librechat/librechat litellm/litellm mealie/mealie; do
     pod="${db#*/}-postgresql-1"
     echo "$pod"
     kubectl exec -n "${db%/*}" "$pod" -c postgres -- psql -Atc "select pg_walfile_name(pg_switch_wal())"
     sleep 10
     kubectl exec -n "${db%/*}" "$pod" -c postgres -- psql -Atc "select last_archived_wal from pg_stat_archiver"
   done
   ```

1. Check that every backup completed (`Completed` for Velero, `ready` for Percona), note the start time of each, then wipe the cluster:

   ```bash
   # both list the new backups with their state
   velero backup get | grep pre-wipe-<date>
   kubectl get perconaservermongodbbackups -A | grep pre-wipe-<date>
   ```

**Attention**: restore from these backups, not from a later scheduled Velero or Percona one, which holds the empty volumes and databases of the new cluster. Velero deletes them after 7 days (Immich: 14 days).

If the wipe is postponed, start the apps again:

```bash
# scale the apps back up
kubectl scale statefulset/home-assistant-home-assistant-main -n home-assistant-home-assistant --replicas=1
kubectl scale deployment/immich-main deployment/immich-samba-daniel deployment/immich-samba-kasia -n immich --replicas=1
kubectl scale deployment/librechat-main deployment/librechat-rag-api -n librechat --replicas=1
kubectl scale deployment/litellm -n litellm --replicas=1
kubectl scale deployment/mealie-main -n mealie --replicas=1

# resume flux
for app in home-assistant-home-assistant immich librechat litellm mealie; do
  flux resume hr "$app"
  flux resume ks "$app"
  flux resume ks "$app-extensions"
done
```

---

## Restoring PostgreSQL Databases (Automatic)

Each backed-up `Cluster` bootstraps with `bootstrap.recovery` from its own `ObjectStore` (`<app>-postgresql-scaleway`). Recreating the `Cluster` (e.g. on a fresh cluster) restores it to the latest archived WAL without manual steps.

- The commented `initdb` block in each `postgresql.yaml` shows how to bootstrap a **fully empty** database instead; only use it when no backup should be restored.
- `bootstrap` is only evaluated when the cluster is created; changing it on a running cluster has no effect.
- Credentials come from Vault via `managed.roles`, so app secrets stay valid across restores.
- Home Assistant has no Vault credential: recovery recreates the CNPG-generated `home-assistant-postgresql-app` secret and resets the owner's password to it.

## Restoring MongoDB Databases (Manual)

PBM writes logical backups to the `scaleway` storage of `librechat-mongodb` and `omada-controller-mongodb`. The operator's users secret (`*-mongodb-secrets`) comes from Vault, so restored system users match. A restore replaces the current databases of `<app>-mongodb`.

1. List available backups in the target namespace and pick the backup name to restore:

   ```bash
   kubectl get perconaservermongodbbackups -n <namespace>
   ```

2. Apply a `PerconaServerMongoDBRestore` pointing at the cluster and the backup:

   ```yaml
   apiVersion: psmdb.percona.com/v1
   kind: PerconaServerMongoDBRestore
   metadata:
     name: restore-<date>
     namespace: <namespace>
   spec:
     clusterName: <app>-mongodb
     backupName: <backup-name>
   ```

3. Watch the restore until its state is ready, then verify the app:

   ```bash
   kubectl get perconaservermongodbrestores -n <namespace> -w
   ```

On a fresh cluster the backup objects do not exist yet:

1. Wait until `<app>-mongodb` is ready and the `percona-mongodb-backup-credentials` secret exists; both come from `<app>-extensions`.

2. Pick the backup folder (named after its UTC start time) that matches the pre-wipe backup, not a later one, under the storage's prefix:

   ```bash
   aws --endpoint-url https://s3.fr-par.scw.cloud s3 ls \
     s3://<backup-bucket>/cluster/<site>/<app>-mongodb/
   ```

3. Apply the restore with `backupSource` instead of `backupName`:

   ```yaml
   apiVersion: psmdb.percona.com/v1
   kind: PerconaServerMongoDBRestore
   metadata:
     name: restore-<date>
     namespace: <namespace>
   spec:
     clusterName: <app>-mongodb
     storageName: scaleway
     backupSource:
       type: logical
       destination: s3://<backup-bucket>/cluster/<site>/<app>-mongodb/<folder>
   ```

4. Watch the restore until its state is ready, then verify the app:

   ```bash
   kubectl get perconaservermongodbrestores -n <namespace> -w
   ```

## Restoring Application Volumes (Manual)

Schedules live in [`sites/vie/core/velero/schedules/`](../sites/vie/core/velero/schedules/). Only pods annotated with `backup.velero.io/backup-volumes` have their volume data backed up. Other PVCs in the namespace (e.g. CNPG) are included as empty objects, so always restore with a selector.

1. Suspend Flux reconciliation for the app's Kustomizations and HelmRelease (all `HelmRelease` objects live in `flux-system`) so Flux does not recreate the workload or PVC during the restore:

   ```bash
   # suspend kustomizations
   flux suspend ks <app>
   flux suspend ks <app>-extensions

   # suspend helmrelease
   flux suspend hr <app>
   ```

2. Scale every workload mounting the target PVC to 0 so the PVC is detached. For multi-controller apps such as `immich`, scale all controllers that mount the volume (`immich-main`, `immich-samba-daniel` and `immich-samba-kasia`):

   ```bash
   kubectl scale <kind>/<workload> -n <namespace> --replicas=0
   ```

3. Delete the target PVC once all pods mounting it have terminated. This deletes the volume and its data (reclaim policy `Delete`), so check first that `velero backup describe <backup>` shows `Completed`:

   ```bash
   kubectl delete pvc <pvc-name> -n <namespace>
   ```

4. Create a named restore covering only the app's volume and wait for it to complete:

   ```bash
   velero restore create <app>-restore-<date> --from-backup <backup> \
     --include-resources persistentvolumeclaims,persistentvolumes,pods \
     --selector <app-pod-labels> \
     --wait
   ```

5. Delete the restored standalone pod so the controller can reattach the restored PVC:

   ```bash
   kubectl delete pod <restored-pod> -n <namespace>
   ```

6. Scale each workload back to its original replica count:

   ```bash
   kubectl scale <kind>/<workload> -n <namespace> --replicas=<replicas>
   ```

7. Resume Flux reconciliation to restore desired state:

   ```bash
   # resume helmrelease
   flux resume hr <app>

   # resume kustomizations
   flux resume ks <app>
   flux resume ks <app>-extensions
   ```

## Restoring the Home Assistant Stack (Automatic)

See [`README.md`](../README.md#home-assistant-backup). A fresh (empty) instance restores itself from S3.

- **Z-Wave JS UI**: the `zwave-js-restore` `Job` runs once when the extensions are first applied and restores from S3 immediately. The daily `home-assistant-zwave-backup` `CronJob` runs the same script and also restores whenever authentication is still disabled (i.e. a fresh instance).
