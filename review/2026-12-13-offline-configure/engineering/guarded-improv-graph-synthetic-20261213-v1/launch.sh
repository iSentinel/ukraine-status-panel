set -eu
mount --bind "$1" "$1"
mount -t tmpfs -o size=256m,nr_inodes=16384,uid=65534,gid=65534,mode=0700,nosuid,nodev,noexec tmpfs "$1/run"
mount -o remount,bind,ro,nosuid,nodev "$1"
ulimit -n 256
export HOME=/run/home TMPDIR=/run ESPHOME_DATA_DIR=/run/data ESPHOME_NOGITIGNORE=1
/usr/bin/unshare --pid --fork --kill-child=SIGKILL -- /usr/bin/setpriv --no-new-privs /usr/sbin/chroot --userspec=65534:65534 --groups=65534 "$1" /opt/esphome-2026.11.0/bin/python -I -B /review/guest.py
mount --bind "$1/run" "$1/run"
mount -o remount,bind,ro,nosuid,nodev,noexec "$1/run"
/usr/bin/python3 -I -B "$2" "$3" "$4" --source "$1/run/build" --destination "$5"
