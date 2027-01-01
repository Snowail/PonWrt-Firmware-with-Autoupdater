#!/bin/sh
# Root with an isolated namespace capability, exact native tc binary as argv1.
# Test creates synthetic dummy ports only; never uses a production interface.
set -eu
tc=$(realpath "$1")
exec unshare -n sh -eu -c '
t="$1"
ip link add p0 type dummy
ip link add p1 type dummy
"$t" qdisc add dev p0 clsact
"$t" filter add dev p0 ingress protocol all pref 64990 handle 2 matchall action mirred egress mirror dev p1 cookie aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
"$t" filter add dev p0 ingress protocol all pref 64991 handle 1 matchall action mirred egress mirror dev p1 cookie 12345678901234567890123456789012
"$t" -j filter show dev p0 ingress | grep -q 12345678901234567890123456789012
if "$t" filter add dev p0 egress protocol all pref 64991 handle 1 matchall skip_sw action mirred egress mirror dev p1 cookie 12345678901234567890123456789012; then
 echo "unexpected hardware success on dummy"; exit 1
fi
"$t" filter del dev p0 ingress protocol all pref 64991 handle 1 matchall
r=$("$t" -j filter show dev p0 ingress)
echo "$r" | grep -q aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
if echo "$r" | grep -q 12345678901234567890123456789012; then exit 1; fi
"$t" -j qdisc show dev p0 | grep -q clsact
echo "TC own filter deletion, other filter and qdisc preserved, skip_sw rejects dummy: PASS"
' test "$tc"
