# Kubernetes Bare-Metal Platform

An Ansible-managed, highly available, hyperconverged Kubernetes
platform running on Ubuntu Server.

The project provisions Kubernetes hosts, bootstraps the cluster,
deploys platform services, and reconciles the configuration of
the cluster it creates.

## Architecture

- Three schedulable, always-on control-plane nodes.
- Highly available Kubernetes API using kube-vip.
- Stacked etcd.
- Optional general-purpose and GPU worker nodes.
- containerd with systemd cgroups.
- Cilium VXLAN networking and Hubble observability.
- MetalLB Layer 2 load balancing.
- Separate internal and external Traefik gateways.
- Gateway API application routing.
- Rook-Ceph distributed encrypted storage.
- Kubernetes-native virtualization through KubeVirt and CDI.
- Automated DNS registration and TLS certificate management.
- Prometheus, Grafana and Alertmanager monitoring.
- Headlamp cluster management.

The inventory is the authoritative source for node identities,
management addresses, roles and physical Ceph disk assignments.

## Project layout

| Path | Purpose |
| --- | --- |
| inventory.yml | Hosts, roles, addresses, MAC addresses and Ceph disks |
| group_vars/all.yml | Central deployment configuration |
| group_vars/controllers.yml | Controller-specific storage configuration |
| group_vars/workers.yml | Worker-specific storage configuration |
| site.yml | Complete HCI controller and platform deployment |
| unifi.yml | Standalone UniFi DHCP and DNS provisioning |
| unifi-tasks.yml | UniFi discovery and inventory reconciliation |
| unifi-client.yml | Per-interface DHCP and DNS configuration |
| unifi-dns.yml | Kubernetes API VIP DNS configuration |
| host.yml | Operating system configuration |
| lv.yml | Logical volume provisioning |
| vip.yml | Kubernetes API high availability |
| platform.yml | Kubernetes platform deployment |
| kubelet-tls.yml | Secure kubelet serving certificates |
| ceph-discovery.yml | Discover the dedicated SSD metadata partition |
| cephstorage.yml | Metadata LVM preparation, Rook-Ceph deployment and safety checks |
| virtualization.yml | KubeVirt, CDI and Headlamp |
| sensors.yml | Hardware monitoring configuration |
| templates/ | Generated configuration and Helm values |
| assets/ | Bundled charts and static manifests |
| assets/SHA256SUMS | Bundled asset integrity manifest |
| offline.py | Offline validation and Helm rendering |
| offline-vars.yml | Offline variable and template validation |
| verify.yml | Read-only live cluster verification |
| smoke.yml | Temporary storage functionality tests |
| reset.yml | Legacy destructive cluster reset utility |
| join.yml | Shared Kubernetes node joining tasks |
| csr-approver.yml | Reconcile kubelet certificate authorization |
| kubelet-tls-node.yml | Per-node kubelet TLS configuration |
| worker-add.yml | Provision selected optional workers |
| worker-drain.yml | Gracefully drain selected workers |
| worker-shutdown.yml | Drain and power off selected workers |
| worker-start.yml | Wake-on-LAN and resume selected workers |
| worker-resume.yml | Return powered-on workers to scheduling |
| worker-remove.yml | Remove selected workers from Kubernetes |

## Prerequisites

### Management workstation

- Python 3 and PyYAML.
- Ansible, including ansible.posix and community.general.
- Helm 4.
- SSH connectivity to all controllers and any explicitly selected workers.
- Trusted SSH host keys.
- Access to the external credentials required for deployment.
- Connectivity to the UniFi API with trusted TLS.

Run commands from the Ansible project directory.

### Kubernetes hosts

- Ubuntu Server 26.04, including Minimal installations.
- x86-64 architecture.
- Python 3 and SSH.
- A user with sudo access.
- Hardware virtualization enabled where required.
- Access to package repositories and container registries.
- DHCP-enabled management network.
- Access to the UniFi-managed management VLAN.
- Encrypted system storage.
- Sufficient unallocated LVM capacity.

The default SSH user is docker. Override it in the inventory
when necessary. Use -K if sudo requires a password.

The current architecture requires exactly three controllers.
Each controller requires:

- One SSD for Ubuntu and dedicated Ceph BlueStore metadata.
- One dedicated 2 TB rotational disk for Ceph OSD data.
- A dedicated 76 GiB metadata partition (partition 3) on the OS SSD.

AutoUSB creates the required SSD partition layout.
Ansible prepares the dedicated Ceph metadata LVM volumes.

