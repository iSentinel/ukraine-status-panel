set -eu
jail="$1"
mount --bind "$jail" "$jail"
bind_ro() {
  mount --bind "$1" "$jail$1"
  mount -o remount,bind,ro,nosuid,nodev "$jail$1"
}
for root in /root/.cache/esphome/idf/frameworks/5.5.6 /root/.cache/esphome/idf/tools /root/.cache/esphome/idf/penvs/5.5.6 /root/.cache/esphome/idf/component_mirror /root/.cache/esphome/idf/root_managed_components/idf5.5 /root/.local/share/uv/python/cpython-3.12.12-linux-x86_64-gnu; do
  bind_ro "$root"
done
mount -t tmpfs -o size=512m,nr_inodes=32768,uid=65534,gid=65534,mode=0700,nosuid,nodev,exec tmpfs "$jail/work"
mount --bind /dev/urandom "$jail/dev/urandom"
mount -o remount,bind,ro,nosuid,noexec "$jail/dev/urandom"
mount --bind /dev/null "$jail/dev/null"
mount -o remount,bind,rw,nosuid,noexec "$jail/dev/null"
mount -t proc -o ro,nosuid,nodev,noexec,hidepid=2 proc "$jail/proc"
mount -o remount,bind,ro,nosuid,nodev "$jail"
exec /usr/bin/env -i PATH=/usr/bin:/bin HOME=/work TMPDIR=/work PYTHONDONTWRITEBYTECODE=1 IDF_TARGET=esp32s3 IDF_VERSION=5.5.6 IDF_PATH=/root/.cache/esphome/idf/frameworks/5.5.6 IDF_TOOLS_PATH=/work/idf-tools IDF_COMPONENT_CACHE_PATH=/work/cache /usr/bin/setpriv --no-new-privs /usr/sbin/chroot --userspec=65534:65534 --groups=65534 "$jail" /root/.cache/esphome/idf/penvs/5.5.6/bin/python -I -B /review/guest.py
