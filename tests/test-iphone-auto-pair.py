#!/usr/bin/env python3
# Real event script with isolated fake USB sysfs and utility commands.
import argparse,os,socket,subprocess,tempfile,time,shutil
from pathlib import Path
R=Path(__file__).resolve().parents[1]
P=argparse.ArgumentParser();P.add_argument('--qemu');P.add_argument('--rootfs');a=P.parse_args()
with tempfile.TemporaryDirectory(prefix='iphone-qa-') as td:
    t=Path(td);sys=t/'sys';run=t/'run';lockdown=t/'lockdown';socks=t/'sock';bin=t/'bin';bin.mkdir();sys.mkdir()
    log=t/'log';log.write_text('');listed=t/'listed';listed.write_text('');daemon=t/'running'
    def cmd(name,code):
        p=bin/name;p.write_text('#!/bin/sh\n'+code);p.chmod(0o755);return p
    # On WSL no host Lua is installed; use native ARM64 firmware interpreter
    # for the descriptor parser with either host shell or ARM64 shell run.
    lua=shutil.which('lua')
    if a.rootfs and (a.qemu or not lua):
        qemu=a.qemu or shutil.which('qemu-aarch64-static')
        assert qemu
        cmd('lua',f'exec "{qemu}" -L "{a.rootfs}" "{a.rootfs}/usr/bin/lua5.1" "$@"')
    elif not lua:
        raise RuntimeError('Need Lua 5.1 or --rootfs and qemu-aarch64-static')
    if a.rootfs:
        qemu=a.qemu or shutil.which('qemu-aarch64-static')
        assert qemu
        # Directly exercise production BusyBox tr, rather than host GNU tr.
        cmd('tr',f'exec "{qemu}" -L "{a.rootfs}" "{a.rootfs}/bin/busybox" tr "$@"')
    cmd('pidof',f'[ -f "{daemon}" ] && echo 123')
    cmd('sleep','/bin/sleep 0.18')
    cmd('fake-usbmuxd',':')
    cmd('fake-init',f'''echo "$1" >> "{log}"
case "$1" in start) touch "{daemon}";chmod 2775 "{lockdown}";; stop) rm -f "{daemon}";; *) exit 2;;esac''')
    cmd('idevice_id',f'''[ "$*" = "-l" ] || exit 2
cat "{listed}"''')
    cmd('idevicepair',f'''[ "$#" = 3 ] && [ "$1" = -u ] || exit 2
echo "PAIR $2 $3" >> "{log}"
case "$(cat "{t}/mode-$2" 2>/dev/null)" in
pending) echo 'ERROR: Please accept the trust dialog on the screen of device dummy, then attempt to pair again.';exit 1;;
unlock) echo 'ERROR: Could not validate because a passcode is set.';exit 1;;
deny) echo 'ERROR: Device dummy said that the user denied the trust dialog.';exit 1;;
success) [ "$3" = validate ] || (umask 022;printf 'synthetic-record' > "{lockdown}/$2.plist");echo SUCCESS;;
*) exit 1;;
esac''')
    source=(R/'overlay/usr/libexec/ponwrt-iphone-tether').read_text()
    for old,new in {'SYS=/sys/bus/usb/devices':f'SYS={sys}','RUN=/var/run/ponwrt-iphone':f'RUN={run}','LOCKDOWN=/etc/lockdown':f'LOCKDOWN={lockdown}','SOCKET=/var/run/usbmuxd':f'SOCKET={socks}','INIT=/etc/init.d/usbmuxd':f'INIT={bin}/fake-init','ID=/usr/bin/idevice_id':f'ID={bin}/idevice_id','PAIR=/usr/bin/idevicepair':f'PAIR={bin}/idevicepair','DAEMON=/usr/sbin/usbmuxd':f'DAEMON={bin}/fake-usbmuxd','$3 == 0':f'$3 == {os.getuid()}'}.items():
        assert old in source;source=source.replace(old,str(new))
    worker=t/'worker.sh';worker.write_text(source);worker.chmod(0o755)
    env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'])
    listener=socket.socket(socket.AF_UNIX);listener.bind(str(socks))
    sh=['sh'] if not a.qemu else [a.qemu,'-L',a.rootfs,a.rootfs+'/bin/busybox','ash']
    def run_cmd(*args):return subprocess.run(sh+[str(worker),*args],env=env,text=True,capture_output=True,timeout=20,check=True).stdout.strip()
    # Execute the actual late-boot init start() through the selected shell,
    # redirecting just its helper path into the isolated fixture.
    init=t/'boot-init.sh'
    init.write_text((R/'overlay/etc/init.d/ponwrt-iphone').read_text().replace(
        '/usr/libexec/ponwrt-iphone-tether boot',f'{" ".join(sh)} "{worker}" boot'))
    assert 'START=99' in init.read_text()
    def boot():
        started=time.monotonic()
        subprocess.run(sh+['-c','. "$1"; start','boot',str(init)],env=env,
                       capture_output=True,timeout=20,check=True)
        assert time.monotonic()-started < 1.0, 'boot init blocked'

    apple1='00008110-1234567890AbcDef';apple2='00008120-fedcba9876543210'
    def add(key,ident,dev,vid='05ac',pid='12a8',mux=True):
        p=sys/key;p.mkdir(exist_ok=True)
        for n,v in [('idVendor',vid),('idProduct',pid),('serial',ident.replace('-','').upper()),('busnum','1'),('devnum',str(dev))]:(p/n).write_text(v+'\n')
        if mux:
            i=sys/(key+':1.0');i.mkdir(exist_ok=True)
            for n,v in [('bInterfaceClass','ff'),('bInterfaceSubClass','fe'),('bInterfaceProtocol','02')]:(i/n).write_text(v+'\n')
    def descriptors(key, mux=True, invalid=None):
        p=sys/key/'descriptors'
        def cfg(value,*interfaces):
            data=b''.join(bytes([9,4,num,0,0,*classes,0]) for num,classes in enumerate(interfaces))
            n=len(data)+9
            return bytes([9,2,n&255,n>>8,len(interfaces),value,0,0x80,50])+data
        ptp=(6,1,1);audio=(1,1,0);hid=(3,1,1)
        muxif=(255,254,2) if mux else (255,254,1)
        data=bytes([18,1,0,2,0,0,0,64,0xac,5,0xa8,0x12,0,1,1,2,3,4])+cfg(1,ptp)+cfg(2,audio,hid)+cfg(3,ptp,muxif)+cfg(4,ptp,muxif,(255,253,1))
        if invalid=='truncate':data=data[:-1]
        elif invalid=='pid':data=data[:10]+bytes([0xa9])+data[11:]
        elif invalid=='zero':data=data[:27]+bytes([0])+data[28:]
        elif invalid=='extra':data=data+bytes([0,4,0xff,0xfe,2])
        p.write_bytes(data)
    def event(key,action='add',product='5ac/12a8/100'):run_cmd('event',action,'/devices/platform/usb1/'+key,product)
    def disconnect(key):
        for p in [sys/key,*sys.glob(key+':*')]:
            if p.exists():shutil.rmtree(p)
        event(key,'remove')
    def mode(ident,value):(t/f'mode-{ident}').write_text(value)
    def wait(pred,secs=20):
        until=time.monotonic()+secs
        while time.monotonic()<until:
            if pred():return
            time.sleep(.08)
        raise AssertionError((run_cmd('status'),log.read_text()))
    def phase(key,value):return f'{key} {value}' in run_cmd('status').splitlines()
    def lines():return log.read_text().splitlines()
    def idle():
        if not (run/'worker.lock').exists():return True
        return subprocess.run(['flock','-n',str(run/'worker.lock'),'true']).returncode==0
    boot();time.sleep(.3);assert not lines() and not run.exists()
    add('1-1',apple1,1,pid='024f');event('1-1',product='5ac/24f/100')
    add('1-2',apple1,2,mux=False);event('1-2')
    add('1-3',apple1,3,vid='1234');event('1-3')
    boot();time.sleep(.3);assert not lines() and not run.exists() and not run_cmd('status')
    for bad in ('truncate','pid','zero','extra'):
        descriptors('1-2',invalid=bad);event('1-2')
        assert not lines() and not run_cmd('status')
    descriptors('1-2',mux=False);event('1-2')
    assert not lines() and not run_cmd('status')
    # Initial config 1 exposes only PTP; mux appears in alternate configs 3/4.
    # Worker should begin immediately and leave actual USB selection to usbmuxd.
    add('1-2',apple1,4,mux=False);descriptors('1-2')
    i=sys/'1-2:1.0';i.mkdir()
    for n,v in [('bInterfaceClass','06'),('bInterfaceSubClass','01'),('bInterfaceProtocol','01')]:(i/n).write_text(v+'\n')
    listed.write_text(apple1+'\n');mode(apple1,'unlock')
    boot();event('1-2:1.0');wait(lambda:phase('1-2','unlock'))
    mode(apple1,'pending');wait(lambda:phase('1-2','waiting_trust'))
    assert apple1 not in run_cmd('status')
    event('1-2');event('1-2:1.0')
    mode(apple1,'success');wait(lambda:phase('1-2','trusted'));wait(idle)
    assert lines().count('start')==1 and (lockdown/(apple1+'.plist')).read_text()=='synthetic-record'
    assert lockdown.stat().st_mode&0o777==0o700 and (lockdown/(apple1+'.plist')).stat().st_mode&0o777==0o600
    assert socks.stat().st_mode&0o777==0o600
    n=len(lines());event('1-2');wait(idle);assert len(lines())==n
    add('1-4',apple2,5);listed.write_text(apple1+'\n'+apple2+'\n');mode(apple2,'deny')
    event('1-4');wait(lambda:phase('1-4','denied'));wait(idle)
    assert lines().count('start')==1 and phase('1-2','trusted')
    d=sum(x.startswith('PAIR '+apple2) for x in lines());event('1-4');wait(idle);assert sum(x.startswith('PAIR '+apple2) for x in lines())==d
    disconnect('1-2');wait(idle);assert daemon.exists() and phase('1-4','denied')
    disconnect('1-4');wait(lambda:not daemon.exists());wait(idle);assert lines().count('stop')==1
    add('1-2',apple1,6);listed.write_text(apple1+'\n');boot();wait(lambda:phase('1-2','trusted'));wait(idle)
    assert 'PAIR '+apple1+' validate' in lines()
    n=len(lines());boot();event('1-2');time.sleep(.3);wait(idle);assert len(lines())==n
    disconnect('1-2');wait(lambda:not daemon.exists());wait(idle)
    add('1-2',apple1,7);listed.write_text(apple2+'\n');n=sum(x.startswith('PAIR ') for x in lines());event('1-2')
    wait(lambda:phase('1-2','timeout'));wait(idle);assert sum(x.startswith('PAIR ') for x in lines())==n
    event('1-2');wait(idle);assert sum(x.startswith('PAIR ') for x in lines())==n
    disconnect('1-2');wait(lambda:not daemon.exists());wait(idle)
    daemon.touch();add('1-2',apple1,8);listed.write_text(apple1+'\n');event('1-2');wait(lambda:phase('1-2','trusted'));wait(idle)
    n=lines().count('stop');disconnect('1-2');wait(idle);assert daemon.exists() and lines().count('stop')==n;daemon.unlink()
    outside=t/'outside';outside.write_text('sentinel');(lockdown/'unsafe.plist').symlink_to(outside)
    add('1-2',apple1,9);event('1-2');wait(lambda:phase('1-2','error'));wait(idle);assert outside.read_text()=='sentinel' and not daemon.exists()
    assert 'unpair' not in log.read_text()
    listener.close()
    print('PASS event worker: late boot/no device/duplicates/cold plugged, selective mux interface, unlock/trust pending/accept, duplicate, multiple devices, denial, last detach, replug validation, mismatch/timeout, manual daemon and private credentials')
