import os
import jwt
from jwt import InvalidSignatureError, ExpiredSignatureError, DecodeError, InvalidTokenError
from django.http import JsonResponse
import hashlib
import time
import json
import requests
from django.views.decorators.csrf import csrf_exempt
from dotenv import load_dotenv
from django.views.decorators.http import require_http_methods

load_dotenv()

GLOFOX_API_BASE = os.getenv("GLOFOX_API_BASE")
GLOFOX_API_KEY = os.getenv("GLOFOX_API_KEY")
GLOFOX_API_TOKEN = os.getenv("GLOFOX_API_TOKEN")
GLOFOX_BRANCH_ID = os.getenv("GLOFOX_BRANCH_ID")
SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET")


def debug_log(message, data=None):
    """Simple console debug logger"""
    print(f"[DEBUG] {message}")
    if data is not None:
        print(f"        {json.dumps(data, indent=2)}")



DEBUG_JWT = os.getenv("DEBUG_JWT", "false").lower() == "true"

def verify_supabase_jwt(request):
    """Validate Supabase JWT token from Flutter (production-ready)"""
    def safe_log(msg):
        if DEBUG_JWT:
            print(msg)  # or use your debug_log(msg)

    safe_log("🔍 Verifying Supabase JWT...")

    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        safe_log("❌ Missing or invalid Authorization header")
        return None, JsonResponse({"error": "Missing or invalid token"}, status=401)

    token = auth_header.split(" ")[1]
    safe_log(f"📦 Received token length: {len(token)}")

    # Verify token structure
    if len(token.split(".")) != 3:
        safe_log("❌ Token malformed (should have 3 sections)")
        return None, JsonResponse({"error": "Malformed token"}, status=401)

    # Log only checksum of the secret (for debugging safely)
    try:
        secret_hash = hashlib.sha256(SUPABASE_JWT_SECRET.encode()).hexdigest()[:10]
        safe_log(f"🔐 Using SUPABASE_JWT_SECRET hash: {secret_hash}")
    except Exception as e:
        safe_log(f"⚠️ Failed to hash JWT secret: {e}")

    try:
        decoded = jwt.decode(
            token,
            SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            options={"verify_aud": False}
        )
        safe_log("✅ JWT verified successfully")
        if DEBUG_JWT:
            safe_log(f"Decoded claims: {decoded}")
        return decoded, None

    except ExpiredSignatureError:
        safe_log("❌ Token expired")
        return None, JsonResponse({"error": "Token expired"}, status=401)

    except InvalidSignatureError:
        safe_log("❌ Signature mismatch (wrong secret or project)")
        return None, JsonResponse({"error": "Invalid Supabase token"}, status=401)

    except DecodeError:
        safe_log("❌ Failed to decode JWT (malformed)")
        return None, JsonResponse({"error": "Malformed token"}, status=401)

    except InvalidTokenError:
        safe_log("❌ Invalid token (unrecognized structure)")
        return None, JsonResponse({"error": "Invalid Supabase token"}, status=401)

    except Exception as e:
        safe_log(f"❌ Unexpected verification error: {type(e).__name__} - {e}")
        return None, JsonResponse({"error": "Unexpected verification error"}, status=401)



@csrf_exempt
@require_http_methods(["GET", "POST", "PUT"])
def glofox_proxy(request, version, path):
    """
    Generic Glofox proxy that forwards any API request
    Example:
      /glofox/2.0/members/123  → forwards to  https://api.glofox.com/2.0/members/123
    """
    debug_log("Incoming request", {
        "method": request.method,
        "path": path,
        "version": version,
        "query_params": request.GET.dict(),
    })

    user, error = verify_supabase_jwt(request)
    if error:
        debug_log("JWT verification failed — returning error response")
        return error

    headers = {
        "x-api-key": GLOFOX_API_KEY,
        "x-glofox-api-token": GLOFOX_API_TOKEN,
        "x-glofox-branch-id": GLOFOX_BRANCH_ID,
        "Content-Type": "application/json",
    }

    debug_log("Glofox request headers", headers)

    url = f"{GLOFOX_API_BASE}/{version}/{path}"
    method = request.method.lower()

    # Parse JSON body safely
    try:
        body_data = json.loads(request.body.decode("utf-8")) if request.body else None
    except Exception as e:
        debug_log("Failed to parse JSON body", {"error": str(e)})
        body_data = None

    debug_log("Prepared request details", {
        "url": url,
        "method": method,
        "body": body_data,
    })

    try:
        if method == "get":
            response = requests.get(url, headers=headers, params=request.GET, timeout=15)
        elif method == "post":
            response = requests.post(url, headers=headers, json=body_data, timeout=15)
        elif method == "put":
            response = requests.put(url, headers=headers, json=body_data, timeout=15)
        else:
            debug_log("Unsupported HTTP method", {"method": method})
            return JsonResponse({"error": "Unsupported method"}, status=405)

        debug_log("Glofox API response", {
            "status_code": response.status_code,
            "body": response.text,
        })

        # Attempt to parse JSON response; fallback to text
        try:
            data = response.json()
        except ValueError:
            data = {"raw_response": response.text}

        return JsonResponse(data, status=response.status_code, safe=False)

    except requests.exceptions.RequestException as e:
        debug_log("Error making Glofox API request", {"error": str(e)})
        return JsonResponse({"error": str(e)}, status=500)
