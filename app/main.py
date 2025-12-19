import os
import sys
import base64
import time
import logging
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding
import pyotp

# --- Configuration ---
app = FastAPI(title="PKA 2FA Microservice")

# Setup Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Standardized Path Logic ---
# Inside Docker, sys.platform is 'linux'. Locally it is 'win32'.
if sys.platform == "win32":
    DATA_DIR = os.path.join(os.getcwd(), "data")
    PRIVATE_KEY_FILE = "student_private.pem"
else:
    # Strict Docker paths
    DATA_DIR = "/data"
    PRIVATE_KEY_FILE = "/app/student_private.pem"

# Ensure SEED_FILE is exactly what the Cron script expects
SEED_FILE = os.path.join(DATA_DIR, "seed.txt")

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)

# --- Pydantic Models ---
class DecryptRequest(BaseModel):
    encrypted_seed: str

class VerifyRequest(BaseModel):
    code: str

# --- Helper Functions ---
def load_private_key():
    try:
        with open(PRIVATE_KEY_FILE, "rb") as key_file:
            return serialization.load_pem_private_key(
                key_file.read(),
                password=None
            )
    except Exception as e:
        logger.error(f"Private key error: {e}")
        return None

def get_totp_object(hex_seed: str):
    try:
        seed_bytes = bytes.fromhex(hex_seed)
        base32_seed = base64.b32encode(seed_bytes).decode('utf-8')
        return pyotp.TOTP(base32_seed, interval=30, digits=6, digest='sha1')
    except Exception as e:
        logger.error(f"TOTP object error: {e}")
        return None

# --- API Endpoints ---

@app.post("/decrypt-seed")
async def decrypt_seed_endpoint(request: DecryptRequest):
    private_key = load_private_key()
    if not private_key:
        raise HTTPException(status_code=500, detail="Private key missing")

    try:
        # 1. Decode and Decrypt
        encrypted_data = base64.b64decode(request.encrypted_seed)
        decrypted_bytes = private_key.decrypt(
            encrypted_data,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        decrypted_seed = decrypted_bytes.decode('utf-8')

        # 2. Save to Persistent shared volume
        with open(SEED_FILE, "w") as f:
            f.write(decrypted_seed)
        
        logger.info(f"SUCCESS: Seed saved to {SEED_FILE}")
        return {"status": "ok"}

    except Exception as e:
        logger.error(f"Decryption failed: {e}")
        return Response(content='{"error": "Decryption failed"}', status_code=500, media_type="application/json")

@app.get("/generate-2fa")
async def generate_2fa():
    if not os.path.exists(SEED_FILE):
        return Response(content='{"error": "Seed file not found"}', status_code=500, media_type="application/json")

    try:
        with open(SEED_FILE, "r") as f:
            hex_seed = f.read().strip()
        
        totp = get_totp_object(hex_seed)
        code = totp.now()
        valid_for = totp.interval - (int(time.time()) % totp.interval)

        return {"code": code, "valid_for": valid_for}
    except Exception as e:
        return Response(content=f'{{"error": "{str(e)}"}}', status_code=500, media_type="application/json")

@app.post("/verify-2fa")
async def verify_2fa(request: VerifyRequest):
    if not os.path.exists(SEED_FILE):
        return Response(content='{"error": "Seed not found"}', status_code=500, media_type="application/json")

    with open(SEED_FILE, "r") as f:
        hex_seed = f.read().strip()
    
    totp = get_totp_object(hex_seed)
    is_valid = totp.verify(request.code, valid_window=1)
    return {"valid": is_valid}