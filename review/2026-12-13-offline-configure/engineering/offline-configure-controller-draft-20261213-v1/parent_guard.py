import ctypes,os,signal,sys
parent=int(sys.argv[1])
libc=ctypes.CDLL(None,use_errno=True)
if libc.prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent:
    raise SystemExit(125)
os.execve("/usr/bin/unshare",["unshare","--mount","--net","--pid","--fork","--kill-child=SIGKILL","--propagation","private","--","/bin/sh",*sys.argv[2:]],os.environ)
