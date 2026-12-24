# Secondary networking

The switch trunk carries native VLAN 40 and tagged VLANs 41 through 44.
Keep the management gateway and VXLAN and Ceph paths on 40 until the
10 GbE links are installed. Leave DHCP disabled on 41–43.

| VLAN | Host interface | Use |
| --- | --- | --- |
| 41 | vlan41 | Staged for MetalLB services, no VIPs moved yet |
| 42 | vlan42 on br-vlan42 | Routed LAN, Whereabouts 10.0.42.100–199 |
| 43 | vlan43 on br-vlan43 | Isolated LAN, Whereabouts 10.0.43.100–199 |
| 44 | vlan44 | Future BGP transport, no address, peer or route |

All four links are unnumbered. Only 42 and 43 have bridges. No secondary
default routes are installed. Leave the gateway and firewall rules in UniFi.
The VLAN 43 outbound block covers traffic through VLAN 43. A pod with Cilium
still has its original default route. Restrict attachment use to trusted
workloads and apply separate egress controls for fully isolated workloads.
The shared lab-networks namespace is an organizational boundary only.

## Existing three-controller deployment

From the infrastructure directory in the Ansible environment, run

    python3 check-secondary.py
    ansible-playbook secondary.yml --syntax-check
    ansible-playbook secondary.yml

Use a maintenance window and have console access. This updates the pinned
Cilium release with retained values, rolls the agents for VLAN 44, applies
Netplan serially and installs both CNI DaemonSets. It requires the current
three controllers, no registered workers, and working access to GHCR or
preloaded images. Run without --limit. The standalone scope is intentional
for the current cluster. Do not use the retrofit for later worker additions.

The fragment is /etc/netplan/90-lab-secondary.yaml. On an ordinary task
failure Ansible attempts to restore its previous contents. Unreachable
hosts cannot run rescue tasks. If SSH fails, use the console to restore
the fragment backup (or move the new fragment outside /etc/netplan on
first installation), run netplan generate and netplan apply and confirm
the original management route. Netplan may leave virtual links until
reboot. Avoid rebooting multiple controllers at once.

For rebuilds, host.yml handles the fragment on each node including workers.
platform.yml imports multus.yml after Cilium. Reset cleans up the host CNI
artifacts. Removing a worker retains the Netplan configuration.
The shared network names are lab-networks/vlan42 and lab-networks/vlan43.
Append -l2 for guest-managed addressing outside the dynamic ranges.
No workload is attached automatically. VM live migration is untested.

## One disposable pod

Run in a trusted namespace with permission to create pods. This checks
primary CNI delegation and secondary IP assignment. It does not verify the
physical trunk or gateway. Use a unique name and remove only the pod created.

    pod=$(kubectl -n lab-networks create -f - -o name <<'YAML'
    apiVersion: v1
    kind: Pod
    metadata:
      generateName: secondary-check-
      annotations:
        k8s.v1.cni.cncf.io/networks: lab-networks/vlan42
    spec:
      restartPolicy: Never
      automountServiceAccountToken: false
      activeDeadlineSeconds: 180
      containers:
        - name: check
          image: busybox:1.37
          command: ["sleep", "150"]
    YAML
    )
    if [ -n "$pod" ]; then
      kubectl -n lab-networks wait --for=condition=Ready "$pod" --timeout=90s &&
      kubectl -n lab-networks exec "$pod" -- sh -c 'ip -4 addr show net1 && ip route'
      kubectl -n lab-networks delete "$pod" --wait=false
    fi

Expect net1 in 10.0.42.100–199 and the default route via eth0.

## Manifest sources

Bundled upstream YAML with release image indexes pinned by SHA-256, log
verbosity reduced and the three Whereabouts CRDs combined. The manifest
checksums include these local edits. Images are separate from the YAML.

- https://github.com/k8snetworkplumbingwg/multus-cni/tree/v4.3.1/deployments (multus-daemonset-thick.yml)
- https://github.com/k8snetworkplumbingwg/whereabouts/tree/v0.9.4/doc/crds (daemonset-install.yaml and three CRDs)
