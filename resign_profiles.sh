#!/bin/bash
set -e
PDIR="build-system/fake-codesigning/profiles"
TMP=$(mktemp -d)
openssl req -x509 -newkey rsa:2048 -keyout "$TMP/key.pem" -out "$TMP/cert.pem" -days 3650 -nodes -subj "/CN=Flashgram Fake Signing" 2>/dev/null
for f in "$PDIR"/*.mobileprovision; do
  openssl smime -verify -inform der -noverify -in "$f" -out "$TMP/p.plist" 2>/dev/null || continue
  python3 - "$TMP/p.plist" <<'PY'
import plistlib, sys, datetime
p=sys.argv[1]
with open(p,'rb') as fh: d=plistlib.load(fh)
d['CreationDate']=datetime.datetime(2026,1,1)
d['ExpirationDate']=datetime.datetime(2036,12,31)
d.pop('DER-Encoded-Profile',None)
with open(p,'wb') as fh: plistlib.dump(d,fh)
PY
  openssl smime -sign -binary -nodetach -in "$TMP/p.plist" -signer "$TMP/cert.pem" -inkey "$TMP/key.pem" -outform DER -out "$f" 2>/dev/null
  echo "resigned $(basename "$f")"
done
rm -rf "$TMP"
echo DONE
