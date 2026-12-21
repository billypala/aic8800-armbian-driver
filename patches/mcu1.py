#!/usr/bin/env python3
"""MCU1 老批次补丁（AIC8800DC/DW, chip_mcu_id=1）。

用法: python3 patches/mcu1.py /path/to/aic8800-wifi
逐段精确替换，每段验证唯一性；就地修改源码，幂等（重复运行会检测已打补丁）。
"""
import sys, os

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/aic8800-wifi"
DST = os.path.join(ROOT, "USB/driver_fw/drivers/aic8800/aic8800_fdrv/aicwf_compat_8800dc.c")

with open(DST, "r", encoding="utf-8", errors="surrogateescape") as f:
    s = f.read()

if "aicwf_dpd_fw_calib" in s:
    print("MCU1 patch already applied, skip")
    sys.exit(0)

repls = []

# 1. moduleparam 头文件
repls.append((
    '#include "rwnx_main.h"',
    '#include <linux/moduleparam.h>\n#include "rwnx_main.h"',
    "include moduleparam.h",
))

# 2. patch_tbl_wifisetting 数组开头加 wdt
repls.append((
    'u32 patch_tbl_wifisetting[][2] =\n{\n    #if !defined(CONFIG_FPGA_VERIFICATION)',
    'u32 patch_tbl_wifisetting[][2] =\n{\n'
    '    {0x0004, 0x00020010}, //wdt_reboot_type, wdt_period_sec\n'
    '    #if !defined(CONFIG_FPGA_VERIFICATION)',
    "wdt entry",
))

# 3. patch_tbl_wifisetting 数组结尾加 0x0084
repls.append((
    '    {0x00b0, 0xAD180100},\n};',
    '    {0x00b0, 0xAD180100},\n    {0x0084, 0x00000040},\n};',
    "0x0084 entry",
))

# 4. valid_check 变量声明
repls.append((
    '    uint32_t bit_mask[4];\n    int i;\n    if (valid_out) {',
    '    uint32_t bit_mask[4];\n'
    '    uint32_t dpd_info_read_addr = 0xfe004;\n'
    '    uint32_t boot_argc_read_addr = 0x1220f0;\n'
    '    uint32_t flash_size_mem_addr = 0x40038030;\n'
    '    uint8_t flash_size = 0;\n'
    '    int i;\n'
    '    if (valid_out) {',
    "valid_check vars",
))

# 5. valid_check 内 issue71 逻辑（插在 testmode 块结束、init misc ram 之前）
repls.append((
    '\t    cfg_base = RAM_LMAC_FW_ADDR + 0x0164;\n'
    '    }\n'
    '    // init misc ram',
    '\t    cfg_base = RAM_LMAC_FW_ADDR + 0x0164;\n'
    '    }\n'
    '    if (testmode != FW_RFTEST_MODE) {\n'
    '        AICWFDBG(LOGINFO, "issue71: checking legacy V3 DPD result\\n");\n'
    '        ret = rwnx_send_dbg_mem_read_req(rwnx_hw, boot_argc_read_addr, &cfm);\n'
    '        if (ret) {\n'
    '            AICWFDBG(LOGERROR, "boot argc [0x%x] rd fail: %d\\n", boot_argc_read_addr, ret);\n'
    '            return ret;\n'
    '        }\n'
    '        AICWFDBG(LOGINFO, "issue71: boot argc=0x%x\\n", cfm.memdata);\n'
    '        if (cfm.memdata & 0x10) {\n'
    '            if (valid_out) {\n'
    '                *valid_out = 1;\n'
    '            }\n'
    '            AICWFDBG(LOGINFO, "issue71: boot arguments mark DPD result valid\\n");\n'
    '            return ret;\n'
    '        }\n'
    '        if (chip_mcu_id) {\n'
    '            ret = rwnx_send_dbg_mem_read_req(rwnx_hw, flash_size_mem_addr, &cfm);\n'
    '            if (ret) {\n'
    '                AICWFDBG(LOGERROR, "flash size[0x%x] rd fail: %d\\n", flash_size_mem_addr, ret);\n'
    '                return ret;\n'
    '            }\n'
    '            flash_size = cfm.memdata & 0xff;\n'
    '            if (flash_size == 0x16) {\n'
    '                dpd_info_read_addr += 0x4300000;\n'
    '            } else if (flash_size == 0x15) {\n'
    '                dpd_info_read_addr += 0x4100000;\n'
    '            } else if (flash_size == 0x18) {\n'
    '                dpd_info_read_addr += 0x4700000;\n'
    '            } else {\n'
    '                dpd_info_read_addr += 0x4100000;\n'
    '            }\n'
    '            ret = rwnx_send_dbg_mem_read_req(rwnx_hw, dpd_info_read_addr, &cfm);\n'
    '            if (ret) {\n'
    '                AICWFDBG(LOGERROR, "dpd info [0x%x] rd fail: %d\\n", dpd_info_read_addr, ret);\n'
    '                return ret;\n'
    '            }\n'
    '            AICWFDBG(LOGINFO,\n'
    '                "issue71: flash size=0x%x, DPD info [0x%x]=0x%x\\n",\n'
    '                flash_size, dpd_info_read_addr, cfm.memdata);\n'
    '            if (cfm.memdata & (1<<7)) {\n'
    '                if (valid_out) {\n'
    '                    *valid_out = 1;\n'
    '                }\n'
    '                AICWFDBG(LOGINFO, "issue71: legacy V3 flash DPD result is valid\\n");\n'
    '            }\n'
    '            return ret;\n'
    '        }\n'
    '    }\n'
    '    // init misc ram',
    "issue71 valid check block",
))

