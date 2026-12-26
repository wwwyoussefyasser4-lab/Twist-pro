# -*- coding: utf-8 -*-
"""فحص سلامة توقيع التطبيق (Anti-tamper / anti signature-killer).

بيقرأ شهادة التوقيع الفعلية من ملف الـAPK المثبّت (APK Signature Scheme v2/v3)
ويقارن بصمتها (SHA-256) بالبصمة المعتمدة:
- لو EXPECTED_SIGNER_SHA256 فيها بصمة: أي توقيع مختلف = رفض التشغيل.
- لو فاضية: أول تشغيل بيحفظ البصمة (TOFU) وأي تغيير بعدها يتم رفضه.
لو الفحص نفسه مقدرش يوصل لملف الـAPK (مثلاً بيئة تطوير) بيسمح بالتشغيل ويسجّل السبب.
"""
import hashlib
import os
import re
import struct

from lib.security import _storage_dir

# ضع هنا بصمة SHA-256 لشهادة توقيع الإصدار (hex صغير بدون ':') بعد أول بناء موقّع.
EXPECTED_SIGNER_SHA256 = frozenset()

_MAGIC = b"APK Sig Block 42"
_SIG_IDS = (0x7109871A, 0xF05368C0, 0x1B93AD61)


def _find_apk_path():
    candidates = []
    try:
        with open("/proc/self/maps", "r") as f:
            for line in f:
                m = re.search(r"(/\S+\.apk)\s*$", line.strip())
                if m:
                    candidates.append(m.group(1))
    except Exception:
        pass
    env = os.environ.get("TWIST_APK_PATH")
    if env:
        candidates.insert(0, env)
    pref = [p for p in candidates if os.path.basename(p) in ("base.apk",)] or candidates
    for p in pref:
        if os.path.isfile(p):
            return p
    return None


def _read_len_prefixed(buf, off):
    n = struct.unpack_from("<I", buf, off)[0]
    return buf[off + 4: off + 4 + n], off + 4 + n


def signer_cert_hashes(apk_path):
    """يرجع مجموعة بصمات SHA-256 لشهادات الموقّعين، أو None لو مفيش Signing Block."""
    with open(apk_path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        tail = min(size, 65557)
        f.seek(size - tail)
        data = f.read(tail)
        eocd = data.rfind(b"PK\x05\x06")
        if eocd < 0:
            raise ValueError("EOCD not found")
        cd_offset = struct.unpack_from("<I", data, eocd + 16)[0]
        if cd_offset < 32:
            return None
        f.seek(cd_offset - 24)
        hdr = f.read(24)
        if hdr[8:] != _MAGIC:
            return None
        block_size = struct.unpack("<Q", hdr[:8])[0]
        if block_size < 32 or block_size + 8 > cd_offset:
            raise ValueError("bad signing block size")
        f.seek(cd_offset - block_size - 8)
        block = f.read(block_size + 8)
    if struct.unpack_from("<Q", block, 0)[0] != block_size:
        raise ValueError("signing block size mismatch")
    pairs = block[8: len(block) - 24]
    hashes, off = set(), 0
    while off + 12 <= len(pairs):
        plen = struct.unpack_from("<Q", pairs, off)[0]
        pid = struct.unpack_from("<I", pairs, off + 8)[0]
        value = pairs[off + 12: off + 8 + plen]
        off += 8 + plen
        if pid not in _SIG_IDS:
            continue
        signers, _ = _read_len_prefixed(value, 0)
        s_off = 0
        while s_off < len(signers):
            signer, s_off = _read_len_prefixed(signers, s_off)
            signed_data, _ = _read_len_prefixed(signer, 0)
            _, d_end = _read_len_prefixed(signed_data, 0)
            certs, _ = _read_len_prefixed(signed_data, d_end)
            c_off = 0
            while c_off < len(certs):
                cert, c_off = _read_len_prefixed(certs, c_off)
                hashes.add(hashlib.sha256(cert).hexdigest())
    return hashes or None


def verify_signature():
    """يرجع (ok, reason). ok=False معناها نوقف التطبيق."""
    try:
        apk = _find_apk_path()
        if not apk:
            return True, "apk-not-located"
        found = signer_cert_hashes(apk)
        if not found:
            return True, "no-v2-signature-block"
        expected = {h.lower().replace(":", "") for h in EXPECTED_SIGNER_SHA256}
        if expected:
            return (True, "ok") if found <= expected else (False, "signature-mismatch")
        pin = os.path.join(_storage_dir(), "twist_sig.pin")
        if os.path.exists(pin):
            with open(pin, "r") as f:
                saved = {x for x in f.read().split() if x}
            return (True, "ok") if found <= saved else (False, "signature-changed")
        with open(pin, "w") as f:
            f.write("\n".join(sorted(found)))
        try:
            os.chmod(pin, 0o600)
        except OSError:
            pass
        return True, "pinned-first-run"
    except Exception as exc:
        return True, f"check-error:{exc}"
