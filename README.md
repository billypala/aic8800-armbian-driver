# AIC8800 USB WiFi 驱动（Armbian / kernel 6.12）

让 AIC8800 芯片 USB 无线网卡在 Armbian 6.12 内核上被识别为 `wlan*` 接口。适用于玩客云 onecloud（S805 / armv7l）等小主机。

## 适用条件

| 项 | 值 |
|---|---|
| 系统 | Armbian / Debian trixie（`/var` 为真实目录） |
| 内核 | 6.12.x（已适配 6.12 cfg80211 API 变更） |
| 网卡 | AIC8800DC/DW，USB ID `a69c:88dd`（初始为 `a69c:5721` MSC 模式） |
| 芯片批次 | 含 MCU1 老批次（`chip_id=7, chip_mcu_id=1`） |

> 目标只是让系统识别到无线接口，不含连接 WiFi / 建热点。

## 一键安装

```bash
git clone https://github.com/billypala/aic8800-armbian-driver
cd aic8800-armbian-driver
bash install.sh
```

脚本依次完成：装依赖 → USB 模式切换 → NetworkManager 隔离 eth0 → 拉源码+打补丁 → 编译 → 装固件和模块 → 开机自启。

## 关键原理

### 1. USB 模式切换
网卡插入后默认是 U 盘模式（`a69c:5721`），需切到 WiFi 模式：
```bash
usb_modeswitch -KQ -v a69c -p 5721
# 结果: a69c:88dd AICSemi AIC8800DC
```

### 2. 三类补丁缺一不可
| 补丁 | 作用 |
|---|---|
| `patches/kernel612.py` | 适配 6.12 的 `cfg80211_ch_switch_notify` 等 4 个 API 签名变化；纯 WiFi 单接口 probe 修复 |
| `patches/mcu1.py` | MCU1 老批次：关闭 DPD 校准（ `-110` 超时）、启用 flash DPD 结果校验、开 cache |

两个脚本都接收源码路径参数，逐段精确替换并带唯一性断言，可安全重复运行。

### 3. 固件放置（两个坑）
- 驱动用**裸文件名**请求固件，固件除放 `/lib/firmware/aic8800/` 外，必须在 `/lib/firmware/` 根目录也放一份。
- MCU1 路径会请求**无后缀**的 `fmacfw_patch_8800dc.bin`，需从 `_u02.bin` 复制一份。

### 4. NetworkManager 隔离 eth0（重要）
CWNAS 等系统的 WiFi 开关依赖 NetworkManager + nmcli。安装 NM 后必须让它忽略 `eth0`，否则重启可能抢管网卡导致 SSH 断连：
```ini
# /etc/NetworkManager/conf.d/99-cwnas-ignore-eth0.conf
[keyfile]
unmanaged-devices=interface-name:eth0;interface-name:docker0;interface-name:lo
```
本机网络继续由 netplan/systemd-networkd 管理，NM 只管 wlan。

### 5. 开机自启
`aic8800-init.service` 开机执行 `aic8800-init.sh`：幂等做模式切换 + 模块加载，不依赖源码目录。

## 验证

```bash
iw dev                          # 应看到 Interface wlx...（predictable name）
lsmod | grep aic                # aic8800_fdrv + aic_load_fw
dmesg | grep -iE 'aic|8800'     # 应见 "New interface create wlan0"
nmcli radio wifi                # enabled（装了 NetworkManager 时）
```

若反复 modprobe 后卡在 `bin upload fail: -32`，硬复位 USB 再重新切模式：
```bash
usbreset 002/003                # 格式 BBB/DDD
usb_modeswitch -KQ -v a69c -p 5721
modprobe -r aic8800_fdrv aic_load_fw; modprobe aic_load_fw; modprobe aic8800_fdrv
```

## 目录结构

```
.
├── README.md
├── install.sh                  # 一键安装
├── patches/
│   ├── kernel612.py            # 内核 6.12 API 兼容 + 单接口 probe
│   └── mcu1.py                 # MCU1 老批次
└── config/
    ├── aic8800-init.sh         # 开机初始化
    ├── aic8800-init.service    # systemd 服务
    ├── aic8800.conf            # modules-load.d
    └── 99-cwnas-ignore-eth0.conf
```

## 授权

MITNC-1.0（MIT + NO CLAUDE），见 [LICENSE](LICENSE)。协议原文：[the-shop/mitnc](https://github.com/the-shop/mitnc)。
