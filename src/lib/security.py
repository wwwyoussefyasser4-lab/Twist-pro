# -*- coding: utf-8 -*-
"""Security primitives used by Twist Pro.

The storage format is AES-256-CBC with PKCS#7 padding, Base64 transport encoding,
and an HMAC-SHA256 authentication tag (encrypt-then-MAC). The random master key
is kept in app-private storage with restrictive file permissions.

HTTPS still uses normal CA/hostname verification. The additional SPKI pin below
is for api.twistmena.com and must be reviewed before the endpoint rotates keys.
"""
import base64
import hashlib
import hmac
import os
import threading

import pyaes
import requests
from requests.adapters import HTTPAdapter

DB_PREFIX = "TWISTDB1:"
DB_MAGIC = b"TPDB1"
DB_BLOCK_SIZE = 16
API_HOST = "api.twistmena.com"
# Observed from the verified endpoint certificate on 2026-12-20. Update before
# the service changes this key; fail closed rather than silently disabling TLS.
API_SPKI_PINS = frozenset({"D+HSBhJREWHc5AozvcJQpY3Nelucuc7+IZeNfannlj8="})

_key_lock = threading.Lock()
_cached_key = None


def _storage_dir():
    path = os.environ.get("FLET_APP_STORAGE_DATA") or os.path.join(
        os.path.expanduser("~"), ".twist_app"
    )
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _master_key():
    global _cached_key
    if _cached_key is not None:
        return _cached_key
    with _key_lock:
        if _cached_key is not None:
            return _cached_key
        path = os.path.join(_storage_dir(), "twist_storage.key")
        try:
            with open(path, "rb") as stream:
                key = stream.read()
        except FileNotFoundError:
            key = os.urandom(32)
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                with open(path, "rb") as stream:
                    key = stream.read()
            else:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(key)
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    os.chmod(path, 0o600)
                except OSError:
                    pass
        if len(key) != 32:
            raise ValueError("Twist Pro storage key is missing or invalid")
        _cached_key = key
        return key


def _keys():
    master = _master_key()
    enc_key = hashlib.sha256(b"TwistPro/db/aes-cbc/v1\0" + master).digest()
    mac_key = hashlib.sha256(b"TwistPro/db/hmac-sha256/v1\0" + master).digest()
    return enc_key, mac_key


def encrypt_text(plaintext):
    """Encrypt UTF-8 text and return a versioned Base64 envelope."""
    if not isinstance(plaintext, str):
        raise TypeError("plaintext must be text")
    data = plaintext.encode("utf-8")
    pad_len = DB_BLOCK_SIZE - (len(data) % DB_BLOCK_SIZE)
    padded = data + bytes([pad_len]) * pad_len
    iv = os.urandom(DB_BLOCK_SIZE)
    enc_key, mac_key = _keys()
    aes = pyaes.AESModeOfOperationCBC(enc_key, iv=iv)
    ciphertext = b"".join(
        aes.encrypt(padded[offset : offset + DB_BLOCK_SIZE])
        for offset in range(0, len(padded), DB_BLOCK_SIZE)
    )
    authenticated = DB_MAGIC + iv + ciphertext
    tag = hmac.new(mac_key, authenticated, hashlib.sha256).digest()
    encoded = base64.b64encode(authenticated + tag).decode("ascii")
    return DB_PREFIX + encoded


def is_encrypted(value):
    return isinstance(value, str) and value.startswith(DB_PREFIX)