## Inventory

The inventory defines the following groups:

| Group | Purpose |
| --- | --- |
| primary_controller | Exactly one initial bootstrap host |
| cluster | All known Kubernetes-capable inventory hosts |
| controllers | Three always-on control-plane and Ceph hosts |
| workers | Optional general-purpose and specialized workload hosts |
| gpu_workers | Workers requiring GPU capabilities |

The primary controller must also belong to controllers.

Each host requires an ansible_host management address.

Each controller requires a ceph_devices list containing its
dedicated physical OSD disk, identified by a persistent
/dev/disk/by-id/ path.

Do not use transient device names such as /dev/sdb.

GPU workers must also belong to the workers group.

Inventory membership does not imply active Kubernetes membership.
Optional workers may be uninstalled, unprovisioned, powered off,
cordoned or absent from Kubernetes.

The three controllers are mandatory.


Wake-on-LAN requires appropriate firmware and operating system
configuration. Magic packets are transmitted from the primary
controller to the management network broadcast address.
Each host requires a wol_mac identifying its Wake-on-LAN
interface.

By default, wol_mac is also used as the management interface
MAC address for DHCP reservation provisioning.

Hosts with separate management and Wake-on-LAN interfaces
must additionally define:

- management_mac
- wol_ip

Dedicated Wake-on-LAN interfaces receive their own DHCP
reservation and a DNS hostname with the -wol suffix.


## Central configuration

Edit group_vars/all.yml before deploying a new cluster.

### Cluster identity

- cluster_name
- lab_root
- node_label_prefix
- node_power_label
- node_gpu_label
- public_access_label

The cluster name must be lowercase and suitable for use in
Kubernetes label prefixes.

Internal DNS naming and ExternalDNS ownership identifiers
are configured independently of the cluster name.

### Kubernetes software

- kubernetes_version
- kubernetes_minor_version
- kubernetes_package_version
- kube_vip_image

The Kubernetes minor repository and package version are
derived from kubernetes_version.

Changing kubernetes_version is not a substitute for a
coordinated kubeadm cluster upgrade.

### Networking

- configure_netplan
- management_subnet
- management_gateway
- management_mtu
- default_route_mtu
- kubernetes_dns_domain
- kubernetes_pod_subnet
- kubernetes_service_subnet
- kubernetes_api_vip
- kubernetes_api_hostname
- kubernetes_api_port
- internal_ingress_vip
- external_ingress_vip
- metallb_static_pool
- metallb_dynamic_pool

The default management network supports jumbo frames.
The default route uses an MTU of 1500.

Ensure that the physical network supports the configured MTU.

The API VIP and MetalLB address pools must not overlap DHCP
allocations or existing infrastructure addresses.

The Kubernetes API hostname and node DNS records are
automatically provisioned through the UniFi API before
host preparation and cluster initialization.

The API port defaults to 6443. Nonstandard API ports have
not been qualified.

### DNS

- public_domain
- internal_domain
- dns_annotation_prefix
- unifi_api_url
- public_dns_target
- dns_policy
- external_dns_public_owner_id
- external_dns_internal_owner_id
- external_dns_internal_annotation_prefix
- unifi_management_vlan
- unifi_validate_certs
- unifi_request_timeout

ExternalDNS ownership identifiers must remain stable for an
existing deployment unless a deliberate ownership migration
is performed.

The default sync policy allows ExternalDNS to create, update
and delete records under its configured ownership and filters.

Use upsert-only when managed record deletion is not desired.

### System storage

- system_volume_group
- root_lv_size
- containerd_lv_size
- etcd_lv_size

Default minimum logical volume sizes:

| Volume | Minimum |
| --- | --- |
| Root | 40 GiB |
| containerd | 30 GiB |
| etcd | 10 GiB |

The etcd volume is provisioned on controllers.

Existing larger volumes are preserved. Logical volumes are
never intentionally shrunk.

System disk encryption and initial volume group creation are
prerequisites rather than operations performed by site.yml.

### Ceph storage

- ceph_encrypted
- ceph_osds_per_device
- ceph_metadata_vg
- ceph_metadata_lv_name
- ceph_metadata_lv
- ceph_replica_size
- ceph_min_replica_size
- ceph_layout

The Ceph disk layout is generated from inventory.

The current supported storage architecture uses three
dedicated 2 TB rotational disks, one per controller.

Each controller also provides a dedicated SSD partition
for BlueStore block.db metadata.

