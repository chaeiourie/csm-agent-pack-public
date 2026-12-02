#!/usr/bin/env python3
"""Create the signing key pair for the send-gatekeeper. Run once, by a person.

Usage: python3 scripts/gatekeeper_keygen.py [--code <one-time code>]

A person's step (scripts/person_gate.py): without --code it writes a one-time code to a file only the person can read and stops.
It refuses when config/gatekeeper_public_key.pem already exists: replacing the key would let whoever ran it sign their own releases.
To rotate the key, a person deletes config/gatekeeper_public_key.pem and the pin by hand first, then runs this.

It writes:
  - the public key to config/gatekeeper_public_key.pem (commit it);
  - the key's fingerprint to config/permissions.json limits.scale_send.gatekeeper_key_sha256 (the pin: the guard and release.py
    refuse any other public key);
  - the private key to ~/.config/csm-agent-pack/gatekeeper_private_key.pem, mode 0600, outside the repository. It is NEVER printed.
    The path guard refuses any Claude tool call that reads that folder. Copy it yourself into the secret GATEKEEPER_PRIVATE_KEY_PEM of the
    gatekeeper's own scheduled session, and nowhere else; then delete the file if you keep no other copy.
"""
import hashlib, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import person_gate

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "config/gatekeeper_public_key.pem"

def fingerprint(pub_pem: bytes) -> str:
    """sha256 of the raw public key (the same value whatever the PEM line breaks)."""
    from cryptography.hazmat.primitives import serialization
    key = serialization.load_pem_public_key(pub_pem)
    return hashlib.sha256(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()

def pin(fp):
    """Set limits.scale_send.gatekeeper_key_sha256 in config/permissions.json, changing only that line (the file is laid out by hand)."""
    pp = ROOT / "config/permissions.json"; t = pp.read_text(encoding="utf-8")
    if re.search(r'"gatekeeper_key_sha256"\s*:\s*"[^"]*"', t): t = re.sub(r'("gatekeeper_key_sha256"\s*:\s*)"[^"]*"', lambda m: f'{m.group(1)}"{fp}"', t, count=1)
    else: t = re.sub(r'("scale_send"\s*:\s*\{)', lambda m: f'{m.group(1)}\n      "gatekeeper_key_sha256": "{fp}",', t, count=1)
    if json.loads(t)["limits"]["scale_send"].get("gatekeeper_key_sha256") != fp: sys.exit("could not pin the key in config/permissions.json; nothing pinned")
    pp.write_text(t, encoding="utf-8")

def main(argv):
    argv, code = person_gate.take_code(argv)
    if argv and argv[0] in ("-h", "--help"): print(__doc__.strip()); sys.exit(0)
    if argv: sys.exit("usage: gatekeeper_keygen.py [--code <one-time code>]")
    if PUB.exists():
        sys.exit("REFUSED: config/gatekeeper_public_key.pem already exists. Replacing it would let whoever runs this sign their own releases. "
                 "To rotate the key, a person deletes config/gatekeeper_public_key.pem and limits.scale_send.gatekeeper_key_sha256 in config/permissions.json by hand, then runs this again.")
    person_gate.require("gatekeeper_keygen", "creating the send-gatekeeper's signing key", "python3 scripts/gatekeeper_keygen.py", code)
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    priv = person_gate.write_private(person_gate.PRIVATE_KEY_FILE, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    PUB.write_bytes(pub)
    fp = fingerprint(pub)
    pin(fp)
    print("Public key written to config/gatekeeper_public_key.pem (commit it).")
    print(f"Its fingerprint is pinned in config/permissions.json limits.scale_send.gatekeeper_key_sha256: {fp}")
    print(f"The private key is in {priv} (mode 0600; it was not printed). Copy it yourself into the secret GATEKEEPER_PRIVATE_KEY_PEM of the "
          "gatekeeper's own scheduled session only, then delete that file if you keep no other copy.")

if __name__ == "__main__":
    main(sys.argv[1:])
