#!/bin/sh
set -eux
uname -a
cat /etc/openwrt_release
mihomo -v
yq --version
for i in $(seq 1 90); do pidof netifd >/dev/null && break; sleep 1; done
ip tuntap add dev ramprobe mode tun
ip link del ramprobe
ip netns add client
ip netns add server
ip link add lan2 type veth peer name client0
ip link set client0 netns client
ip link add uplink0 type veth peer name server0
ip link set server0 netns server
ip link set uplink0 up
ip addr add 10.33.0.1/24 dev uplink0
ip netns exec server ip link set lo up
ip netns exec server ip link set server0 up
ip netns exec server ip addr add 10.33.0.2/24 dev server0
ip netns exec server ip addr add 11.23.45.67/32 dev lo
ip route replace 11.23.45.67/32 via 10.33.0.2 dev uplink0
ip netns exec server ip route replace default via 10.33.0.1
ip link set lan2 up
for i in $(seq 1 20);do ip link show br-lan >/dev/null 2>&1 && break; sleep 1;done
ip link set lan2 master br-lan
ip netns exec client ip link set lo up
ip netns exec client ip link set client0 up
ip netns exec client ip addr add 192.168.9.25/24 dev client0
ip netns exec client ip route replace default via 192.168.9.1
ip addr show br-lan
/etc/init.d/uhttpd restart || true
sleep 4
netstat -lnt || true
ip netns exec client curl -sS -o /dev/null --max-time 15 -w 'LAN_HTTP=%{http_code}\n' http://192.168.9.1/cgi-bin/luci/ || true
mkdir -p /tmp/checkwww
printf 'D840N-TCP-OK\n' >/tmp/checkwww/index.html
ip netns exec server /usr/sbin/uhttpd -p 11.23.45.67:18080 -h /tmp/checkwww -f >/tmp/test-backend.log 2>&1 &
ip netns exec server /usr/sbin/dnsmasq --no-daemon --no-hosts --no-resolv --listen-address=11.23.45.67 --bind-interfaces --address=/d840n.test/192.0.2.44 --user=root >/tmp/test-dns.log 2>&1 &
mkdir -p /etc/nikki/profiles
cat >/etc/nikki/profiles/ramtest.yaml <<'YAML'
mode: rule
log-level: info
proxies: []
proxy-groups: []
rules:
  - MATCH,DIRECT
YAML
uci set nikki.config.profile='file:ramtest.yaml'
uci set nikki.config.enabled='1'
uci set nikki.proxy.enabled='1'
uci set nikki.mixin.ui_url=''
uci set nikki.mixin.ui_path=''
uci set nikki.mixin.log_level='info'
uci set nikki.mixin.dns_enabled='0'
uci set nikki.proxy.ipv6_proxy='0'
uci set nikki.proxy.ipv4_dns_hijack='0'
uci set nikki.proxy.ipv6_dns_hijack='0'
uci commit nikki
/etc/init.d/nikki restart
for i in $(seq 1 45);do nft list table inet nikki >/dev/null 2>&1 && break; sleep 1;done
cat /var/log/nikki/app.log
nft list tables
nft list ruleset | grep -E 'tproxy|7892' | head -22
ip rule show
tcp=$(ip netns exec client curl -fsS --max-time 12 http://11.23.45.67:18080/); test "$tcp" = D840N-TCP-OK
ip netns exec client nslookup d840n.test 11.23.45.67 > /tmp/test-dns.answer 2>&1 || true
cat /tmp/test-dns.answer;grep -q 192.0.2.44 /tmp/test-dns.answer
nft list chain inet nikki lan_tproxy;tail -30 /var/log/nikki/core.log
grep -F '[TCP]' /var/log/nikki/core.log | grep -F '11.23.45.67:18080'
grep -F '[UDP]' /var/log/nikki/core.log | grep -F '11.23.45.67:53'
printf '\nRAM_GUEST_CHECK_PASS\n'