Ansible discovers partition 3 on the physical OS SSD
using its persistent /dev/disk/by-id/ path and creates:

- Physical volume on the dedicated metadata partition.
- Volume group: ceph-db-vg.
- Logical volume: ceph-db, using all available VG capacity.
- Metadata device: /dev/ceph-db-vg/ceph-db.

Existing metadata volumes are validated and preserved.
The metadata volume group is independent of ubuntu-vg.

Rook-Ceph manages LUKS encryption of both the HDD
BlueStore data LV and the SSD block.db LV.

Ceph encryption is independent of Ubuntu system disk
encryption and its TPM-backed unlock mechanism.

OSD encryption is required.

The default pool replication size is three, with a minimum
replica size of two and host-level failure domains.

### Monitoring

- prometheus_retention
- prometheus_retention_size
- prometheus_storage_size
- alertmanager_storage_size
- grafana_storage_size
- alertmanager_webhook_enabled

Default monitoring configuration:

| Setting | Default |
| --- | --- |
| Prometheus retention | 15 days |
| Prometheus retention size | 32 GB |
| Prometheus PVC | 40 GiB |
| Alertmanager PVC | 2 GiB |
| Grafana PVC | 5 GiB |

Persistent volume expansion requires storage driver and
application support. Reducing a configured PVC size does not
shrink an existing volume.

### Kubelet serving TLS

- kubelet_csr_provider_regex
- kubelet_csr_ip_prefixes
- kubelet_csr_max_expiration_seconds
- kubelet_csr_approver_replicas
- metrics_server_replicas

Kubelet serving certificate requests are approved by a
policy-aware CSR approver.

The policy checks inventory-derived node names, DNS
resolution, permitted IP prefixes and certificate properties.

Inventory authorization includes optional workers that have
not yet joined Kubernetes. This authorization does not itself
grant Kubernetes membership or bootstrap credentials.

Metrics Server uses validated kubelet serving certificates
rather than disabling TLS verification.

### Safety interlocks

- allow_new_osds
- allow_firmware_upgrade

Both default to false.

Enable them explicitly only when the corresponding operation
is intended.

## Component configuration and versions

Component-specific resource requests, limits, replica counts,
certificate policies and other settings are maintained in
their respective Helm values files.

Chart versions are pinned through bundled chart filenames.

Container image versions and immutable image digests are
maintained alongside the components that consume them.

Do not change chart or image versions independently without
reviewing compatibility and upstream upgrade requirements.

Gateway API and other upstream manifests are bundled as
static assets.

## Credentials

Provide the following environment variables on the management
workstation before deployment:

| Variable | Purpose |
| --- | --- |
| CF_ACME_TOKEN | Cloudflare DNS-01 certificate validation |
| CF_DNS_TOKEN | Cloudflare ExternalDNS record management |
| UNIFI_API_KEY | UniFi DHCP reservations, infrastructure DNS and internal ExternalDNS management |
| ALERT_WEBHOOK_URL | Optional outbound alert delivery |

Use narrowly scoped Cloudflare permissions for the required
zones. UniFi API access requires trusted TLS.

Keep credentials outside the repository.

Do not embed credentials in inventory, templates, bundled
assets or command-line extra variables.

A private environment-loading script or external secret
manager may be used to supply these variables.

If alertmanager_webhook_enabled is false, alerts remain
available internally without outbound webhook notifications.

## Offline validation

These checks do not connect to Kubernetes nodes:

    ansible-inventory --graph
    python3 offline.py

Offline validation checks inventory structure, playbook
syntax, asset checksums, generated configuration, Helm
rendering and selected architectural safety requirements.

Offline validation does not establish live compatibility,
successful cluster initialization or storage health.

After changing bundled assets, regenerate their checksums:

    (
        cd assets
        find . -type f ! -name SHA256SUMS \
            | LC_ALL=C sort \
            | while IFS= read -r file; do
                shasum -a 256 "$file"
            done > SHA256SUMS
    )

Changes confined to playbooks, variables or templates do not
require regenerating the asset checksum manifest.

## UniFi infrastructure provisioning

The Ansible inventory is the authoritative source for
management DHCP reservations and infrastructure DNS records.

Provision or reconcile UniFi independently:

    ansible-playbook unifi.yml

The playbook automatically:

- Discovers the UniFi site and management VLAN.
- Generates desired interface configurations from inventory.
- Validates MAC address, IP address and DNS name uniqueness.
- Detects conflicting DHCP reservations.
- Reconciles DHCP reservations and client DNS records.
- Supports separate management and Wake-on-LAN interfaces.
- Reconciles the Kubernetes API VIP DNS record.
- Preserves unrelated UniFi configurations.

