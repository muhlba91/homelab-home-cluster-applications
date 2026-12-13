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

---

## Restoring PostgreSQL Databases (Automatic)

Each backed-up `Cluster` bootstraps with `bootstrap.recovery` from its own `ObjectStore` (`<app>-postgresql-scaleway`). Recreating the `Cluster` (e.g. on a fresh cluster) restores it to the latest archived WAL without manual steps.

- The commented `initdb` block in each `postgresql.yaml` shows how to bootstrap a **fully empty** database instead; only use it when no backup should be restored.
- `bootstrap` is only evaluated when the cluster is created; changing it on a running cluster has no effect.
- Credentials come from Vault via `managed.roles`, so app secrets stay valid across restores.
- Home Assistant has no Vault credential: recovery recreates the CNPG-generated `home-assistant-postgresql-app` secret and resets the owner's password to it.

## Restoring MongoDB Databases (Manual)

PBM writes logical backups to the `scaleway` storage of `librechat-mongodb` and `omada-controller-mongodb`. The operator's users secret (`*-mongodb-secrets`) comes from Vault, so restored system users match.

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

2. Pick the newest backup folder (named after its UTC start time) under the storage's prefix:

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
   flux suspend ks <app> <app>-extensions

   # suspend helmrelease
   flux suspend hr <app>
   ```

2. Scale every workload mounting the target PVC to 0 so the PVC is detached. For multi-controller apps such as `immich`, scale all controllers that mount the volume (`immich-main`, `immich-samba-daniel` and `immich-samba-kasia`):

   ```bash
   kubectl scale <kind>/<workload> -n <namespace> --replicas=0
   ```

3. Delete the target PVC once all pods mounting it have terminated:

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
   flux resume ks <app> <app>-extensions
   ```

## Restoring the Home Assistant Stack (Automatic)

See [`README.md`](../README.md#home-assistant-backup). A fresh (empty) instance restores itself from S3.

- **Z-Wave JS UI**: the `zwave-js-restore` `Job` runs once when the extensions are first applied and restores from S3 immediately. The daily `home-assistant-zwave-backup` `CronJob` runs the same script and also restores whenever authentication is still disabled (i.e. a fresh instance).
