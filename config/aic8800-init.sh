#!/bin/bash
# AIC8800 USB WiFi 开机初始化：MSC 模式切换 + 内核模块加载
# 幂等：只在设备处于 MSC(5721) 时切换；模块已加载则跳过
LOG=/tmp/aic8800-init.log
exec >>"$LOG" 2>&1
echo "=== $(date '+%F %T') aic8800-init start ==="

# 1. 若设备处于 MSC 模式(a69c:5721)，切到 WiFi 模式(a69c:88dd)
if lsusb | grep -qi 'a69c:5721'; then
    echo "MSC mode detected, switching..."
    usb_modeswitch -KQ -v a69c -p 5721
    sleep 3
else
    echo "No MSC device (already WiFi or absent), skip modeswitch"
fi

# 2. 等待 WiFi 模式设备出现(最多 15s)
for i in $(seq 1 15); do
    if lsusb | grep -qi 'a69c:88dd'; then
        echo "WiFi mode device present"
        break
    fi
    sleep 1
done

# 3. 加载内核模块(幂等)
if ! lsmod | grep -q '^aic_load_fw'; then
    modprobe aic_load_fw && echo "aic_load_fw loaded"
else
    echo "aic_load_fw already loaded"
fi
sleep 2
if ! lsmod | grep -q '^aic8800_fdrv'; then
    modprobe aic8800_fdrv && echo "aic8800_fdrv loaded"
else
    echo "aic8800_fdrv already loaded"
fi

sleep 3
echo "=== interfaces ==="
ip link show | grep -E 'wlan|wlx' || echo "NO WLAN interface yet"
echo "=== done ==="