Provisioning is idempotent and does not require Kubernetes
or physical nodes to be online.

Infrastructure DNS records are managed by Ansible.
Application DNS records are managed by ExternalDNS.

The UniFi gateway, management VLAN and API credentials
must already exist.

The playbook is automatically imported by site.yml before
host preparation.

Run unifi.yml independently after adding or changing hosts
in inventory and before installing or provisioning them.

## Initial deployment

Configure inventory.yml and group_vars/all.yml, load the
required UniFi credentials, and provision the management
DHCP reservations and infrastructure DNS records:

    ansible-playbook unifi.yml

Complete this operation before installing Ubuntu so that
hosts receive their intended management IP addresses.

Install Ubuntu on the three HCI controllers using AutoUSB
or an equivalent installation procedure.

Configure the required networking, encrypted system storage,
LVM volume group and SSH access.

Optional workers are not installed or provisioned by site.yml.
They are provisioned independently when required.

Confirm physical Ceph disk identities using:

    lsblk -o NAME,SERIAL,SIZE,TYPE,FSTYPE,MOUNTPOINTS
    ls -l /dev/disk/by-id/

Compare the results with inventory.yml.

Ceph HDDs must be dedicated, blank and unmounted.

The OS SSD must contain the dedicated metadata partition
created by AutoUSB or an equivalent installation procedure.

Ansible automatically discovers and prepares the metadata
PV, VG and LV before deploying the CephCluster.

Manual LVM creation is not required for a fresh installation.
Do not manually encrypt the metadata partition or LV;
Rook-Ceph manages its encryption.

The initial storage deployment rejects existing partitions,
filesystem signatures and unexpected disk configurations.
It does not automatically wipe disks.

Load the required credentials, complete offline validation,
and run:

    ansible-playbook site.yml -e allow_new_osds=true

This command modifies hosts, bootstraps Kubernetes, deploys
platform services, requests production certificates, manages
DNS records and authorizes initial Ceph OSD provisioning.

If provisioning is interrupted, inspect the cluster and disks
before retrying. Never erase an existing OSD simply to pass
a validation check.

## Deployment sequence

The complete deployment performs the following operations:

1. Provision UniFi DHCP reservations and infrastructure DNS.
2. Configure Ubuntu controllers, networking and logical volumes.
3. Install containerd, Kubernetes packages and Helm.
4. Initialize the primary control-plane node.
5. Configure kube-vip and join the remaining controllers.
6. Configure node scheduling and infrastructure labels.
7. Install Cilium, Hubble and Gateway API resources.
8. Install monitoring CRDs.
9. Install cert-manager and the kubelet CSR approver.
10. Configure and validate kubelet serving certificates.
11. Install Metrics Server and MetalLB.
12. Configure certificates, Traefik and ExternalDNS.
13. Discover and prepare Ceph metadata LVM storage,
    then deploy Rook-Ceph and CSI storage.
14. Deploy Prometheus, Grafana and Alertmanager.
15. Deploy KubeVirt, CDI and Headlamp.

The monitoring CRDs are installed before Ceph, while the
complete monitoring stack is installed after persistent
storage becomes available.

## Existing-cluster reconciliation

For normal reconciliation, load the credentials and run:

    ansible-playbook site.yml

For platform-only reconciliation:

    ansible-playbook platform.yml

Do not enable allow_new_osds for routine reconciliation.

Controller and platform reconciliation does not require optional
workers to be provisioned or reachable through SSH.

Platform membership validation requires all controllers to exist
and rejects Kubernetes nodes not present in inventory.

Only registered workers receive platform-managed node labels.

Controller readiness is mandatory. Optional worker readiness is
not explicitly required, although individual Helm releases may
still wait for DaemonSet availability on registered offline nodes.

The playbooks operate against the primary controller using
/etc/kubernetes/admin.conf.

The workstation kubeconfig is not overwritten.

Helm reconciliation may create additional release revisions.

Do not use Ansible check mode as a substitute for offline
validation of kubeadm or Rook operations.

## Configuration changes and migrations

Routine reconciliation is intended to maintain the cluster
created by this project.

The following changes require separate migration planning:

