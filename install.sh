#!/bin/bash
# AIC8800 USB WiFi 一键安装（Armbian / kernel 6.12 / gtxaspec 驱动）
# 用法: bash install.sh
set -e

SRC_DIR=/tmp/aic8800-wifi
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
KVER=$(uname -r)
MODDIR=/lib/modules/$KVER/kernel/drivers/net/wireless/aic8800

echo "=== [1/7] 依赖 ==="
export DEBIAN_FRONTEND=noninteractive
# 若 locale.gen 开启了大量 locale，先精简避免 dpkg 卡死
if [ "$(grep -vcE '^\s*#|^\s*$' /etc/locale.gen 2>/dev/null || echo 0)" -gt 10 ]; then
    cp -f /etc/locale.gen /etc/locale.gen.bak
    printf 'C.UTF-8 UTF-8\nen_US.UTF-8 UTF-8\nzh_CN.UTF-8 UTF-8\n' > /etc/locale.gen
    dpkg --configure locales >/dev/null 2>&1 || true
fi
apt-get update -qq
apt-get install -y -qq build-essential linux-headers-current-meson usb-modeswitch network-manager

echo "=== [2/7] USB 模式切换 (MSC 5721 -> WiFi 88dd) ==="
lsusb | grep -qi 'a69c:5721' && usb_modeswitch -KQ -v a69c -p 5721
for i in $(seq 1 15); do
    lsusb | grep -qi 'a69c:88dd' && break
    sleep 1
done
lsusb | grep -i aic8800 || { echo "未发现 AIC8800 网卡"; exit 1; }

echo "=== [3/7] NetworkManager 隔离 eth0（保住 SSH）==="
mkdir -p /etc/NetworkManager/conf.d
cp -f "$REPO_DIR/config/99-cwnas-ignore-eth0.conf" /etc/NetworkManager/conf.d/
systemctl restart NetworkManager

echo "=== [4/7] 源码与补丁 ==="
[ -d "$SRC_DIR" ] || git clone -q https://github.com/gtxaspec/aic8800-wifi "$SRC_DIR"
cd "$SRC_DIR"
python3 "$REPO_DIR/patches/kernel612.py" "$SRC_DIR"
python3 "$REPO_DIR/patches/mcu1.py" "$SRC_DIR"

echo "=== [5/7] 编译 ==="
make -C "$SRC_DIR/USB/driver_fw/drivers/aic8800" -j2 >/tmp/aic-make.log 2>&1 || { tail -30 /tmp/aic-make.log; exit 1; }

echo "=== [6/7] 安装固件与模块 ==="
cp -a "$SRC_DIR/USB/driver_fw/fw/aic8800" "$SRC_DIR/USB/driver_fw/fw/aic8800DC" \
      "$SRC_DIR/USB/driver_fw/fw/aic8800D80" "$SRC_DIR/USB/driver_fw/fw/aic8800D80X2" \
      /lib/firmware/aic8800/
# 驱动按裸文件名请求固件，必须在 /lib/firmware/ 根目录也放一份
cp -a "$SRC_DIR/USB/driver_fw/fw/aic8800DC/." /lib/firmware/
# 补无后缀版本（MCU1 路径会请求 fmacfw_patch_8800dc.bin）
cp -f /lib/firmware/fmacfw_patch_8800dc_u02.bin /lib/firmware/fmacfw_patch_8800dc.bin
cp -f /lib/firmware/fmacfw_patch_tbl_8800dc_u02.bin /lib/firmware/fmacfw_patch_tbl_8800dc.bin

mkdir -p "$MODDIR"
install -p -m 644 "$SRC_DIR/USB/driver_fw/drivers/aic8800/aic_load_fw/aic_load_fw.ko" "$MODDIR/"
install -p -m 644 "$SRC_DIR/USB/driver_fw/drivers/aic8800/aic8800_fdrv/aic8800_fdrv.ko" "$MODDIR/"
depmod -a "$KVER"

echo "=== [7/7] 开机自启 ==="
install -p -m 755 "$REPO_DIR/config/aic8800-init.sh" /usr/local/bin/aic8800-init.sh
install -p -m 644 "$REPO_DIR/config/aic8800-init.service" /etc/systemd/system/aic8800-init.service
install -p -m 644 "$REPO_DIR/config/aic8800.conf" /etc/modules-load.d/aic8800.conf
systemctl daemon-reload
systemctl enable --now aic8800-init.service
sleep 8

echo "=== 验证 ==="
iw dev | grep Interface || echo " WARN: 未发现无线接口"
ip -4 addr show eth0 | grep inet
curl -k -s -o /dev/null -w 'cwnas=%{http_code}\n' https://127.0.0.1:9081/ping || true
echo "完成"
