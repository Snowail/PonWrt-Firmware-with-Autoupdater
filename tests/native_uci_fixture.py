"""Synthetic UCI state with the exact native ARM64 rpcd changes tuple format.

Keep distinct option operation sequences and section creation order. Verified
against native rpcd in disposable ARM64 root (not a live router).
"""
def mutate(config, pending, method, args):
    c = args['config']
    sid = args.get('section')
    cfg = config.setdefault(c,{})
    delta = pending.setdefault(c,[])
    if method == 'add':
        named = bool(args.get('name'))
        sid = args.get('name') or 'cfgfixture'+str(max([x['.index'] for x in cfg.values()]+[-1])+1)
        if sid in cfg:
            raise AssertionError('duplicate section')
        cfg[sid] = {'.type':args['type'],'.name':sid,'.index':max([x['.index'] for x in cfg.values()]+[-1])+1,'.anonymous':not named}
        delta.append(['set' if named else 'add',sid,args['type']])
    if method in ('add','set'):
        assert sid in cfg
        for k,v in args.get('values',{}).items():
            old=cfg[sid].get(k)
            if isinstance(v,list):
                if k in cfg[sid]:delta.append(['remove',sid,k])
                delta.extend(['list-add',sid,k,item] for item in v)
                if v:cfg[sid][k]=v
                else:cfg[sid].pop(k,None)
            elif v=='':
                if k in cfg[sid]:
                    delta.append(['remove',sid,k]);cfg[sid].pop(k)
            elif v!=old:
                if isinstance(old,list):delta.append(['remove',sid,k])
                delta.append(['set',sid,k,v]);cfg[sid][k]=v
    elif method=='delete' and sid in cfg:
        if args.get('options'):
            for k in args['options']:
                if k in cfg[sid]:delta.append(['remove',sid,k]);cfg[sid].pop(k)
        else:delta.append(['remove',sid]);cfg.pop(sid)
    elif method=='order':
        # No ordinary staged plan uses reorder.
        delta.append(['order',sid])
    return {'section':sid} if method=='add' else {}
