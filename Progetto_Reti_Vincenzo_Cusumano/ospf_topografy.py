#!/usr/bin/env python
import base64
import os
import time

from mininet.cli import CLI
from mininet.log import info, setLogLevel
from mininet.net import Containernet
from mininet.node import OVSBridge


IMAGE = 'quay.io/frrouting/frr:10.4.5'
HERE = os.path.dirname(os.path.abspath(__file__))

LINKS = [
    ('H1', 'H1-eth0', '192.168.1.10/24', 'R1', 'R1-eth0', '192.168.1.1/24'),
    ('H2', 'H2-eth0', '192.168.5.10/24', 'R5', 'R5-eth0', '192.168.5.1/24'),
    ('R1', 'R1-eth1', '10.0.12.1/24', 'R2', 'R2-eth1', '10.0.12.2/24'),
    ('R1', 'R1-eth2', '10.0.13.1/24', 'R3', 'R3-eth1', '10.0.13.3/24'),
    ('R3', 'R3-eth2', '10.0.35.3/24', 'R5', 'R5-eth1', '10.0.35.5/24'),
]

SWITCH_LINKS = [
    ('R2', 'R2-eth2', '10.0.0.2/24', 'S1', 'S1-eth1'),
    ('R3', 'R3-eth3', '10.0.0.3/24', 'S1', 'S1-eth2'),
    ('R4', 'R4-eth1', '10.0.0.4/24', 'S1', 'S1-eth3'),
    ('R4', 'R4-eth2', '10.0.45.4/24', 'S2', 'S2-eth1'),
    ('R5', 'R5-eth2', '10.0.45.5/24', 'S2', 'S2-eth2'),
]

ROUTERS = ['R1', 'R2', 'R3', 'R4', 'R5']

HOSTS = {
    'H1': '192.168.1.1',
    'H2': '192.168.5.1'
}


def start_frr(router):
    with open(os.path.join(HERE, 'configs', router.name + '.conf')) as f:
        conf = base64.b64encode(f.read().encode()).decode()
    router.cmd('echo %s | base64 -d > /etc/frr/frr.conf' % conf)     
    router.cmd('touch /etc/frr/vtysh.conf')
    router.cmd('chown frr:frr /etc/frr/frr.conf /etc/frr/vtysh.conf')  
    router.cmd("sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons")
    router.cmd('/usr/lib/frr/frrinit.sh start')



def wait_ospf(net, timeout=60):
    info('*** Waiting for OSPF to converge ')
    start = time.time()
    while time.time() - start < timeout:
        ok = all('192.168.1.0/24' in net.get(r).cmd('ip route') and
                 '192.168.5.0/24' in net.get(r).cmd('ip route')
                 for r in ROUTERS)
        if ok:        
            info('done in %.0f s\n' % (time.time() - start))
            return True
        
        info('.')
        time.sleep(1)
    info(' not converged after %d s\n' % timeout)
    return False


def main():
    setLogLevel('info')
    net = Containernet(controller=None)
    info('*** Adding routers and hosts (image %s)\n' % IMAGE)
    for name in ROUTERS:
        net.addDocker(name, dimage=IMAGE, ip=None, network_mode='none',
                      cap_add=['net_admin', 'net_raw', 'sys_admin'],
                      sysctls={'net.ipv4.ip_forward': 1})
    for name in HOSTS:
        net.addDocker(name, dimage=IMAGE, ip=None, network_mode='none')
    S1 = net.addSwitch('S1', cls=OVSBridge)
    S2 = net.addSwitch('S2', cls=OVSBridge)
    info('*** Adding links\n')
    for a, ifa, ipa, b, ifb, ipb in LINKS:
        net.addLink(net.get(a), net.get(b), intfName1=ifa, intfName2=ifb,
                    params1={'ip': ipa}, params2={'ip': ipb})
    for a, ifa, ipa, b, ifb in SWITCH_LINKS:
        net.addLink(net.get(a), net.get(b), intfName1=ifa, intfName2=ifb,
                    params1={'ip': ipa})
    net.start()
    for host, gw in HOSTS.items():
        net.get(host).cmd('ip route add default via %s' % gw)
    info('*** Starting FRRouting on the routers\n')
    for name in ROUTERS:
        start_frr(net.get(name))
    wait_ospf(net)
    CLI(net)
    net.stop()
if __name__ == '__main__':
    main()                