- Kubernetes version upgrades.
- Cluster identity or node label namespace changes.
- Pod and service CIDR changes.
- Kubernetes DNS domain changes.
- API endpoint or port changes.
- Control-plane membership changes.
- Ceph disk replacement or OSD topology changes.
- Ceph encryption policy changes.
- ExternalDNS ownership changes.
- System volume group changes.
- Persistent volume size reductions.

Parameterization makes these settings configurable for
deployment. It does not make every setting safely mutable
on an existing cluster.

## Storage

Rook-Ceph supplies the following storage classes:

| Storage class | Purpose |
| --- | --- |
| ceph-rbd | Persistent block storage |
| ceph-fs | Shared filesystem storage |

Neither storage class is configured as the default.

Both use a Delete reclaim policy. Deleting a PVC may delete
its backing storage.

Each Ceph OSD uses a dedicated 2 TB HDD for BlueStore
data and a dedicated SSD logical volume for block.db.

Both logical volumes are encrypted by Ceph. The SSD
metadata capacity does not contribute to usable pool capacity.

The three 2 TB disks provide approximately 2 TB of nominal
replicated capacity before overhead and operational reserve.

Do not allocate the entire nominal capacity to workloads.

The Ceph dashboard uses an internal HTTPS route and a
validated backend certificate.

## DNS and ingress

Internal application routes use the internal Traefik gateway
and the configured internal DNS domain.

Public application routes use the external Traefik gateway
and the configured public DNS domain.

The default annotation keys are derived from
dns_annotation_prefix:

    <dns_annotation_prefix>/internal: "true"
    <dns_annotation_prefix>/public: "true"

Public application namespaces must also carry:

    <public_access_label>: "true"

With cluster_name set to myk8s, the public namespace label is:

    myk8s.network/public-access: "true"

Public DNS records target public_dns_target.

Confirm the public DNS target, firewall policy and namespace
authorization before exposing applications.

Management dashboards are not intentionally published
through the external gateway.

## Management interfaces

The following services are exposed under internal_domain:

| Service | Hostname |
| --- | --- |
| Headlamp | headlamp.<internal_domain> |
| Ceph dashboard | ceph.<internal_domain> |
| Grafana | grafana.<internal_domain> |

### Headlamp

Headlamp includes a pinned KubeVirt OCI plugin.

Generate a short-lived read-only token:

    kubectl -n headlamp create token headlamp-viewer --duration=15m

Generate an administrative token only when required:

    kubectl -n headlamp create token headlamp-admin --duration=15m

Administrative tokens grant extensive cluster privileges.
Protect them and do not store them in the repository.

### Ceph dashboard

The dashboard password is stored in the
rook-ceph-dashboard-password Secret in namespace rook-ceph.

### Grafana

Grafana credentials are stored in the lab-grafana Secret
in namespace monitoring.

The cluster health dashboard covers hardware, storage,
GPU, virtualization and certificate metrics.

### Prometheus and Alertmanager

These services remain internal.

Access Prometheus through an authenticated Kubernetes
port-forward:

    kubectl -n monitoring port-forward \
        svc/lab-kube-prometheus-stack-prometheus 9090:9090

Access Alertmanager similarly:

    kubectl -n monitoring port-forward \
        svc/lab-kube-prometheus-stack-alertmanager 9093:9093

## Monitoring and hardware sensors

Node exporter provides CPU, memory, network, disk, thermal,
hardware monitoring, ZFS and NFS metrics.

A systemd timer collects additional SMART, disk temperature,
local certificate expiry, ZFS and GPU information.

GPU metrics depend on the installed drivers and available
hardware counters.

ZFS and NFS metrics require active local pools or mounts.
Remote NAS internals require a separate exporter.

KubeVirt metrics become available as virtualization
workloads run.

Ubuntu package update notifications are provided through
update-notifier-common when installed in the host baseline.

Firmware metadata and available updates are checked
automatically. Firmware installation requires explicit
authorization.

## Optional worker lifecycle

Optional workers are managed independently of the HCI controllers.

The controllers provide Kubernetes API availability, etcd,
distributed storage and always-on platform services.

Workers provide additional compute capacity without becoming
Ceph OSD hosts or etcd members.

### Provisioning

Add the worker's hostname, management IP and Wake-on-LAN
MAC address to inventory.yml.

Reconcile DHCP reservations and infrastructure DNS:

    ansible-playbook unifi.yml

Install Ubuntu using AutoUSB and ensure that the worker has
working management networking, SSH and encrypted system storage.

Provision the selected worker:

    ansible-playbook worker-add.yml --limit weasel

