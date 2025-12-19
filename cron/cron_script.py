import os
import base64
import pyotp
import logging
from datetime import datetime

# CONFIGURATION - Must match main.py
SEED_FILE = "/data/seed.txt"
LOG_FILE = "/cron/last_code.txt"

def get_totp(hex_seed):
    try:
        seed_bytes = bytes.fromhex(hex_seed)
        base32_seed = base64.b32encode(seed_bytes).decode('utf-8')
        return pyotp.TOTP(base32_seed, interval=30, digits=6, digest='sha1').now()
    except Exception:
        return None

if __name__ == "__main__":
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    if os.path.exists(SEED_FILE):
        with open(SEED_FILE, "r") as f:
            hex_seed = f.read().strip()
        
        code = get_totp(hex_seed)
        if code:
            output = f"[{timestamp}] Code: {code}\n"
        else:
            output = f"[{timestamp}] Error: Invalid seed format.\n"
    else:
        output = f"[{timestamp}] Error: Seed file not found. Waiting for API...\n"

    with open(LOG_FILE, "a") as f:
        f.write(output)