#!/bin/bash
# Cập nhật máy chủ lên một commit của main, làm đúng các bước ở deploy/README.md mục "Cập nhật phiên bản".
# GitHub Actions gọi qua SSH bằng khóa bị khóa cứng vào script này (forced command), SHA nằm trong lệnh SSH:
#   ssh root@<máy chủ> <sha 40 ký tự>
# Chạy tay: sudo /usr/local/sbin/doantn-cap-nhat <sha>
# Cài: sudo install -m 755 deploy/cap_nhat.sh /usr/local/sbin/doantn-cap-nhat (chép lại mỗi khi file này đổi).
set -euo pipefail
trap '' HUP   # Actions ngắt SSH giữa chừng thì vẫn làm hết, không bỏ máy chủ ở trạng thái dở

SHA="${SSH_ORIGINAL_COMMAND:-${1:-}}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "Cần SHA đủ 40 ký tự, nhận: '$SHA'"; exit 2; }

REPO=/opt/doantn
ON_DINH=/opt/doantn-ban-on-dinh.txt
HEALTH=http://127.0.0.1:8765/api/health

exec 9>/run/doantn-cap-nhat.lock
flock -n 9 || { echo "Đang có lượt cập nhật khác"; exit 3; }

app() { sudo -u doantn "$@"; }
cd "$REPO"

OLD=$(app git rev-parse HEAD)
app git fetch -q --depth 50 origin main
app git cat-file -e "$SHA^{commit}" 2>/dev/null || { echo "Không thấy $SHA trên origin/main"; exit 4; }
if [ "$OLD" = "$SHA" ]; then echo "Máy chủ đã ở $SHA"; exit 0; fi

chuyen() {  # chuyen <commit đích> <commit đang chạy>
    app git checkout -q -B main "$1"
    app .venv/bin/pip install -q -r requirements.txt
    if ! app git diff --quiet "$2" "$1" -- docker/; then
        echo "docker/ đổi: dựng lại image sandbox"
        app docker build -q -t doantn-sandbox docker/
    fi
    systemctl restart doantn || true   # preflight lỗi thì dịch vụ không lên; kiem_tra bắt được
}

kiem_tra() {  # /api/health trả ok và sandbox chạy bằng Docker, chờ tối đa 60 giây
    for _ in $(seq 30); do
        if curl -fsS -m 5 "$HEALTH" | python3 -c \
            'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("ok") and d["sandbox"]["mode"] == "docker" else 1)' \
            2>/dev/null; then
            return 0
        fi
        sleep 2
    done
    return 1
}

echo "Cập nhật ${OLD:0:7} -> ${SHA:0:7}"
echo "$OLD" >> "$ON_DINH"
systemctl start doantn-backup
chuyen "$SHA" "$OLD"
if kiem_tra; then
    echo "Xong: máy chủ chạy ${SHA:0:7}"
    exit 0
fi

echo "Bản ${SHA:0:7} không lên. Log dịch vụ:"
journalctl -u doantn -n 30 --no-pager || true
echo "Quay về ${OLD:0:7}"
chuyen "$OLD" "$SHA"
if kiem_tra; then echo "Đã quay về ${OLD:0:7}"; else echo "LỖI: quay về ${OLD:0:7} cũng không lên"; fi
exit 1