Multiple workers may be selected explicitly:

    ansible-playbook worker-add.yml --limit 'wasp,wild-cat'

Worker provisioning prepares the operating system, reconciles
CSR authorization, obtains short-lived join credentials,
joins Kubernetes, assigns node labels and validates signed
kubelet serving certificates.

Workers receive applicable CSI node plugins and can consume
Ceph-backed persistent volumes without hosting Ceph OSDs.

### Lifecycle commands

| Operation | Command |
| --- | --- |
| Provision | ansible-playbook worker-add.yml --limit weasel |
| Drain | ansible-playbook worker-drain.yml --limit weasel |
| Shutdown | ansible-playbook worker-shutdown.yml --limit weasel |
| Wake and resume | ansible-playbook worker-start.yml --limit weasel |
| Resume | ansible-playbook worker-resume.yml --limit weasel |
| Remove | ansible-playbook worker-remove.yml --limit weasel -e confirm_worker_removal=true |

All lifecycle operations require explicit worker selection.

### Drain and shutdown

Draining respects Kubernetes eviction policies and Pod
Disruption Budgets.

The automation does not force eviction or automatically
authorize deletion of emptyDir data.

A failed drain prevents the shutdown operation.

Shutdown preserves Kubernetes membership and leaves the
worker cordoned.

### Wake-on-LAN and resume

worker-start.yml sends a Wake-on-LAN magic packet from the
primary controller, waits for SSH connectivity and Kubernetes
readiness, and returns the worker to the scheduling pool.

worker-resume.yml performs the readiness and scheduling steps
without sending a magic packet.

### Removal and reprovisioning

Removing a host from inventory does not automatically delete
its UniFi DHCP reservations or infrastructure DNS records.
These must be removed explicitly when permanently retiring
a physical host.

worker-remove.yml drains the worker, runs kubeadm reset,
disables kubelet, removes residual CNI configuration and
deletes the Kubernetes Node object.

The Ubuntu installation, encrypted storage, logical volumes,
installed packages and management networking are preserved.

A removed worker can be reprovisioned using worker-add.yml
without reinstalling Ubuntu.

For permanent retirement, remove the host from inventory
and reconcile the CSR approver policy.

Removing a Node object or changing CSR authorization does
not revoke previously issued Kubernetes client certificates.

### GPU workers

GPU workers receive the inventory-derived GPU label.

Vendor GPU drivers, device plugins and hardware-specific
configuration require separate provisioning.

GPU-specific provisioning is not yet qualified.

## Live validation

Read-only verification:

    ansible-playbook verify.yml

Temporary storage smoke test:

    ansible-playbook smoke.yml

The smoke test creates a temporary namespace and two 1 GiB
persistent volume claims.

It verifies RBD and shared CephFS functionality across
selected controllers and requests deletion of its temporary
namespace afterward.

Use targeted smoke tests following configuration changes.
Reserve comprehensive qualification for new functionality,
high-risk changes, failures and major milestones.

## Backup and disaster recovery

Before storing important data, maintain off-cluster backups
of:

- etcd snapshots.
- Rook configuration and required Secrets.
- Ceph keyrings and encryption material.
- System LUKS recovery credentials.
- Application configuration and persistent data.
- Infrastructure configuration and external credentials.

Ceph replication is not a backup.

Test recovery procedures separately.

This project does not currently automate full disaster
recovery or restoration of a lost Ceph cluster.

## Validation status

### Qualified functionality

- Three-controller HCI platform deployment and reconciliation.
- Inventory-driven UniFi DHCP and infrastructure DNS reconciliation.
- Separate management and Wake-on-LAN interface provisioning.
- Offline client configuration and idempotent UniFi reconciliation.
- Offline validation of all bundled Helm releases.
- Secure kubelet serving certificates and Metrics Server.
- General-purpose worker provisioning.
- Worker drain and graceful shutdown.
- Wake-on-LAN and automated scheduling restoration.
- Worker removal and reprovisioning without OS reinstallation.
- Ceph-backed persistent storage consumption by workers.
- Persistent volume portability between workers and controllers.

### Pending qualification

- Complete fresh HCI rebuild using AutoUSB and the final
  refactored Ansible automation.
- Creation of previously unknown UniFi client objects.
- Creation and modification of standalone UniFi DNS records.
- GPU-specific worker provisioning.
- Full disaster recovery and restoration procedures.

Additional general-purpose workers are optional and are not
required for platform acceptance.

This project is not a general-purpose cluster migration,
upgrade or disaster recovery framework.
