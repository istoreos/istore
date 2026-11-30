#!/usr/bin/env python3
"""Build a standalone iStore upload .run; no package install is needed to start."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'luci/luci-app-store/root/usr/libexec/istore/changeguard-config-repair'

RECOVERY = r'''
# Migration is complete before any package manager is invoked.
[ "$config_only" = 0 ] || exit 0
echo '旧配置检查完成，正在恢复设备保护组件。'
if [ -s /etc/apk/arch ]; then
    # APK has no OPKG-style configure command. Reinstall reruns failed scripts.
    is-opkg update
    APK_CONFIG=/tmp/is-root/etc/apk.conf apk fix --reinstall linkspace changeguard
else
    for package in linkspace changeguard; do
        if ! opkg status "$package" | grep -q '^Status: install .* installed$'; then
            is-opkg update
            is-opkg install --force-reinstall linkspace changeguard
            break
        fi
    done
    opkg configure linkspace
    opkg configure changeguard
    for package in linkspace changeguard; do
        opkg status "$package" | grep -q '^Status: install .* installed$' || {
            echo "包状态仍异常：$package" >&2
            exit 1
        }
    done
fi
/etc/init.d/changeguard restart
ready=0
for attempt in 1 2 3 4 5; do
    if response=$(/usr/bin/changeguard status); then
        printf '%s\n' "$response"
        if printf '%s' "$response" | ucode -e '
            import { readfile } from "fs";
            let value = json(readfile("/dev/stdin"));
            if (value.result.controlConfigurationAvailable === false) exit(1);
        '; then ready=1; break; fi
    fi
    sleep 1
done
[ "$ready" = 1 ] || {
    echo '配置已处理，但设备保护服务仍异常，请保留本次日志联系支持。' >&2
    exit 1
}
echo '修复成功，请返回应用市场重试更新。'
'''


def build(output):
    helper = HELPER.read_text().replace('exec ucode -D', 'ucode -D', 1)
    header = '''#!/bin/sh
set -eu
[ -z "${IPKG_INSTROOT:-}" ] || exit 0
config_only=0
if [ "${1:-}" = --config-only ]; then config_only=1; shift; fi
if [ "$config_only" = 0 ] && [ "$#" != 0 ]; then
    echo 'Usage: repair.run [--config-only [configuration-path]]' >&2
    exit 1
fi
if [ "$config_only" = 0 ] && [ ! -e /etc/changeguard/config.json ] && [ ! -x /usr/sbin/changeguard_bin ]; then
    echo '设备未安装设备保护组件，无需修复。'
    exit 0
fi
# A subshell contains the helper's exec/exit and offline-install guard.
(
'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header + helper + '\n)\n' + RECOVERY)
    output.chmod(0o755)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--installed-helper', type=Path, help='Also generate the optional market repair command')
    parser.add_argument('--apphub', type=Path, help='Verify the synchronized app-hub migration helper')
    args = parser.parse_args()
    if args.apphub:
        shared = args.apphub / 'apps/changeguard/changeguard/files/usr/libexec/changeguard-config-repair'
        if shared.read_bytes() != HELPER.read_bytes():
            parser.error('market and app-hub migration helpers differ')
    build(args.output)
    if args.installed_helper:
        build(args.installed_helper)
