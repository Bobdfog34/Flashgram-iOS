"""Re-sign fake provisioning profiles with fresh dates using openssl.
The upstream self-signed CMS signature becomes invalid as soon as the date
bytes change, so we extract the plist, patch it, and produce a new DER CMS
signature with the private key from SelfSigned.p12.
"""
import glob
import os
import plistlib
import subprocess
import sys
import tempfile

profiles_dir = sys.argv[1]
certs_dir = sys.argv[2]
p12 = os.path.join(certs_dir, "SelfSigned.p12")
tmp = tempfile.mkdtemp()
key_pem = os.path.join(tmp, "key.pem")
cert_pem = os.path.join(tmp, "cert.pem")


def run(args, **kwargs):
    return subprocess.run(args, check=True, stderr=subprocess.PIPE, **kwargs)


# Export key + certificate from the p12 (empty password, legacy encryption).
run(["openssl", "pkcs12", "-in", p12, "-passin", "pass:", "-legacy", "-nocerts", "-nodes", "-out", key_pem])
run(["openssl", "pkcs12", "-in", p12, "-passin", "pass:", "-legacy", "-clcerts", "-nokeys", "-out", cert_pem])

for path in sorted(glob.glob(os.path.join(profiles_dir, "*.mobileprovision"))):
    plist_path = os.path.join(tmp, "profile.plist")
    # Extract the signed plist (signature verification disabled: the self-signed
    # chain is not trusted, but the content is what we need).
    run(["openssl", "smime", "-verify", "-inform", "der", "-noverify", "-in", path, "-out", plist_path])
    with open(plist_path, "rb") as fh:
        data = plistlib.load(fh)
    data["CreationDate"] = __import__("datetime").datetime(2026, 1, 1, 0, 0, 0)
    data["ExpirationDate"] = __import__("datetime").datetime(2030, 12, 31, 23, 59, 59)
    data.pop("DER-Encoded-Profile", None)
    with open(plist_path, "wb") as fh:
        plistlib.dump(data, fh)
    # Produce a new DER CMS signature with the same key/cert.
    run(["openssl", "smime", "-sign", "-binary", "-nodetach", "-in", plist_path,
         "-signer", cert_pem, "-inkey", key_pem, "-outform", "DER", "-out", path])
    # Sanity check: rules_apple uses the same verification call.
    run(["openssl", "smime", "-verify", "-inform", "der", "-noverify", "-in", path, "-out", os.devnull])
    print("resigned", os.path.basename(path), flush=True)

print("DONE", flush=True)
