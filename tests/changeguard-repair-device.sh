#!/bin/sh
# Run inside an isolated directory on either iStoreOS 24 or 25.
set -eu
cd "$1"
repair=$PWD/repair
rescue=$PWD/repair.run
check() { ucode -e "$1"; }

# Reproduce the exact failure in the installed native ChangeGuard binary.
printf '{"schemaVersion":1,"stateDir":"%s/state","http":{},"watch":{},"templates":[]}' "$PWD" > config.json
cp config.json before.json
chmod 640 config.json
if /usr/sbin/changeguard_bin maintenance-check --config "$PWD/config.json" > red.log 2>&1; then
    echo 'Expected unknown field failure' >&2; exit 1
fi
grep -q 'unknown field.*http' red.log
sh "$repair" "$PWD/config.json"
/usr/sbin/changeguard_bin maintenance-check --config "$PWD/config.json" > green.log
test "$(stat -c %a config.json)" = 640
cmp before.json config.json.repair.*/original.json
check 'import {readfile} from "fs"; let v=json(readfile("config.json")); if (exists(v,"http") || type(v.watch)!="object" || type(v.templates)!="array") exit(1);'
test -z "$(sh "$repair" --report "$PWD/config.json")"
printf '{"http":{}}' > report.json
test "$(sh "$repair" --report "$PWD/report.json")" = changed
cp config.json clean.json
sh "$repair" "$PWD/config.json"
cmp config.json clean.json
test "$(ls -d config.json.repair.* | wc -l)" = 1

# Both the old locator and the persistent configuration may contain http.
printf '{"schemaVersion":1,"stateDir":"%s/state","http":{"listen":"0.0.0.0:8080"}}' "$PWD" > persistent.json
printf '{"recoveryConfig":"%s/persistent.json","http":{}}' "$PWD" > locator.json
sh "$rescue" --config-only "$PWD/locator.json"
/usr/sbin/changeguard_bin maintenance-check --config "$PWD/persistent.json" > locator-green.log
check 'import {readfile} from "fs"; for (let p in ["locator.json","persistent.json"]) if(exists(json(readfile(p)),"http")) exit(1);'

# Invalid or offline persistent storage must leave the locator untouched.
printf '{"recoveryConfig":"%s/missing.json","http":{}}' "$PWD" > offline.json
cp offline.json offline.before
if sh "$repair" "$PWD/offline.json" > offline.log 2>&1; then exit 1; fi
cmp offline.json offline.before
printf '{"http":{},' > broken.json
cp broken.json broken.before
if sh "$repair" "$PWD/broken.json" > broken.log 2>&1; then exit 1; fi
cmp broken.json broken.before

# Unknown fields other than http are preserved and remain a genuine error.
printf '{"schemaVersion":1,"stateDir":"%s/state","http":{},"unexpected":true}' "$PWD" > unknown.json
sh "$repair" "$PWD/unknown.json"
if /usr/sbin/changeguard_bin maintenance-check --config "$PWD/unknown.json" > unknown.log 2>&1; then exit 1; fi
grep -q 'unknown field.*unexpected' unknown.log

# Missing configuration is a no-op, including devices without ChangeGuard.
sh "$repair" "$PWD/not-installed.json"
IPKG_INSTROOT="$PWD/offline-root" sh "$repair" "$PWD/broken.json"
IPKG_INSTROOT="$PWD/offline-root" sh "$rescue"
echo 'PASS: native failure/recovery, locator, backup, permissions, idempotence, invalid/offline input, offline installation'
