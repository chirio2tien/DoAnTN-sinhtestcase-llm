#!/bin/sh
# Lồng giam cho code không tin cậy khi máy chủ không có Docker (src/sandbox/jail.py; báo cáo kiểm thử 03/12/2026, L01:
# bộ chạy dự phòng đọc được /etc/passwd, mã nguồn repo, ra mạng, fork không giới hạn).
#
# Chạy dưới: unshare --user --map-root-user --mount --net --pid --fork --kill-child /bin/sh jail.sh WORK NPROC cmd...
#   --net: namespace mạng riêng, chỉ có lo đang tắt → không ra mạng.
#   --mount + pivot_root: gốc mới trên tmpfs chỉ có /usr, /bin, /lib*, /sbin (chỉ đọc), /dev tối thiểu, /proc của
#     namespace PID riêng, /tmp trống và thư mục chấm WORK gắn ở /work. /etc, /home, repo, /tmp của lượt khác không
#     còn nhìn thấy.
#   Lệnh chạy trong một user namespace lồng bên trong với uid 65534: các mount ở trên bị khóa (không gỡ được để nhìn
#     lại hệ thống file thật) và chương trình không có quyền root trong namespace nào. prlimit giới hạn số tiến trình
#     (fork bomb) và kích thước file ghi ra.
# Lỗi dựng lồng: thoát mã 125, stderr bắt đầu "doantn-jail:".
set -e
WORK="$1"; NPROC="$2"; shift 2
fail() { echo "doantn-jail: $1" >&2; exit 125; }
R=
for d in /mnt /media /srv /opt /var/tmp; do
  case "$WORK/" in "$d"/*) continue ;; esac
  if [ -d "$d" ] && [ ! -L "$d" ]; then R="$d"; break; fi
done
[ -n "$R" ] || fail "không có thư mục để dựng gốc mới"
mount -t tmpfs -o size=8m,mode=755 none "$R" || fail "không gắn được tmpfs"
for d in usr bin lib lib64 lib32 libx32 sbin; do
  if [ -L "/$d" ]; then
    ln -s "$(readlink "/$d")" "$R/$d"
  elif [ -d "/$d" ]; then
    mkdir "$R/$d"
    mount --rbind "/$d" "$R/$d"
    mount -o remount,bind,ro "$R/$d" 2>/dev/null || true
  fi
done
mkdir -p "$R/work" "$R/dev" "$R/tmp" "$R/proc"
mount --bind "$WORK" "$R/work"
for n in null zero urandom random; do
  touch "$R/dev/$n"
  mount --bind "/dev/$n" "$R/dev/$n"
done
ln -s /proc/self/fd "$R/dev/fd"
ln -s /proc/self/fd/0 "$R/dev/stdin"
ln -s /proc/self/fd/1 "$R/dev/stdout"
ln -s /proc/self/fd/2 "$R/dev/stderr"
mount -t tmpfs -o size=16m,mode=1777 none "$R/tmp"
mount -t proc proc "$R/proc"
cd "$R"
mkdir .old
pivot_root . .old
umount -l /.old
rmdir /.old
cd /work
set +e
# giới hạn file ghi ra 64 MB, trừ khi bên gọi đã đặt giới hạn chặt hơn (bộ sinh test cắt output: không nâng lên được)
FSIZE=
[ "$(ulimit -f)" = "unlimited" ] && FSIZE=--fsize=67108864
# không exec: sh giữ vai tiến trình số 1 của namespace PID (tiến trình số 1 bỏ qua tín hiệu không có handler, như
# SIGABRT của abort()); chương trình là tiến trình con, mã thoát = của nó (128 + số tín hiệu khi bị tín hiệu dừng)
unshare --user --map-user=65534 --map-group=65534 prlimit --nproc="$NPROC" $FSIZE -- "$@"
exit $?
