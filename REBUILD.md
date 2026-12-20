# Clean HCI Platform Rebuild

## Scope

Rebuild the three mandatory HCI controllers:

- casablanca
- corregidor
- cape-esperance

Optional workers are not required and are not provisioned
during the initial deployment.

## Warning

This procedure destroys the existing Kubernetes cluster,
etcd state, Ceph storage and application data.

It is a clean deployment procedure, not a data restoration
procedure.

## Required resources

- Ansible project directory.
- AutoUSB installation media.
- External credentials and recovery secrets.
- UniFi configuration and DHCP reservations.
- Working internal DNS and internet connectivity.
- Three HCI controllers with their assigned system and OSD disks.

## 1. Validate deployment configuration

    python3 offline.py
    ansible-playbook site.yml --list-hosts

Confirm that only the three controllers are targeted.

## 2. Decommission active optional workers

For each active optional worker:

    ansible-playbook worker-remove.yml \
        --limit weasel \
        -e confirm_worker_removal=true

Power off the removed worker:

    ansible weasel -b -m command \
        -a 'systemctl poweroff' -B 60 -P 0

Optional workers may remain in inventory.

## 3. Prepare controller hardware

Manually identify the system SSD and dedicated Ceph HDD
on each controller.

Confirm that all required data and credentials are backed up.

Optionally clear TPM ownership before reinstalling.

Clearing the TPM invalidates existing TPM-bound LUKS
automatic unlock credentials.

Clear the system disk and all existing Ceph OSD signatures.

Do not erase unrelated disks.

## 4. Install Ubuntu

Install Ubuntu on all three controllers using AutoUSB.

The installation must establish:

- Encrypted system storage.
- Unique LUKS recovery credentials.
- TPM2 automatic unlock where configured.
- Required LVM volume group.
- SSH access.
- Correct management networking.

Preserve newly generated LUKS recovery credentials outside
the cluster and outside the source repository.

## 5. Establish management connectivity

Remove obsolete SSH host keys from the management workstation.

Verify and accept the newly installed hosts' SSH keys.

    ansible controllers -m ping

## 6. Deploy the HCI platform

Load the external deployment credentials.

    ansible-playbook site.yml -e allow_new_osds=true

The allow_new_osds authorization is required for initial
Ceph OSD creation.

Do not use it for routine reconciliation.

## 7. Configure workstation Kubernetes access

    mkdir -p ~/.kube
    chmod 700 ~/.kube

Preserve any existing kubeconfig that must be retained.

Retrieve the new cluster administrator configuration:

    ssh docker@10.0.40.11 \
        'sudo cat /etc/kubernetes/admin.conf' \
        > ~/.kube/config

    chmod 600 ~/.kube/config

## 8. Platform acceptance

    kubectl get nodes -o wide
    kubectl get nodes -L myk8s.node/power
    kubectl top nodes
    ansible-playbook verify.yml
    ansible-playbook smoke.yml

Confirm:

- Exactly three Ready HCI controllers.
- Kubernetes API availability.
- Healthy Ceph storage.
- Functional RBD and CephFS storage.
- Secure Metrics Server operation.
- Working internal management interfaces.
- Successful certificate issuance and DNS registration.

Investigate failures before accepting the deployment.

## 9. Optional workers

Provision additional workers only when required:

    ansible-playbook worker-add.yml --limit weasel

Optional workers are not part of initial HCI acceptance.

## Qualification record

Status: Pending final clean rebuild qualification.

