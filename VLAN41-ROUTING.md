# Symmetric IPv4 replies for routed MetalLB clients

This is for forwarded pod backends using kube-proxy DNAT and externalTrafficPolicy
Cluster. No VLAN 41 host IP, main default route change, or production VIP move.
The policy accepts IPv4 ingress on vlan41 only from the configured router MAC
to service pools with a DNAT mapping. Direct same-VLAN clients are out of scope.
ARP is unaffected. A MAC check is not authentication. Keep the switch trunk
and UniFi ACLs restricted. The pin comes from the client SYN capture on
casablanca. Update it before a router MAC change or gateway replacement.

Run from the infrastructure repository on the Mac. Confirm the probe is
ready and use its current announcing controller for the limit.

    kubectl -n lab-networks describe svc vlan41-probe
    ansible-playbook vlan41-routing.yml --limit casablanca -e vlan41_mode=trial

The service validates nft rules with nft -c, installs a permanent neighbor
for 10.0.41.1 if absent, and uses table 41 with an on-link gateway and
1500-byte route MTU. Only vlan41 switches from loose RPF to disabled.
The connection bit is 0x40000000. The reply packet bit 0x2000 is temporary
and cleared in forward. Priority 1041 selects only marked pod-subnet traffic.
Reserve those bits, priority and table for this use. Recheck conflicts when
changing kube-proxy, Cilium, or firewall configuration. The Cilium proxy
rule at priority 9 and the local table at 100 still take precedence.
The original request remains unmarked for routing. Wrong-interface replies
observed by the forward chain are dropped.

Trial checks HTTP from the Mac and postrouting packets sourced from
10.0.41.149:8080 leaving vlan41. It stops the unit even on failed HTTP.
A 180-second sleep bounds the trial in case Ansible disconnects. The disabled
unit and helper files remain. Use fresh TCP connections. Existing connection
tracking entries can retain their connection bit until expiry.

After success, set vlan41_persistent: true in group_vars/all.yml and run

    ansible-playbook vlan41-routing.yml -e vlan41_mode=install
    curl --noproxy '*' -fsS --max-time 5 http://10.0.41.149:8080/
    ansible controllers -b -m command -a 'nft list counter ip lab_v41 probe_out'

The play runs serially. Boot uses lab-v41.service on controllers. Future
host provisioning uses host.yml when the flag is enabled. Restart the unit
after manually recreating vlan41 or flushing network state. Confirm a
remote backend and UDP before game cutover. Keep the probe until then.

To roll back set vlan41_persistent: false and run

    ansible-playbook vlan41-routing.yml -e vlan41_mode=remove

This stops and disables the unit, leaving its files for reuse. Each stop
restores the saved per-interface rp_filter and deletes only the policy's
own temporary objects. Existing management services stay on VLAN 40.
For emergency local shutdown use sudo systemctl disable --now lab-v41.
