"""Check assets, inventory and actual Helm command lines without contacting the lab."""
from pathlib import Path
import hashlib
import json
import shlex
import subprocess
import yaml
import tempfile

root = Path(__file__).resolve().parent
assets = root / 'assets'

def run(*args, directory=root):
    return subprocess.check_output(args, cwd=directory, text=True)

for play in (
    'site.yml',
    'platform.yml',
    'verify.yml',
    'smoke.yml',
    'worker-add.yml',
    'worker-drain.yml',
    'worker-shutdown.yml',
    'worker-resume.yml',
    'worker-start.yml',
    'worker-remove.yml',
):
    run('ansible-playbook', play, '--syntax-check')

inventory = json.loads(run('ansible-inventory', '--list'))

assert len(inventory['primary_controller']['hosts']) == 1

assert set(inventory['primary_controller']['hosts']).issubset(
    inventory['controllers']['hosts']
)

hosts = inventory['_meta']['hostvars']

expected = {
    name: hosts[name]['ansible_host']
    for name in inventory['controllers']['hosts']
}

assert len(expected) == 3
assert len(set(expected.values())) == len(expected)

assert {k: hosts[k]['ansible_host'] for k in inventory['controllers']['hosts']} == expected
for line in (assets / 'SHA256SUMS').read_text().splitlines():
    digest, path = line.split()
    assert hashlib.sha256((assets / path).read_bytes()).hexdigest() == digest, path


subprocess.run(["python3", str(root / "check-secondary.py")], check=True)

offline_tmp = tempfile.TemporaryDirectory(prefix='lab-offline-')
ceph_values = Path(offline_tmp.name) / 'cluster-values.yaml'
resolved_vars = Path(offline_tmp.name) / 'resolved-vars.json'
platform_root = Path(offline_tmp.name) / 'platform-config'

run(
    'ansible-playbook',
    'offline-vars.yml',
    '-e',
    f'offline_ceph_values={ceph_values}',
    '-e',
    f'offline_resolved_vars={resolved_vars}',
    '-e',
    f'offline_platform_root={platform_root}'
)

variables = json.loads(resolved_vars.read_text())

rendered = {}
for filename in ('platform.yml', 'cephstorage.yml', 'virtualization.yml', 'argocd.yml'):
    for line in (root / filename).read_text().splitlines():
        if not line.strip().startswith('- helm upgrade'):
            continue

        line = line.replace(
            "{{ '-f notify.yaml' if alertmanager_webhook_enabled | bool else '' }}",
            '-f notify.yaml' if variables['alertmanager_webhook_enabled'] else ''
        )

        for key, value in variables.items():
            line = line.replace('{{ ' + key + ' }}', str(value))

        assert '{{' not in line, f'Unresolved Helm variables: {line}'

        args = shlex.split(line)[4:]

        args = [
            str(ceph_values)
            if arg == 'ceph/cluster-values.yaml'
            else str(platform_root / arg)
            if (platform_root / arg).is_file()
            else arg
            for arg in args
        ]

        text = run(
            'helm', 'template', *args,
            '--kube-version', variables['kubernetes_version'],
            '--api-versions', 'gateway.networking.k8s.io/v1',
            '--api-versions', 'monitoring.coreos.com/v1',
            directory=assets
        )

        rendered[args[0]] = [
            d for d in yaml.safe_load_all(text) if d
        ]

        print(args[0], len(rendered[args[0]]), 'resources')


def objects(release, kind):
    return [d for d in rendered[release] if d['kind'] == kind]


def spec(release, kind):
    d, = objects(release, kind)
    return d['spec']


assert len(rendered) == 16
assert spec('traefik', 'Gateway')['listeners'][1]['protocol'] == 'HTTPS'
assert spec('traefik-external', 'Gateway')['gatewayClassName'] == 'traefik-external'
assert f"{variables['dns_annotation_prefix']}/internal=true" in str(rendered['external-dns-unifi'])
assert f"{variables['dns_annotation_prefix']}/public=true" in str(rendered['external-dns-cloudflare'])
assert 'headlamp-kubevirt-oci@sha256:' in str(spec('headlamp', 'Deployment'))
assert objects('cert-manager', 'ServiceMonitor')

# Metrics Server TLS and availability
metrics = spec('metrics-server', 'Deployment')
metrics_container, = [
    c for c in metrics['template']['spec']['containers']
    if c['name'] == 'metrics-server'
]

metrics_api, = objects('metrics-server', 'APIService')

assert 'cert-manager.io/inject-ca-from' in metrics_api['metadata'].get('annotations', {})

assert '--kubelet-insecure-tls' not in metrics_container.get('args', [])
assert spec('metrics-server', 'APIService').get('insecureSkipTLSVerify', False) is False
assert metrics['replicas'] == variables['metrics_server_replicas']
assert metrics['template']['spec']['nodeSelector'][variables['node_power_label']] == 'always-on'
assert objects('metrics-server', 'Certificate')
assert objects('metrics-server', 'ServiceMonitor')

# Kubelet CSR approver availability and placement
approver = spec('kubelet-csr-approver', 'Deployment')
assert approver['replicas'] == variables['kubelet_csr_approver_replicas']
assert approver['template']['spec']['nodeSelector'][variables['node_power_label']] == 'always-on'
assert objects('kubelet-csr-approver', 'ServiceMonitor')

assert spec('lab', 'Prometheus')['serviceMonitorSelector'] == {}
assert spec('lab', 'Prometheus')['storage']['volumeClaimTemplate']['spec']['storageClassName'] == 'ceph-rbd'
grafana, = [
    d for d in objects('lab', 'Deployment')
    if d['metadata']['name'] == 'lab-grafana'
]
container, = [
    c for c in grafana['spec']['template']['spec']['containers']
    if c['name'] == 'grafana'
]
assert container['startupProbe']['httpGet']['path'] == '/healthz'
assert container['startupProbe']['failureThreshold'] == 60
assert grafana['spec']['progressDeadlineSeconds'] == 900

assert len(objects('ceph-csi-drivers', 'Driver')) == 2
assert 'node-role.kubernetes.io/worker' not in str(objects('ceph-csi-drivers', 'Driver'))
rook = 'rook-ceph-cluster'
storage = spec(rook, 'CephCluster')['storage']
assert storage['config']['encryptedDevice'] == 'true'
assert not storage['useAllNodes'] and not storage['useAllDevices']
assert {n['name'] for n in storage['nodes']} == set(expected)
assert all(
    d['config']['metadataDevice'] == '/dev/ceph-db-vg/ceph-db'
    for n in storage['nodes'] for d in n['devices']
)
assert {o['metadata']['name'] for o in objects(rook, 'StorageClass')} == {'ceph-rbd', 'ceph-fs'}
fs = spec(rook, 'CephFilesystem')
for pool in [spec(rook, 'CephBlockPool'), fs['metadataPool'], *fs['dataPools']]:
    assert pool['replicated']['size'] == variables['ceph_replica_size'] and pool['failureDomain'] == 'host'
assert spec(rook, 'HTTPRoute')['hostnames'] == [f"ceph.{variables['internal_domain']}"]
for doc in yaml.safe_load_all((platform_root / 'dashboards.yaml').read_text()):
    if doc and doc.get('kind') == 'ConfigMap':
        if 'lab-health.json' in doc.get('data', {}):
            json.loads(doc['data']['lab-health.json'])
offline_tmp.cleanup()
print('Offline checks passed')
