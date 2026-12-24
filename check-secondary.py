"""Offline check using the controller inventory and an example trunk."""
import hashlib
import json
from pathlib import Path
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

root = Path(__file__).resolve().parent
env = Environment(loader=FileSystemLoader(root / 'templates'), undefined=StrictUndefined,
                  trim_blocks=True)
variables = yaml.safe_load((root / 'group_vars/all.yml').read_text())
variables['ansible_facts'] = {'default_ipv4': {'interface': 'enp1s0'}}
def render(name):
    return env.get_template(name + '.yaml.j2').render(**variables)

net = yaml.safe_load(render('secondary-netplan'))['network']
assert set(net['vlans']) == {'vlan41', 'vlan42', 'vlan43', 'vlan44'}
assert set(net['bridges']) == {'br-vlan42', 'br-vlan43'}
for name, link in {**net['vlans'], **net['bridges']}.items():
    assert not link['dhcp4'] and not link['dhcp6'] and not link['accept-ra']
    assert link['link-local'] == [] and not {'addresses','routes','gateway4'} & link.keys()
    if name.startswith('br-'):
        assert link['interfaces'] == [name[3:]]
    else:
        assert link['link'] == 'enp1s0' and link['id'] == int(name[4:])
namespace, *nads = yaml.safe_load_all(render('secondary-nads'))
assert namespace['kind'] == 'Namespace'
assert {d['metadata']['name'] for d in nads} == {'vlan42','vlan43','vlan42-l2','vlan43-l2'}
for resource in nads:
    cfg = json.loads(resource['spec']['config'])
    vid = cfg['name'][4:6]
    assert cfg['bridge'] == 'br-vlan' + vid
    if cfg['name'].endswith('-l2'):
        assert cfg['ipam'] == {}
    else:
        assert cfg['ipam'] == dict(type='whereabouts', range=f'10.0.{vid}.0/24',
                                   range_start=f'10.0.{vid}.100', range_end=f'10.0.{vid}.199')
assets = root / 'assets'
checks = {path: digest for digest, path in (l.split() for l in (assets / 'SHA256SUMS').read_text().splitlines() if l.strip())}
for name in ('crds','multus','whereabouts'):
    path = f'./platform/secondary/{name}.yaml'
    data = (assets / path).read_bytes()
    assert hashlib.sha256(data).hexdigest() == checks[path]
    for obj in yaml.safe_load_all(data):
        if obj and obj['kind'] == 'DaemonSet':
            spec = obj['spec']['template']['spec']
            assert spec['hostNetwork']
            for container in spec['containers'] + spec.get('initContainers', []):
                assert '@sha256:' in container['image']
print('Secondary VLANs, bridges, attachments and pinned manifests passed offline checks.')
