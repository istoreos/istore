import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import re

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('builder', ROOT / 'scripts/build-changeguard-rescue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class RescueTests(unittest.TestCase):
    def test_packaged_explicit_repair_matches_rescue_builder(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'repair.run'
            builder.build(output)
            self.assertEqual(output.read_bytes(),(ROOT/'luci/luci-app-store/root/usr/libexec/istore/repair-changeguard').read_bytes())

    def test_repair_is_a_post_action_and_browser_code_parses(self):
        controller=(ROOT/'luci/luci-app-store/luasrc/controller/store.lua').read_text()
        self.assertIn('post("repair_changeguard")',controller)
        self.assertIn('is_exec("/usr/libexec/istore/repair-changeguard", true)',controller)
        template=(ROOT/'luci/luci-app-store/luasrc/view/store/main.htm').read_text()
        scripts=re.findall(r'<script>(.*?)</script>',template,re.S)
        repair=next(script for script in scripts if "getElementById('istore-guard-repair')" in script)
        self.assertIn("addEventListener('click'",repair)
        self.assertIn("method: 'POST'",repair)
        self.assertIn('token: window.token',repair)
        subprocess.run(['node','--check'],input=repair,text=True,check=True,capture_output=True)

    def test_builder_embeds_the_current_migration_helper(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'repair.run'
            builder.build(output)
            self.assertIn(builder.HELPER.read_text().replace('exec ucode -D', 'ucode -D', 1), output.read_text())
            subprocess.run(['sh', '-n', str(output)], check=True)

    def test_unrelated_market_install_does_not_require_guard_repair(self):
        source=(ROOT/'luci/luci-app-store/root/bin/is-opkg').read_text()
        self.assertNotIn('/usr/libexec/istore/changeguard-config-repair',source)
        overrides="""is_init() { :; }
check_space() { :; }
wrapped_in_update() { echo package-transaction; }
refresh_installed() { :; }
try_upgrade_depends() { :; }
try_autoconf() { :; }
"""
        source=source.replace('is_init >/dev/null 2>&1',overrides+'\nis_init >/dev/null 2>&1')
        with tempfile.TemporaryDirectory() as directory:
            script=Path(directory)/'is-opkg'
            script.write_text(source)
            result=subprocess.run(['bash',str(script),'install','ddnsto'],text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('package-transaction',result.stdout)

    def run_rescue(self, apk=False, broken=False, failure=False, bad_control=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'repair.run'
            builder.build(output)
            config = root / 'config.json'
            config.write_text('{}')
            marker = root / 'apk-arch'
            if apk:
                marker.write_text('aarch64')
            for name, body in {
                'ucode': 'if [ "$1" = -e ]; then [ "${BAD_CONTROL:-0}" != 1 ]; else echo migration >> "$LOG"; fi',
                'sleep': ':',
                'is-opkg': 'echo "is-opkg $*" >> "$LOG"; if [ "$1" = install ]; then touch "$FIXED"; fi',
                'apk': 'echo "apk $*" >> "$LOG"',
                'opkg': '''echo "opkg $*" >> "$LOG"
if [ "$1" = status ]; then
    if [ -e "$FIXED" ]; then echo 'Status: install ok installed'; else echo 'Status: deinstall ok unpacked'; fi
fi
if [ "$1" = configure ] && [ "${FAIL_CONFIGURE:-0}" = 1 ]; then exit 1; fi''',
                'service': 'echo "service $*" >> "$LOG"',
                'changeguard': 'echo "changeguard $*" >> "$LOG"; printf "{\\\"result\\\":{\\\"controlConfigurationAvailable\\\":true}}\\n"',
            }.items():
                p = root / name
                p.write_text('#!/bin/sh\n' + body + '\n')
                p.chmod(0o755)
            if not broken:
                (root / 'fixed').touch()
            body = output.read_text().replace('/etc/changeguard/config.json', str(config)).replace('/etc/apk/arch', str(marker)).replace('/etc/init.d/changeguard', str(root / 'service')).replace('/usr/bin/changeguard status', str(root / 'changeguard') + ' status')
            output.write_text(body)
            env = {**os.environ, 'PATH': str(root) + ':' + os.environ['PATH'], 'LOG': str(root / 'log'), 'FIXED': str(root / 'fixed'), 'FAIL_CONFIGURE': '1' if failure else '0', 'IPKG_INSTROOT': '', 'BAD_CONTROL': '1' if bad_control else '0'}
            result = subprocess.run(['sh', str(output)], env=env, text=True, capture_output=True)
            return result, (root / 'log').read_text().splitlines()

    def test_opkg_unpacked_packages_reinstall_after_migration(self):
        result, calls = self.run_rescue(broken=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls[0], 'migration')
        self.assertIn('is-opkg install --force-reinstall linkspace changeguard', calls)
        self.assertLess(calls.index('opkg configure linkspace'), calls.index('opkg configure changeguard'))
        self.assertEqual(calls[-1], 'changeguard status')

    def test_apk_reinstalls_instead_of_calling_opkg(self):
        result, calls = self.run_rescue(apk=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls[:3], ['migration', 'is-opkg update', 'apk fix --reinstall linkspace changeguard'])
        self.assertFalse(any(call.startswith('opkg ') for call in calls))

    def test_diagnostic_only_service_is_not_reported_as_repaired(self):
        result,calls=self.run_rescue(bad_control=True)
        self.assertNotEqual(result.returncode,0)
        self.assertNotIn('修复成功',result.stdout)

    def test_configuration_failure_never_claims_success(self):
        result, calls = self.run_rescue(failure=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('修复成功', result.stdout)
        self.assertFalse(any(call.startswith('service ') for call in calls))


if __name__ == '__main__':
    unittest.main()
