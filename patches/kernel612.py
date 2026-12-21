#!/usr/bin/env python3
"""内核 6.12 cfg80211 API 兼容 + 单接口设备 probe 修复。

用法: python3 patches/kernel612.py /path/to/aic8800-wifi
对 gtxaspec/aic8800-wifi 源码做精确字符串替换，每段带唯一性断言。
"""
import sys, os

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/aic8800-wifi"
FDRV = os.path.join(ROOT, "USB/driver_fw/drivers/aic8800/aic8800_fdrv")


def patch(path, old, new, label):
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        s = f.read()
    n = s.count(old)
    assert n == 1, f"[{label}] expected 1 occurrence, got {n}"
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(s.replace(old, new, 1))
    print(f"OK {label}")


main = os.path.join(FDRV, "rwnx_main.c")
radar = os.path.join(FDRV, "rwnx_radar.c")
usb = os.path.join(FDRV, "aicwf_usb.c")

# 1. cfg80211_ch_switch_notify: 6.12 起为 3 参数
patch(main,
      '#if (LINUX_VERSION_CODE >= HIGH_KERNEL_VERSION3)\n'
      '\t\tcfg80211_ch_switch_notify(vif->ndev, &csa->chandef, 0, 0);',
      '#if (LINUX_VERSION_CODE >= KERNEL_VERSION(6, 12, 0))\n'
      '\t\tcfg80211_ch_switch_notify(vif->ndev, &csa->chandef, 0);\n'
      '#elif (LINUX_VERSION_CODE >= HIGH_KERNEL_VERSION3)\n'
      '\t\tcfg80211_ch_switch_notify(vif->ndev, &csa->chandef, 0, 0);',
      "ch_switch_notify")

# 2. cfg80211_ch_switch_started_notify: 6.12 起为 5 参数
patch(main,
      '#if LINUX_VERSION_CODE >= HIGH_KERNEL_VERSION4\n'
      '\t\tcfg80211_ch_switch_started_notify(dev, &csa->chandef, 0, params->count, false, 0);',
      '#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 12, 0)\n'
      '\t\tcfg80211_ch_switch_started_notify(dev, &csa->chandef, 0, params->count, false);\n'
      '#elif LINUX_VERSION_CODE >= HIGH_KERNEL_VERSION4\n'
      '\t\tcfg80211_ch_switch_started_notify(dev, &csa->chandef, 0, params->count, false, 0);',
      "ch_switch_started_notify")

# 3. start_radar_detection 回调：6.12 多一个 int link_id
patch(main,
      'int rwnx_cfg80211_start_radar_detection(struct wiphy *wiphy,\n'
      '                                         struct net_device *dev,\n'
      '                                         struct cfg80211_chan_def *chandef\n'
      '                                     #if (LINUX_VERSION_CODE >= KERNEL_VERSION(3, 15, 0))\n'
      '                                         , u32 cac_time_ms\n'
      '                                     #endif\n'
      '                                         )',
      'int rwnx_cfg80211_start_radar_detection(struct wiphy *wiphy,\n'
      '                                         struct net_device *dev,\n'
      '                                         struct cfg80211_chan_def *chandef\n'
      '                                     #if (LINUX_VERSION_CODE >= KERNEL_VERSION(3, 15, 0))\n'
      '                                         , u32 cac_time_ms\n'
      '                                     #endif\n'
      '                                     #if (LINUX_VERSION_CODE >= KERNEL_VERSION(6, 12, 0))\n'
      '                                         , int link_id\n'
      '                                     #endif\n'
      '                                         )',
      "start_radar_detection")

# 4. cfg80211_cac_event 两处调用：6.12 多一个 link_id 参数
for ev in ("NL80211_RADAR_CAC_FINISHED", "NL80211_RADAR_CAC_ABORTED"):
    patch(radar,
          ev + ', GFP_KERNEL);',
          ev + ', GFP_KERNEL\n'
          '#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 12, 0)\n'
          ', 0\n'
          '#endif\n'
          ');',
          "cac_event " + ev)

# 5. 纯 WiFi 单接口设备：bNumInterfaces 检查改为 1（保留 CONFIG_USB_BT 以维持 id_table）
patch(usb,
      '#ifdef CONFIG_USB_BT\n'
      '    if (usb->actconfig->desc.bNumInterfaces != 3)\n'
      '#else\n'
      '    if (usb->actconfig->desc.bNumInterfaces != 1)\n'
      '#endif',
      '#ifdef CONFIG_USB_BT\n'
      '    if (usb->actconfig->desc.bNumInterfaces != 1)\n'
      '#else\n'
      '    if (usb->actconfig->desc.bNumInterfaces != 1)\n'
      '#endif',
      "interface count")

print("ALL PATCHES APPLIED")
