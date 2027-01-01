#!/usr/bin/env python3
"""Build Graphite search metadata from immutable UI source and LMO catalogs.
Never execute view code or inspect /etc, UCI, live RPC data or user files.
Only recognised static UI labels, descriptions and declared option captions.
"""
import argparse,ast,hashlib,json,re,struct,subprocess,tempfile,warnings
from pathlib import Path
from html import unescape

# JS lexer recognises text/translation literals without evaluating source.
TOKEN=re.compile(r"""(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)|(?P<quoted>'(?:\\[\s\S]|[^'\\])*'|"(?:\\[\s\S]|[^"\\])*")|(?P<template>`(?:\\[\s\S]|[^`\\])*`)|(?P<id>[A-Za-z_$][A-Za-z0-9_$]*)|(?P<sym>[^\s])""")
TEXT_METHODS={'edit','flag','field','toggle','switchAction','button','card','row','details','header','layout','metric','textNote','note','empty','taskTitle','sectionTitle','action','statusBadge','pill','flagPill','labelLink'}
DESC_METHODS={'field':2,'card':1,'row':1,'header':1,'layout':1}
TR={'tr','t','pgText','pgLabel'}
COMMON={'ponwrt.page','ponwrt.controls','ponwrt.icons','ponwrt.maintenance','ponwrt.basic.service','ponwrt.basic.config','ponwrt.routes','ponwrt.search','ponwrt.wan-sampler','ponwrt.dae-guard'}
ALIASES={
 'ULA': ['unique local address','本地 IPv6','IPv6 ULA 前缀','fc00','fd00'],
 '多线路上网':['Multi-WAN','加权分流','负载均衡','故障切换','低延迟选路','规则选路'],
 'VLAN': ['虚拟局域网','802.1q','tagged','标签','VID'],
 'PPPoE':['拨号','宽带账号','宽带密码','拨号上网','broadband'],
 'IPv6':['ipv6','双栈','地址','v6'],
 '前缀委派':['prefix delegation','DHCPv6-PD','PD','委派 IPv6 前缀'],
 '源路由':['source routing','source route'],
 '桥接':['bridge','桥接模式','光猫桥接'],
 'DHCP':['动态地址','自动分配地址','address allocation','动态主机配置'],
 'SLAAC':['SLAA','自动地址配置','stateless auto configuration'],
 'RA':['router advertisement','路由器通告'],
 'DNS':['域名解析','resolver','nameserver'],
 'SmartDNS':['智能 DNS','上游 DNS','DNS over HTTPS','DoH','DoT'],
 '上游':['upstream','dns server','resolver'],
 '自定义域名':['domain rule','host override','域名映射','DNS 规则'],
 '防火墙':['firewall','安全规则','filtering'],
 '端口转发':['port forwarding','DNAT','端口映射'],
 'DMZ':['暴露主机','DMZ host','demilitarized zone'],
 '交换机':['switch','交换端口','LAN port'],
 '游戏机':['game console','PSV','PlayStation','Nintendo','Xbox'],
 '公网访问':['remote access','外网访问','内网穿透'],
 '动态域名':['DDNS','dynamic DNS'],
 '反向隧道':['FRP','xfrpc','reverse tunnel'],
 'NATMap':['STUN','端口穿透','内网映射'],
 '虚拟局域网':['ZeroTier','virtual LAN'],
 'VPN':['WireGuard','VPN','虚拟专用网络','远程连接','隧道','公钥','配置二维码'],
 'WireGuard':['VPN','虚拟专用网络','远程连接','隧道'],
 'GeoIP':['地理数据库','IP database','GeoIP','地理位置'],
 'GeoSite':['地理数据库','domain database','GeoSite','域名库'],
 'Doona':['DAE panel','管理面板','自动启动','dashboard'],
 'IPTV':['电视','直播','television','OTT','组播','单播'],
 '频道':['channel','M3U','订阅','playlist'],
 'SMB':['文件共享','Samba','ksmbd','Windows share'],
 'FTP':['文件共享','vsftpd','file transfer'],
 'USB':['U盘','移动存储','外设','USB disk'],
 '格式化':['format','文件系统','mkfs','ext4','exFAT','FAT32'],
 '分区':['partition','GPT','MBR'],
 '挂载':['mount','fstab','磁盘','storage'],
 '移动网络':['mobile network','4G','5G','tethering','iPhone','Android'],
 '打印机':['printer','p910nd','printing'],
 '网络唤醒':['Wake on LAN','WoL','magic packet'],
 '系统与时间':['system time','时钟','NTP'],
 '时间同步':['NTP','time synchronization','123'],
 '密钥':['key','密钥'],
 '公钥':['public key'],
 'SSH 公钥':['SSH key','SSH 密钥','密钥上传','authorized keys','SSH public keys'],
 'SSH 密钥':['SSH key','SSH 公钥','密钥上传','authorized keys'],
 '证书':['certificate','TLS','HTTPS','根证书'],
 '首次配置':['wizard','setup','初次配置','初始化'],
 '校准':['BOSA','RI','calibration','身份分区','restore'],
 '实时连接':['conntrack','connections','active sessions'],
 '连接诊断':['diagnostics','ping','dig','traceroute','iperf3'],
 '硬件':['hardware','CPU','NPU','PPE','性能'],
 '超频':['overclock','frequency','clock','MHz'],
 '备份':['backup','restore','升级','firmware'],
 '更新':['update','upgrade','固件'],
 '重启':['reboot','restart'],
}
def clean(s):
 if not isinstance(s,str):return ''
 s=unescape(re.sub(r'<[^>]{1,120}>',' ',s));s=re.sub(r'\s+',' ',s).strip()
 # No static URL/URI credentials, file paths, IP literals, example tokens,
 # command lines, JS source fragments or huge blobs in the search catalog.
 if not 2<=len(s)<=240 or not re.search(r'[A-Za-z\u3400-\u9fff]',s):return ''
 if re.match(r'^(?:https?://|[a-z]+://|/|\.\.?/|[0-9a-f]{32,}$|[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+$)',s,re.I):return ''
 if re.search(r'(?i)(?:https?|ss|trojan|vless)://[^\s]+|-----BEGIN |(?:token|password|secret)=\S+',s):return ''
 return s