# 6. module_param
repls.append((
    '#ifdef CONFIG_DPD\nint aicwf_dpd_calib_8800dc',
    'int aicwf_dpd_fw_calib = 0;\n'
    'module_param(aicwf_dpd_fw_calib, int, 0660);\n\n'
    '#ifdef CONFIG_DPD\nint aicwf_dpd_calib_8800dc',
    "module_param dpd calib",
))

# 7. dpd_calib skip 逻辑（带函数签名前缀精确定位 8800dc 函数，避开 8800dw 同构函数）
repls.append((
    'int aicwf_dpd_calib_8800dc(struct rwnx_hw *rwnx_hw, rf_misc_ram_lite_t *dpd_res)\n'
    '{\n'
    '    int ret = 0;\n'
    '    uint32_t fw_addr, boot_type;\n'
    '    int valid_flag;\n'
    '    ret = aicwf_misc_ram_valid_check_8800dc(rwnx_hw, &valid_flag);\n'
    '    if (ret) {\n'
    '        AICWFDBG(LOGINFO, "misc ram check fail: %d\\n", ret);\n'
    '        return ret;\n'
    '    }\n'
    '    if (valid_flag) {\n'
    '        AICWFDBG(LOGINFO, "misc ram valid, skip calib process\\n");\n'
    '        return ret;\n'
    '    }\n'
    '    ret = aicwf_plat_calib_load_8800dc(rwnx_hw);',
    'int aicwf_dpd_calib_8800dc(struct rwnx_hw *rwnx_hw, rf_misc_ram_lite_t *dpd_res)\n'
    '{\n'
    '    int ret = 0;\n'
    '    uint32_t fw_addr, boot_type;\n'
    '    int valid_flag;\n'
    '    ret = aicwf_misc_ram_valid_check_8800dc(rwnx_hw, &valid_flag);\n'
    '    if (ret) {\n'
    '        AICWFDBG(LOGINFO, "misc ram check fail: %d\\n", ret);\n'
    '        return ret;\n'
    '    }\n'
    '    if (valid_flag) {\n'
    '        AICWFDBG(LOGINFO, "misc ram valid, skip calib process\\n");\n'
    '        return ret;\n'
    '    }\n'
    '    // calib fw start (FNCALL 0x130009) hangs single-interface DC/DW dongles\n'
    '    if (!aicwf_dpd_fw_calib) {\n'
    '        AICWFDBG(LOGERROR, "skip calib fw start, misc ram init only\\n");\n'
    '        return aicwf_misc_ram_init_8800dc(rwnx_hw);\n'
    '    }\n'
    '    ret = aicwf_plat_calib_load_8800dc(rwnx_hw);',
    "dpd calib skip",
))

# 8. cache_mem_addr 声明
repls.append((
    '    const u32 mem_addr = 0x40500000;\n    struct dbg_mem_read_cfm rd_mem_addr_cfm;',
    '    const u32 mem_addr = 0x40500000;\n'
    '    const u32 cache_mem_addr = 0x40100020;\n'
    '    struct dbg_mem_read_cfm rd_mem_addr_cfm;',
    "cache_mem_addr decl",
))

# 9. cache 启用逻辑
repls.append((
    '    if (((rd_mem_addr_cfm.memdata >> 25) & 0x01UL) == 0x00UL) {\n'
    '        chip_mcu_id = 1;\n'
    '    }\n\n'
    '    ret = rwnx_send_dbg_mem_read_req(rwnx_hw, 0x00000020, &rd_mem_addr_cfm);',
    '    if (((rd_mem_addr_cfm.memdata >> 25) & 0x01UL) == 0x00UL) {\n'
    '        chip_mcu_id = 1;\n'
    '    }\n\n'
    '    if (chip_mcu_id) {\n'
    '        ret = rwnx_send_dbg_mem_read_req(rwnx_hw, cache_mem_addr, &rd_mem_addr_cfm);\n'
    '        if (ret) {\n'
    '            AICWFDBG(LOGERROR, "%x rd fail: %d\\n", mem_addr, ret);\n'
    '            return;\n'
    '        }\n'
    '        rd_mem_addr_cfm.memdata |= 0x01;\n'
    '        ret = rwnx_send_dbg_mem_write_req(rwnx_hw, cache_mem_addr, rd_mem_addr_cfm.memdata);\n'
    '        if (ret) {\n'
    '            AICWFDBG(LOGERROR, "%x write fail: %d\\n", cache_mem_addr, ret);\n'
    '            return;\n'
    '        }\n'
    '    }\n\n'
    '    ret = rwnx_send_dbg_mem_read_req(rwnx_hw, 0x00000020, &rd_mem_addr_cfm);',
    "cache enable block",
))

# 10. chip 日志
repls.append((
    '\tAICWFDBG(LOGINFO, "chip_id=%x, chip_sub_id=%x\\n", chip_id, chip_sub_id);',
    '\tAICWFDBG(LOGINFO, "chip_id=%x, chip_mcu_id=%x, chip_sub_id=%x\\n",\n'
    '\t\tchip_id, chip_mcu_id, chip_sub_id);\n'
    '\tAICWFDBG(LOGINFO,\n'
    '\t\t"issue71: using complete pre-SDK-V5/V3 DC/DW firmware and loader profile\\n");',
    "chip id log",
))

ok = True
for old, new, label in repls:
    cnt = s.count(old)
    if cnt != 1:
        print("FAIL [%s] occurrences=%d (expected 1)" % (label, cnt))
        ok = False
        continue
    s = s.replace(old, new, 1)
    print("OK   [%s]" % label)

if not ok:
    print("ABORT: some replacements failed")
    sys.exit(1)

with open(DST, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write(s)
print("WROTE %s (%d bytes)" % (DST, len(s)))
