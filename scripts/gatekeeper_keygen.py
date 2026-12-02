#!/usr/bin/env python3
"""Create the signing key pair for the send-gatekeeper. Run once, by a person.

The public key is written to config/gatekeeper_public_key.pem and committed.
The private key is printed once: store it as a secret named
GATEKEEPER_PRIVATE_KEY_PEM in the environment of the gatekeeper's own scheduled
session, and nowhere else. No other session should be able to read it. That is
what stops any other agent from issuing a release.
"""
import sys
from pathlib import Path
if len(sys.argv) > 1:      # it takes no arguments: -h/--help or any other flag prints this text and writes no key
    print(__doc__.strip()); sys.exit(0 if sys.argv[1] in ("-h", "--help") else 2)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
key = Ed25519PrivateKey.generate()
pub = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
(ROOT / "config/gatekeeper_public_key.pem").write_bytes(pub)
print("Public key written to config/gatekeeper_public_key.pem (commit it).")
print("Private key, shown once. Store as the secret GATEKEEPER_PRIVATE_KEY_PEM in the gatekeeper session's environment only:\n")
print(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode())
