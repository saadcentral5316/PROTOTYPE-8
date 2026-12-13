"""Password hashing (scrypt; verifies legacy PBKDF2), TOTP (RFC 6238), tokens."""
import base64, hashlib, hmac, os, secrets, struct, time

def hash_password(pw):
    salt = os.urandom(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, maxmem=64*1024*1024, dklen=32)
    return "scrypt$%s$%s" % (salt.hex(), dk.hex())

def verify_password(pw, stored):
    """Returns (ok, needs_rehash). Accepts scrypt and the v4.1 'salt$digest' PBKDF2 format."""
    try:
        if stored.startswith("scrypt$"):
            _, salt, dk = stored.split("$")
            cand = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, maxmem=64*1024*1024, dklen=32).hex()
            return hmac.compare_digest(cand, dk), False
        salt, digest = stored.split("$", 1)
        cand = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 240000).hex()
        ok = hmac.compare_digest(cand, digest)
        return ok, ok
    except Exception:
        return False, False

def new_token(): return secrets.token_urlsafe(32)
def token_hash(t): return hashlib.sha256(t.encode()).hexdigest()

def new_totp_secret(): return base64.b32encode(os.urandom(20)).decode()

def totp_code(secret, at=None, step=30, digits=6):
    key = base64.b32decode(secret)
    counter = int((at if at is not None else time.time()) // step)
    h = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o+4])[0] & 0x7fffffff) % 10**digits).zfill(digits)

def verify_totp(secret, code, at=None, window=1):
    code = (code or "").strip()
    t = at if at is not None else time.time()
    return any(hmac.compare_digest(totp_code(secret, t + w*30), code) for w in range(-window, window+1))

def totp_uri(secret, email, issuer="Nexora Studio"):
    return f"otpauth://totp/{issuer}:{email}?secret={secret}&issuer={issuer}"
