#!/usr/bin/env python3
"""Generate an opt-in, device-specific RAM calibration experiment.

Input is a private decoded factory blob, never source code. No input produces
empty hooks, preventing an old experiment from leaking into the next build.
The generated includes exist only in the disposable kernel build tree.
"""
import json
import os
from pathlib import Path
import re
import sys


def generate(kernel, source=None):
    base = kernel / 'drivers/net/wireless/realtek'
    paths = [base / 'rtl8192cd/board-calibration-test.inc',
             base / 'g6_wifi_driver/platform/rtk_ap/board-calibration-test.inc']
    for path in paths:
        path.write_text('/* No board calibration experiment selected. */\n')
    if source is None:
        return
    raw = source.read_bytes()
    if len(raw) > 65536:
        raise ValueError('calibration input too large')
    data = json.loads(raw)
    arrays = ['pwrlevelCCK_A', 'pwrlevelCCK_B', 'pwrlevelHT40_1S_A',
              'pwrlevelHT40_1S_B', 'pwrdiffOFDM', 'pwrlevel_TSSICCK_A',
              'pwrlevel_TSSICCK_B', 'pwrlevel_TSSIHT40_1S_A',
              'pwrlevel_TSSIHT40_1S_B']
    scalars = ['_xcap', 'ther', 'thermal1', 'thermal2']
    flags = ['bDPPathAOK', 'bDPPathBOK']
    pwsf = ['pwsf_2g_a', 'pwsf_2g_b']
    luts = [f'lut_2g_{parity}_{path}{group}' for path in 'ab'
            for parity in ('even', 'odd') for group in range(3)]
    five = ['xcap', '5G_bw40_1s_tssi_A', '5G_bw40_1s_tssi_B',
            '5G_GAIN_DIFF_A', '5G_GAIN_DIFF_B', '5G_CW_DIFF_A', '5G_CW_DIFF_B',
            '5G_rx_gain_low', '5G_rx_gain_mid', '5G_rx_gain_high',
            'thermalA', 'thermalB']
    expected = {'cal_flag', *arrays, *scalars, *flags, *pwsf, *luts, *five}
    if set(data) != expected or data['cal_flag']['value'] != '1':
        raise ValueError('invalid calibration schema or factory validity flag')

    def value(key, length, band):
        row = data[key]
        text = row['value']
        if (row['band'] != band or row['bytes'] != length or
                not isinstance(text, str) or len(text) != length):
            raise ValueError('invalid field metadata: ' + key)
        return text

    def hexes(key, count):
        text = value(key, count * 2, '2g')
        if not re.fullmatch(r'[0-9A-Fa-f]+', text):
            raise ValueError('invalid byte array: ' + key)
        return list(bytes.fromhex(text))

    def decimal(key, length, band, maximum):
        text = value(key, length, band)
        if not re.fullmatch(r'[0-9]+', text) or int(text, 10) > maximum:
            raise ValueError('invalid decimal scalar: ' + key)
        return int(text, 10)

    def copy_array(lines, name, target, numbers, ctype='unsigned char'):
        lines.append(f'  static const {ctype} cal_{name}[] = {{' +
                     ','.join(hex(v) for v in numbers) + '};')
        lines.append(f'  BUILD_BUG_ON(sizeof({target}) != sizeof(cal_{name}));')
        lines.append(f'  memcpy({target}, cal_{name}, sizeof(cal_{name}));')

    two = ['if (GET_CHIP_VER(priv) == VERSION_8192F) {']
    for key in arrays:
        copy_array(two, key, 'priv->pmib->dot11RFEntry.' + key, hexes(key, 14))
    for key in scalars:
        length = 3 if key == '_xcap' else 2
        target = {'_xcap': 'xcap', 'thermal1': 'thermal[0]',
                  'thermal2': 'thermal[1]'}.get(key, key)
        number = decimal(key, length, '2g', 63)
        two.append(f'  priv->pmib->dot11RFEntry.{target} = {number};')
    for key in flags:
        two.append(f'  priv->pmib->dot11RFDPKEntry.{key} = ' +
                   str(decimal(key, 1, '2g', 1)) + ';')
    for key in pwsf:
        copy_array(two, key, 'priv->pmib->dot11RFDPKEntry.' + key, hexes(key, 3))
    for key in luts:
        text = value(key, 447, '2g')
        if not re.fullmatch(r'[0-9A-Fa-f]{6}(,[0-9A-Fa-f]{6}){63}', text):
            raise ValueError('invalid DPK LUT: ' + key)
        numbers = [int(token, 16) for token in text.split(',')]
        if any(v > 0x3fffff for v in numbers):
            raise ValueError('DPK LUT exceeds hardware mask')
        target = key[:-1] + '[' + key[-1] + ']'
        copy_array(two, key, 'priv->pmib->dot11RFDPKEntry.' + target,
                   numbers, 'unsigned int')
    two += ['  printk(KERN_INFO "radio-cal-test: RTL8192F factory calibration loaded in RAM\\n");', '}']

    five_lines = ['if (status == _SUCCESS &&',
                  '    strcmp(dvobj->phl_com->hal_spec.ic_name, "rtl8832br") == 0) {',
                  '  struct flash_t *cal_flash = dvobj->nvm;',
                  '  if (!cal_flash || !cal_flash->shadow_map ||',
                  '      cal_flash->log_efuse_size <= 0x2dc) return _FAIL;']
    for key in five:
        if key.startswith('5G_rx_gain_'):
            text = value(key, 3, '5g')
            if not re.fullmatch(r'[0-9A-Fa-f]{3}', text):
                raise ValueError('invalid RX gain')
            text = '0x' + text[:2]  # Stock intentionally takes only two chars.
        elif key in ('xcap', 'thermalA', 'thermalB'):
            text = str(decimal(key, 3 if key == 'xcap' else 2, '5g', 127))
        else:
            text = value(key, 28, '5g')
            if not re.fullmatch(r'[0-9A-Fa-f]{28}', text):
                raise ValueError('invalid 5 GHz array')
        five_lines.append(f'  if (rtw_nvm_set_info(dvobj, "{key}", "{text}") != _SUCCESS) return _FAIL;')
    five_lines += ['  RTW_PRINT("radio-cal-test: RTL8832BR factory calibration loaded in RAM shadow\\n");', '}']
    for path, lines in zip(paths, (two, five_lines)):
        path.write_text('/* PRIVATE generated calibration experiment. Do not commit. */\n' +
                        '\n'.join(lines) + '\n')
        path.chmod(0o600)
    print('radio-cal-test: embedded both bands; device-specific RAM-only experiment')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) not in (2, 3):
        sys.exit('usage: embed-radio-calibration.py KERNEL_TREE [PRIVATE_JSON]')
    try:
        generate(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) == 3 else None)
    except (ValueError, KeyError, TypeError) as error:
        sys.exit('radio calibration input rejected: ' + str(error))
