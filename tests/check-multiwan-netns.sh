#!/bin/sh
# Run ONLY as root inside unshare -nm --propagation private bash.
set -e
P=${NFT_QA_ROOT:?set NFT_QA_ROOT}
export LD_LIBRARY_PATH="$P/usr/lib/x86_64-linux-gnu"
N="$P/usr/sbin/nft"
trap 'jobs -p | xargs -r kill 2>/dev/null || :; for n in testlan3 testwan3 testusb3; do ip netns del "$n" 2>/dev/null || :; done' EXIT
for n in testlan3 testwan3 testusb3; do ip netns add "$n"; done
ip link add br-lan type veth peer name lpeer
ip link add wan0 type veth peer name wpeer
ip link add usb0 type veth peer name upeer
ip link set lpeer netns testlan3;ip link set wpeer netns testwan3;ip link set upeer netns testusb3
ip addr add 10.10.0.1/24 dev br-lan;ip addr add 192.0.2.1/24 dev wan0;ip addr add 203.0.113.1/24 dev usb0
for d in br-lan wan0 usb0 lo; do ip link set "$d" up;done
ip netns exec testlan3 sh -c 'ip link set lo up;ip link set lpeer up;ip addr add 10.10.0.2/24 dev lpeer;ip route add default via 10.10.0.1'
ip netns exec testwan3 sh -c 'ip link set lo up;ip link set wpeer up;ip addr add 192.0.2.2/24 dev wpeer;ip route add default via 192.0.2.1;ip addr add 198.18.0.42/32 dev lo;ip addr add 198.18.0.43/32 dev lo'
ip netns exec testusb3 sh -c 'ip link set lo up;ip link set upeer up;ip addr add 203.0.113.2/24 dev upeer;ip route add default via 203.0.113.1;ip addr add 198.18.0.42/32 dev lo;ip addr add 198.18.0.43/32 dev lo'
sysctl -q -w net.ipv4.ip_forward=1
for d in all default br-lan wan0 usb0; do sysctl -q -w net.ipv4.conf.$d.rp_filter=0;done
ip route add default via 192.0.2.2
ip route add default via 192.0.2.2 dev wan0 onlink table 18101
ip route add default via 203.0.113.2 dev usb0 onlink table 18102
ip route add blackhole default table 18199
ip rule add pref 18101 fwmark 0x10000/0xff0000 table 18101
ip rule add pref 18102 fwmark 0x20000/0xff0000 table 18102
ip rule add pref 18199 fwmark 0xff0000/0xff0000 table 18199
"$N" add table ip testnat
"$N" 'add chain ip testnat post { type nat hook postrouting priority srcnat; }'
"$N" 'add rule ip testnat post oifname { wan0, usb0 } masquerade'
# Each WAN synthetic host labels reply with its own name.
for n in testwan3 testusb3;do for dest in 198.18.0.42 198.18.0.43; do ip netns exec "$n" python3 -c 'import socket,sys;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind((sys.argv[2],5555));exec("while True:\n d,a=s.recvfrom(65536)\n s.sendto(sys.argv[1].encode(),a)")' "$n" "$dest" & done;done
sleep .3
"$N" -f /tmp/graphite-mwan-carrier.nft
ip netns exec testlan3 python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);s.sendto(b"a",("198.18.0.42",5555));assert s.recv(100)==b"testwan3";s.sendto(b"b",("198.18.0.43",5555));assert s.recv(100)==b"testusb3";print("carrier PASS")'
"$N" -f /tmp/graphite-mwan-weighted.nft
ip netns exec testlan3 python3 -c 'import socket,collections; sockets=[]; counts=collections.Counter()
for i in range(120):
 s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);sockets.append(s);s.sendto(b"a",("198.18.0.42",5555));r=s.recv(100);counts[r]+=1;s.sendto(b"b",("198.18.0.42",5555));assert s.recv(100)==r
assert 65<=counts[b"testwan3"]<=110,counts;print("weighted and sticky PASS",counts)'
"$N" -f /tmp/graphite-mwan-latency.nft
python3 -c 'import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);s.sendto(b"local",("198.18.0.42",5555));assert s.recv(100)==b"testwan3";print("unmarked local UDP preserved")'
python3 -c 'import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.setsockopt(socket.SOL_SOCKET,socket.SO_MARK,0x00400000);s.settimeout(2);s.sendto(b"dns",("198.18.0.42",5555));assert s.recv(100)==b"testusb3";print("marked DNS socket PASS")'
ip netns exec testlan3 python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);s.sendto(b"a",("198.18.0.42",5555));assert s.recv(100)==b"testusb3";print("latency PASS")'
"$N" -f /tmp/graphite-mwan-failed.nft
ip route replace blackhole default table 18102
ip netns exec testlan3 python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);s.sendto(b"a",("198.18.0.42",5555));assert s.recv(100)==b"testwan3";print("failover PASS")'
ip netns del testlan3;ip netns del testwan3;ip netns del testusb3
jobs -p | xargs -r kill 2>/dev/null || :