def decrypt_text(envelope):
    """Authenticate and decrypt a versioned Base64 envelope."""
    if not is_encrypted(envelope):
        raise ValueError("database is not in the encrypted Twist Pro format")
    try:
        raw = base64.b64decode(envelope[len(DB_PREFIX) :].encode("ascii"), validate=True)
    except Exception as exc:
        raise ValueError("encrypted database is not valid Base64") from exc
    minimum = len(DB_MAGIC) + DB_BLOCK_SIZE + DB_BLOCK_SIZE + hashlib.sha256().digest_size
    if len(raw) < minimum or raw[: len(DB_MAGIC)] != DB_MAGIC:
        raise ValueError("encrypted database header is invalid")
    ciphertext_start = len(DB_MAGIC) + DB_BLOCK_SIZE
    ciphertext_end = len(raw) - hashlib.sha256().digest_size
    ciphertext = raw[ciphertext_start:ciphertext_end]
    if not ciphertext or len(ciphertext) % DB_BLOCK_SIZE:
        raise ValueError("encrypted database length is invalid")
    enc_key, mac_key = _keys()
    expected = hmac.new(mac_key, raw[:ciphertext_end], hashlib.sha256).digest()
    if not hmac.compare_digest(expected, raw[ciphertext_end:]):
        raise ValueError("encrypted database authentication failed")
    iv = raw[len(DB_MAGIC) : ciphertext_start]
    aes = pyaes.AESModeOfOperationCBC(enc_key, iv=iv)
    padded = b"".join(
        aes.decrypt(ciphertext[offset : offset + DB_BLOCK_SIZE])
        for offset in range(0, len(ciphertext), DB_BLOCK_SIZE)
    )
    pad_len = padded[-1]
    if pad_len < 1 or pad_len > DB_BLOCK_SIZE or padded[-pad_len:] != bytes([pad_len]) * pad_len:
        raise ValueError("encrypted database padding is invalid")
    try:
        return padded[:-pad_len].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("encrypted database text is invalid") from exc


def _der_node(data, offset):
    if offset >= len(data):
        raise ValueError("truncated DER")
    start = offset
    tag = data[offset]
    offset += 1
    if offset >= len(data):
        raise ValueError("truncated DER length")
    length = data[offset]
    offset += 1
    if length & 0x80:
        count = length & 0x7F
        if count == 0 or count > 4 or offset + count > len(data):
            raise ValueError("invalid DER length")
        length = int.from_bytes(data[offset : offset + count], "big")
        offset += count
    end = offset + length
    if end > len(data):
        raise ValueError("truncated DER value")
    return tag, start, offset, end


def _der_children(data, start, end):
    children = []
    offset = start
    while offset < end:
        node = _der_node(data, offset)
        children.append(node)
        offset = node[3]
    if offset != end:
        raise ValueError("invalid DER container")
    return children


def certificate_spki_sha256(cert_der):
    """Return the Base64 SHA-256 pin of a certificate's SubjectPublicKeyInfo."""
    tag, _, cert_content, cert_end = _der_node(cert_der, 0)
    if tag != 0x30:
        raise ValueError("certificate is not a DER sequence")
    cert_fields = _der_children(cert_der, cert_content, cert_end)
    if not cert_fields or cert_fields[0][0] != 0x30:
        raise ValueError("certificate TBSCertificate is missing")
    _, _, tbs_content, tbs_end = cert_fields[0]
    tbs_fields = _der_children(cert_der, tbs_content, tbs_end)
    first_index = 1 if tbs_fields and tbs_fields[0][0] == 0xA0 else 0
    spki_index = first_index + 5
    if len(tbs_fields) <= spki_index or tbs_fields[spki_index][0] != 0x30:
        raise ValueError("certificate SubjectPublicKeyInfo is missing")
    spki_start, spki_end = tbs_fields[spki_index][1], tbs_fields[spki_index][3]
    return base64.b64encode(hashlib.sha256(cert_der[spki_start:spki_end]).digest()).decode("ascii")


class PinnedHTTPSAdapter(HTTPAdapter):
    """Requests adapter that enforces CA validation plus an API SPKI pin."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def build_response(self, req, resp):
        from urllib.parse import urlsplit

        parsed = urlsplit(req.url)
        if parsed.scheme != "https" or parsed.hostname != API_HOST:
            raise requests.exceptions.SSLError("unexpected host or non-HTTPS API request")
        response = super().build_response(req, resp)
        try:
            connection = getattr(response.raw, "_connection", None)
            sock = getattr(connection, "sock", None)
            if sock is None:
                raise ValueError("TLS peer certificate is unavailable")
            cert_der = sock.getpeercert(binary_form=True)
            actual_pin = certificate_spki_sha256(cert_der)
            if actual_pin not in API_SPKI_PINS:
                raise ValueError("API certificate public key pin mismatch")
        except Exception as exc:
            response.close()
            raise requests.exceptions.SSLError(f"Twist API TLS pin check failed: {exc}") from exc
        return response
