#!/usr/bin/env python3
"""Derive neutral settings and small fail-closed fixes from authenticated APK payload."""
import json,hashlib,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def replace(s,a,b):
    if s.count(a)!=1:raise RuntimeError('pinned upstream anchor changed: '+a[:100])
    return s.replace(a,b)
def make(src,out):
    for rel,h in LOCK['original_payload_sha256'].items():
        p=src/rel
        if p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise RuntimeError('unexpected original file '+rel)
    data={
      'etc/config/ddns':"""config ddns "global"
	option ddns_dateformat "%F %R"
	option ddns_loglines "250"
	option upd_privateip "0"
	option cacert "/etc/ssl/certs/ca-certificates.crt"
""",
      'etc/config/natmap':"""config natmap
	option enable '0'
	option udp_mode '1'
""",
      'etc/config/xfrpc':"""config xfrpc 'common'
	option enabled '0'
	option loglevel '5'
"""}
    # DDNS: no unauthenticated provider download and no traversal via provider
    # identifier. Keep official packed service definitions and Cloudflare.
    s=(src/'usr/bin/ddns').read_text()
    s=s.replace('config_get cacert global \'cacert\' "IGNORE"', '''config_get cacert global 'cacert' "/etc/ssl/certs/ca-certificates.crt"
	[ "$cacert" = "IGNORE" ] && cacert="/etc/ssl/certs/ca-certificates.crt"
	[ -n "$cacert" ] || cacert="/etc/ssl/certs/ca-certificates.crt"''')
    s=s.replace('--ca-certifcate=', '--ca-certificate=')
    # Reject insecure provider downloads and fail closed without overwriting an
    # existing provider/list when TLS, fetch, bounds, or file move fails.
    s=replace(s,'action_update() {',"""light_download() {
        local url="$1" ca="$2" dest="$3" tmp size
        case "$url" in https://*) ;; *) return 5;; esac
        [ -f "$ca" ] || return 5
        umask 077
        tmp="$(mktemp "${dest}.XXXXXX")" || return 5
        if ! uclient-fetch --ca-certificate="$ca" "$url" -O "$tmp"; then
                rm -f "$tmp"; return 5
        fi
        size="$(wc -c < "$tmp")"
        if [ "$size" -lt 1 ] || [ "$size" -gt 2097152 ]; then
                rm -f "$tmp"; return 5
        fi
        chmod 644 "$tmp" && mv -f "$tmp" "$dest" || { rm -f "$tmp"; return 5; }
}
action_update() {""")
    # Exact upstream payload is hash-checked above; replace only the two
    # provider fetch conditionals, not DDNS update scripts themselves.
    for target in ('"${DDNS_PACKAGE_DIR}/list"','"${DDNS_PACKAGE_DIR}/custom/${service}.json"'):
        begin=s.index('\tif [ "$cacert" = "IGNORE" ]; then')
        end=s.index('\n\tfi',begin)+len('\n\tfi')
        s=s[:begin]+'\tlight_download "$url" "$cacert" '+target+s[end:]
    s=s.replace('url="${url}/list"','url="${url}/list"\n\tcase "$url" in https://*) ;; *) echo "HTTPS required" >&2; return 5;; esac')
    s=s.replace('url="${url}/${service}.json"','url="${url}/${service}.json"\n\tcase "$url" in https://*) ;; *) echo "HTTPS required" >&2; return 5;; esac')
    s=s.replace('local service="$1"\n','''local service="$1"
	case "$service" in ''|.*|*..*|*[!A-Za-z0-9_.-]*) usage "4" "Invalid provider identifier";; esac
	[ "${#service}" -le 128 ] || usage "4" "Invalid provider identifier"
''')
    assert '--no-check-certificate' not in s and s.count('HTTPS required')==2 and s.count('Invalid provider identifier')==4
    data['usr/bin/ddns']=s
    # Make mutating DDNS exec permissions write-only and argument scoped.
    acl=json.loads((src/'usr/share/rpcd/acl.d/luci-app-ddns.json').read_text())
    a=acl['luci-app-ddns'];del a['read']['file']['/usr/bin/ddns'];del a['read']['file']['/etc/init.d/ddns']
    a['write']['file']={cmd:['exec'] for cmd in ('/usr/bin/ddns service update','/usr/bin/ddns service install *','/etc/init.d/ddns restart *','/etc/init.d/ddns stop *')}
    data['usr/share/rpcd/acl.d/luci-app-ddns.json']=json.dumps(acl,indent=2)+'\n'
    # Same UCI flags/section types in frontend and backend. No sample server,
    # no sample SSH forwarding. Preserve existing typed UCI sections.
    s=(src/'etc/init.d/xfrpc').read_text()
    for ty in ('tcp','http','https','socks5','iod'):
        s=replace(s,'uci_validate_section xfrpc '+ty+' $section \\', 'uci_validate_section xfrpc "${3:-'+ty+'}" "$section" \\')
        # Generic UI-created entries are default off; typed legacy entries
        # retain existing default-on behavior when explicitly configured.
    s=s.replace("'enabled:bool:1' \\",'"enabled:bool:${4:-1}" \\')
    s=re.sub(r"('end_time:string'|'remote_port:uinteger')([ \t]*\n\t\s*\n\t# if enabled is 0)",r"\1 || return 1\2",s)
    # handlers return without launching a process; generic sections dispatch
    # to exact typed handler with default disabled.
    s=s.replace('service_triggers() {','''handle_ui_xfrpc() {
    local section="$1" output="$2" type
    [ "$section" = common ] && return 0
    config_get type "$section" type
    case "$type" in
        tcp|http|https) "handle_$type" "$section" "$output" xfrpc 0;;
        *) echo "Unsupported proxy type" >&2; return 1;;
    esac
}
guarded_proxy() {
    local section="$1" output="$2" handler="$3"
    "$handler" "$section" "$output" || light_failed=1
}
service_triggers() {''')
    old='''	local conf_file="/var/etc/$NAME.ini"

	> "$conf_file"
	config_load "$NAME"

	uci_validate_section xfrpc xfrpc common \\
			'enabled:bool:0' \\
			'loglevel:uinteger:0'

	if [ $enabled = 0 ]; then
		echo "xfrpc service disabled"
		return
	fi

	config_foreach handle_xfrpc xfrpc "$conf_file"'''
    new='''	local conf_file="/var/etc/$NAME.ini" temporary common_host common_port
	config_load "$NAME"
	uci_validate_section xfrpc xfrpc common \\
			'enabled:bool:0' \\
			'loglevel:uinteger:0' || return 1
	[ "$enabled" = 1 ] || return 0
	config_get common_host common server_addr
	config_get common_port common server_port
	[ -n "$common_host" ] && [ "$common_host" != 0.0.0.0 ] || return 1
	case "$common_port" in ''|*[!0-9]*) return 1;; esac
	[ "$common_port" -ge 1 ] && [ "$common_port" -le 65535 ] || return 1
	umask 077
	mkdir -p /var/etc || return 1
	temporary="$(mktemp /var/etc/xfrpc.ini.XXXXXX)" || return 1
	handle_xfrpc common "$temporary" || { rm -f "$temporary"; return 1; }
	light_failed=0
	config_foreach guarded_proxy xfrpc "$temporary" handle_ui_xfrpc'''
    s=replace(s,old,new)
    for ty in ('tcp','http','https','socks5','iod'):s=replace(s,'config_foreach handle_'+ty+' '+ty+' "$conf_file"','config_foreach guarded_proxy '+ty+' "$temporary" handle_'+ty)
    s=replace(s,'\n\tprocd_open_instance\n','\n\t[ "$light_failed" = 0 ] && "$PROG" verify -c "$temporary" >/dev/null 2>&1 || { rm -f "$temporary"; return 1; }\n\tchmod 600 "$temporary" && mv -f "$temporary" "$conf_file" || { rm -f "$temporary"; return 1; }\n\tprocd_open_instance\n')
    # Check validation before serializing common token, avoid newlines in INI.
    s=replace(s,"'token:string:'\n            ;;","'token:string:' || return 1\n            case \"$token\" in *\"$(printf '\\r')\"*|*'\n'*) return 1;; esac\n            ;;")
    data['etc/init.d/xfrpc']=s
    s=(src/'www/luci-static/resources/view/xfrpc.js').read_text()
    a=s.index("o=s.taboption('init',form.SectionValue");b=s.index("o.value(8",a)
    s=s[:a]+"""o=s.taboption('init',form.Flag,'enabled',_('Enable xfrpc service'));o.default='0';o.rmempty=false;o=s.taboption('init',form.ListValue,'loglevel',_('Log level'));"""+s[b:]
    s=replace(s,"o=s.taboption('general',form.ListValue,'type',","o=s.taboption('general',form.Flag,'enabled',_('Enable proxy'));o.default='0';o.rmempty=false;o.modalonly=true;o=s.taboption('general',form.ListValue,'type',")
    s=replace(s,"o=s.taboption('init',form.Flag,'enabled'","o.password=true;o=s.taboption('init',form.Flag,'enabled'")
    data['www/luci-static/resources/view/xfrpc.js']=s
    for rel,s in data.items():
        p=out/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
        p.chmod(0o600 if rel.startswith('etc/config/') else 0o755 if rel in ('etc/init.d/xfrpc','usr/bin/ddns') else 0o644)
if __name__=='__main__':make(*map(Path,sys.argv[1:]))