def decode(token):
 try:
  with warnings.catch_warnings():
   warnings.simplefilter('ignore',SyntaxWarning);return ast.literal_eval(token)
 except (ValueError,SyntaxError):return ''
def tokens(source):
 return [(m.lastgroup,decode(m.group()) if m.lastgroup=='quoted' else m.group()) for m in TOKEN.finditer(source) if m.lastgroup not in ('comment','template')]
def parts(ts,start,op='(',cl=')'):
 # Split one syntactic list at top-level commas. Bounded, no source eval.
 if start>=len(ts) or ts[start][1]!=op:return []
 out=[];stack=[];k=start+1
 close={'(':')','[':']','{':'}'}
 for i in range(start+1,min(len(ts),start+100000)):
  typ,v=ts[i]
  if typ!='quoted':
   if v in close:stack.append(close[v])
   elif v in (')',']','}'):
    if not stack:
     if v==cl:return out+[ts[k:i]]
     return []
    if stack.pop()!=v:return []
   elif v==',' and not stack:out.append(ts[k:i]);k=i+1
 return []
def sfh(s):
 b=re.sub(r'[ \t\n]+',' ',s.strip()).encode();m=0xffffffff
 if not b:return None
 H=len(b);i=0
 def u16(off):return b[off]|(b[off+1]<<8)
 def signed(v):return v if v<128 else v-256
 for _ in range(len(b)//4):
  H=(H+u16(i))&m;t=((u16(i+2)<<11)^H)&m;H=((H<<16)^t)&m;H=(H+(H>>11))&m;i+=4
 n=len(b)&3
 if n==3:
  H=(H+u16(i))&m;H=(H^(H<<16))&m;H=(H^(signed(b[i+2])<<18))&m;H=(H+(H>>11))&m
 if n==2:
  H=(H+u16(i))&m;H=(H^(H<<11))&m;H=(H+(H>>17))&m
 if n==1:
  H=(H+signed(b[i]))&m;H=(H^(H<<10))&m;H=(H+(H>>1))&m
 for shift,right in [(3,5),(4,17),(25,6)]:
  H=(H^(H<<shift))&m;H=(H+(H>>right))&m
 return H
def read_lmo(paths):
 result={}
 for p in sorted(paths):
  d=p.read_bytes()
  if len(d)<4:continue
  off=struct.unpack('>I',d[-4:])[0]
  if off>len(d)-4 or (len(d)-4-off)%16:continue
  for pos in range(off,len(d)-4,16):
   key,_val,start,size=struct.unpack('>IIII',d[pos:pos+16])
   if key and start+size<=off and size<=4096:
    try:result[key]=d[start:start+size].decode()
    except UnicodeDecodeError:pass
 return result
def literal(arg):
 return arg[0][1] if len(arg)==1 and arg[0][0]=='quoted' else ''
def labels(arg,catalog):
 if not arg:return []
 a=literal(arg)
 if a:return [clean(a)] if clean(a) else []
 if len(arg)>2 and arg[0][0]=='id' and arg[0][1] in TR|{'_'} and arg[1][1]=='(':
  aa=parts(arg,1);x=literal(aa[0]) if aa else '';y=literal(aa[1]) if len(aa)>1 else ''
  if arg[0][1]=='_':
   yy=catalog.get(sfh((y+'\x01' if y else '')+x),'')
   return list(dict.fromkeys(filter(None,[clean(x),clean(yy)])))
  return list(dict.fromkeys(filter(None,[clean(x),clean(y)])))
 return []
def aliases(ls):
 result=[]
 for k,vals in ALIASES.items():
  if any((re.search(r'(?<![A-Za-z0-9])'+re.escape(k)+r'(?![A-Za-z0-9])',x,re.I) if k.isascii() else k in x) for x in ls):result.append(k)
 return list(dict.fromkeys(result))
def extract(source,catalog):
 ts=tokens(source);records=[]
 # First-party VPN uses compact icon-first task rows and native dialogs.
 vpn_rows='function line(icon,title,hint,node)' in source
 icon_metric='function metric(icon,label,value,foot)' in source
 vpn_methods={'line','btn','showModal'} if vpn_rows else set()
 def add(ls,kind='text',option='',tab='',detail=()):
  ls=list(dict.fromkeys(x for x in ls if x));detail=list(dict.fromkeys(x for x in detail if x and x not in ls))
  if not ls:return
  rec={'labels':ls,'kind':kind}
  if option:rec['option']=option
  if tab:rec['tab']=tab
  if detail:rec['detail']=detail
  kw=aliases(ls+detail)
  if kw:rec['terms']=kw
  records.append(rec)
 for i,(typ,name) in enumerate(ts[:-1]):
  if typ!='id' or ts[i+1][1]!='(':continue
  if name not in TEXT_METHODS|TR|vpn_methods|{'_','option','taboption','tab','value','facts','choose','E'}:continue
  aa=parts(ts,i+1)
  if not aa:continue
  if name=='_' or name in TR:
   add(labels([(typ,name)]+ts[i+1:i+2]+[x for n,arg in enumerate(aa) for x in (([('sym',',')] if n else [])+arg)]+[('sym',')')],catalog))
  elif name in ('option','taboption'):
   n=2 if name=='option' else 3
   if len(aa)<=n:continue
   option=literal(aa[n-1]);tab=literal(aa[0]) if name=='taboption' else ''
   if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',option or ''):option=''
   if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',tab or ''):tab=''
   add(labels(aa[n],catalog),'field',option,tab,labels(aa[n+1],catalog) if len(aa)>n+1 else [])
  elif name=='tab':
   add(labels(aa[1],catalog) if len(aa)>1 else [],'section','',literal(aa[0]))
  elif name=='value':
   if len(aa)>1:add(labels(aa[1],catalog),'choice')
  elif name in ('facts','choose') and aa[0] and aa[0][0][1]=='[':
   for row in parts(aa[0],0,'[',']'):
    rr=parts(row,0,'[',']')
    if rr:
     idx=0 if name=='facts' else 1
     if len(rr)>idx:add(labels(rr[idx],catalog),'field' if name=='facts' else 'choice')
  elif name=='E':
   if literal(aa[0]) in ('h1','h2','h3','h4','p','label','summary','small','strong','button','span') and len(aa)>2:
    add(labels(aa[2],catalog),'text')
  elif name in vpn_methods:
   if name=='line' and len(aa)>2:add(labels(aa[1],catalog),'field',detail=labels(aa[2],catalog))
   elif name in ('btn','showModal'):add(labels(aa[0],catalog),'action' if name=='btn' else 'section')
  elif name in TEXT_METHODS:
   idx=1 if name in ('taskTitle','flag') or name=='metric' and icon_metric else 0
   if len(aa)<=idx:continue
   kind='field' if name in ('edit','flag','field','toggle','switchAction','metric') else 'section' if name in ('card','header','layout','details','taskTitle','sectionTitle','row') else 'action' if name in ('button','action') else 'text'
   d=DESC_METHODS.get(name)
   add(labels(aa[idx],catalog),kind,detail=labels(aa[d],catalog) if d is not None and len(aa)>d else [])
 return records
def gather(roots):
 files={};menus={};lmos={}
 for root in roots:
  resource=root/'www/luci-static/resources'
  if resource.is_dir():
   for f in resource.rglob('*.js'):
    if f.is_file() and not f.is_symlink() and f.stat().st_size<524288:
     rel=f.relative_to(resource).as_posix();files[rel]=f
  for f in (root/'usr/share/luci/menu.d').glob('*.json'):
   if f.is_file() and not f.is_symlink():menus[f.name]=f
  for f in (root/'usr/lib/lua/luci/i18n').glob('*.zh-cn.lmo'):
   if f.is_file() and not f.is_symlink():lmos[f.name]=f
 return files,menus,lmos
def build(roots):
 files,menus,lmos=gather(roots);catalog=read_lmo(lmos.values())
 views={};known=set();english_by_zh={};route_labels={}
 for p in menus.values():
  data=json.loads(p.read_text())
  for route,n in data.items():
   title=clean(n.get('title'));translated=clean(catalog.get(sfh(title),'') if title else '')
   if title:route_labels[route]=list(dict.fromkeys(filter(None,[title,translated])))
   action=n.get('action',{})
   if action.get('type')=='view' and isinstance(action.get('path'),str):known.add(action['path'])
 # Include exact route views and reviewed shared components recursively.
 for view in sorted(known):
  path='view/'+view+'.js'
  if path not in files:continue
  todo=[path];seen=set();records=[]
  while todo:
   rel=todo.pop()
   if rel in seen or rel not in files:continue
   seen.add(rel);src=files[rel].read_text(errors='replace');records.extend(extract(src,catalog))
   for req in re.findall(r"""['"]require ([A-Za-z0-9_.-]+)(?: as [A-Za-z_$][\w$]*)?['"]\s*;""",src):
    if req in COMMON:continue
    if req.startswith(('ponwrt.','daeuniverse.','ddns.','firewall.','tools.','view.')):
     todo.append(req.replace('.','/')+'.js')
   if rel=='view/network/interfaces.js':
    todo.extend(x for x in files if x.startswith('protocol/') and x.endswith('.js'))
  # Specific field records supersede free-floating duplicates; retain every
  # distinct native option/tab, with static descriptions for text search.
  best={}
  priority={'field':5,'section':4,'action':3,'choice':2,'text':1}
  for r in records:
   label=r['labels'][0].casefold();key=(label,r.get('option',''),r.get('tab',''))
   old=best.get(key)
   if old is None or priority[r['kind']]>priority[old['kind']]:
    best[key]=r
   elif old:
    for k in ('labels','detail','terms'):
     if k in r:old[k]=list(dict.fromkeys(old.get(k,[])+r[k]))
  values=list(best.values())
  specific={x for r in values if r['kind']!='text' for x in r['labels']+r.get('detail',[])}
  values=[r for r in values if r.get('option') or r['kind']!='text' or not any(x in specific for x in r['labels'])]
  # Generic global buttons are not useful route results. Keep named settings,
  # controls and all meaningful static explanatory text.
  generic={'保存','取消','关闭','确认','返回','重置','删除','save','cancel','close','ok','confirm','reset','delete','back','apply','none'}
  values=[r for r in values if not all(x.casefold() in generic for x in r['labels'])]
  # A bounded deterministic index. More than 1500 records for one view is a
  # build issue rather than silently indexing arbitrary data.
  if len(values)>1500:raise RuntimeError('unbounded search view '+view)
  for r in values:
   r['id']=hashlib.sha256(json.dumps([view,r.get('option'),r.get('tab'),r['labels'][0]],ensure_ascii=False).encode()).hexdigest()[:16]
   if len(r['labels'])>1:
    en=next((x for x in r['labels'] if not re.search(r'[\u3400-\u9fff]',x)),None)
    zh=next((x for x in r['labels'] if re.search(r'[\u3400-\u9fff]',x)),None)
    if en and zh:english_by_zh[zh]=en
  views[view]=sorted(values,key=lambda x:(-priority[x['kind']],x['labels'][0],x['id']))
 # Reuse actual translations for identical direct-Chinese first-party labels.
 for records in views.values():
  for r in records:
   if len(r['labels'])==1 and r['labels'][0] in english_by_zh:r['labels'].append(english_by_zh[r['labels'][0]])
 return {'schema':1,'glossary':ALIASES,'routes':route_labels,'views':views}
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--rootfs',type=Path);p.add_argument('--source',type=Path,required=True)
 p.add_argument('--apk',type=Path);p.add_argument('--base',type=Path);p.add_argument('--feed',type=Path)
 p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 with tempfile.TemporaryDirectory(prefix='ponwrt-search-') as td:
  roots=[]
  if a.rootfs:roots.append(a.rootfs)
  else:
   assert a.apk and a.base and a.feed
   # Immutable verified build inputs only. Read package metadata and extract
   # candidate LuCI apps/protocol definitions, never execute package scripts.
   selected={}
   for folder in (a.base,a.feed):
    for f in sorted([*folder.glob('luci-*.apk'),*folder.glob('ponwrt-tv-*.apk'),*folder.glob('ponwrt-ui-*.apk')]):
     if not re.match(r'(?:luci-(?:app-|mod-|base-|proto-|lib-daeuniverse-|i18n-.*-zh-cn-)|ponwrt-tv-|ponwrt-ui-)',f.name):continue
     info=json.loads(subprocess.check_output([str(a.apk),'adbdump','--format','json',str(f)]))['info']
     selected[info['name']]=f
   if len(selected)>128:raise RuntimeError('too many LuCI candidate inputs')
   for name,f in sorted(selected.items()):
    d=Path(td)/name;d.mkdir()
    subprocess.run([str(a.apk),'--allow-untrusted','extract','--no-chown','--destination',str(d),str(f)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
    roots.append(d)
  roots.append(a.source)
  index=build(roots)
  data=json.dumps(index,ensure_ascii=False,separators=(',',':'),sort_keys=True)+'\n'
  if len(data.encode())>2*1024*1024:raise RuntimeError('search index exceeds 2 MiB')
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(data)
  print('Search index:',len(index['views']),'views',sum(map(len,index['views'].values())),'static entries',len(data.encode()),'bytes')
if __name__=='__main__':main()
