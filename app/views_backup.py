# app/views.py
import json as json_module
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
import requests

def home(request):
    """
    Simple homepage with 'Login with Zid' button and quick token/session dump.
    """
    tokens = request.session.get("zid_tokens")
    return render(request, "home.html", {"tokens": json_module.dumps(tokens, indent=2) if tokens else "null"})


def oauth_redirect(request):
    """
    Redirect user to Zid authorize endpoint to get authorization code.
    """
    params = {
        "client_id": settings.ZID_CLIENT_ID,
        "redirect_uri": settings.ZID_REDIRECT_URI,
        "response_type": "code",
        # You may add 'scope' if required by Zid — omit for now
    }
    url = f"{settings.ZID_OAUTH_AUTHORIZE}?{urlencode(params)}"
    return HttpResponseRedirect(url)


def oauth_callback(request):
    """
    Handle callback from Zid with 'code' parameter.
    Exchange code for tokens and save to session and show debug info.
    """
    code = request.GET.get("code")
    error = request.GET.get("error")

    if error:
        return HttpResponse(f"OAuth error: {error}")

    if not code:
        return HttpResponse("No authorization code provided.", status=400)

    # Build token exchange payload
    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.ZID_CLIENT_ID,
        "client_secret": settings.ZID_CLIENT_SECRET,
        "redirect_uri": settings.ZID_REDIRECT_URI,
        "code": code,
    }

    # Exchange code for token
    token_resp = requests.post(settings.ZID_OAUTH_TOKEN, data=payload)
    try:
        token_json = token_resp.json()
    except Exception:
        token_json = {"raw_text": token_resp.text}

    # Save tokens to session and also keep the raw token response for debugging
    request.session["zid_tokens"] = token_json
    request.session.modified = True

    # We'll attempt to pick values for headers (be flexible)
    # According to your docs:
    #  - X-Manager-Token <- access_token
    #  - Authorization <- a separate 'Authorization' token or the access token bearer
    # We'll pick what we find in the response.
    access_token = token_json.get("access_token") or token_json.get("accessToken") or token_json.get("access-token")
    auth_token_candidate = token_json.get("Authorization") or token_json.get("authorization") or token_json.get("auth_token") or token_json.get("id_token") or token_json.get("token")

    # If there is no separate Authorization token, use access_token for Authorization header as Bearer token
    authorization_header_value = None
    if auth_token_candidate:
        authorization_header_value = f"Bearer {auth_token_candidate}"
    elif access_token:
        authorization_header_value = f"Bearer {access_token}"

    # Build a small debug object for display showing what we'd use in API calls
    debug = {
        "authorization_code_received": code,
        "token_endpoint_response_status": token_resp.status_code,
        "token_endpoint_response": token_json,
        "using_access_token_for_x_manager_token": access_token,
        "using_authorization_header": authorization_header_value,
    }

    return render(request, "callback.html", {"debug": json_module.dumps(debug, indent=2)})


def _build_auth_headers(session):
    """
    Build headers for Zid API requests using tokens in session.
    Returns (headers, error_message)
    """
    tokens = session.get("zid_tokens") or {}
    access_token = tokens.get("access_token") or tokens.get("accessToken")
    # authorization token might be separate (docs ambiguous). Try to find something:
    auth_token = tokens.get("Authorization") or tokens.get("authorization") or tokens.get("auth_token") or tokens.get("token")

    # Default: if auth_token not present, use access_token for Authorization header
    headers = {"Accept-Language": ""}  # keep like example
    if access_token:
        headers["X-Manager-Token"] = access_token
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    elif access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    else:
        return None, "No tokens found in session. Please authenticate first."

    return headers, None


def list_customers(request):
    """
    Call the Zid customers list endpoint and show request/response details.
    Query params: page, per_page
    """
    page = request.GET.get("page") or "1"
    per_page = request.GET.get("per_page") or "5"

    headers, err = _build_auth_headers(request.session)
    if err:
        return HttpResponse(f"Authentication required: {err} <a href='/'>Home</a>")

    url = f"{settings.ZID_API_BASE}/managers/store/customers"
    params = {"page": page, "per_page": per_page}

    # Save the request details and response for debugging
    req_info = {"method": "GET", "url": url, "params": params, "headers": headers}
    req_json = json_module.dumps(req_info, indent=2)

    resp = requests.get(url, headers=headers, params=params)
    # try to parse json, fallback to text
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}

    resp_info = {"status_code": resp.status_code, "headers": dict(resp.headers), "body": data}
    resp_json = json_module.dumps(resp_info, indent=2)

    # Extract customers list from response for display
    customers = []
    if isinstance(data, dict) and "customers" in data:
        customers = data.get("customers", [])
    elif isinstance(data, dict) and "data" in data:
        customers = data.get("data", [])
    elif isinstance(data, list):
        customers = data

    return render(request, "customers.html", {"req": req_json, "resp": resp_json, "customers": customers})


def get_customer(request, customer_id):
    """
    Retrieve single customer by ID and show request/response.
    """
    headers, err = _build_auth_headers(request.session)
    if err:
        return HttpResponse(f"Authentication required: {err} <a href='/'>Home</a>")

    url = f"{settings.ZID_API_BASE}/managers/store/customers/{customer_id}"
    req_info = {"method": "GET", "url": url, "headers": headers}
    req_json = json_module.dumps(req_info, indent=2)
    resp = requests.get(url, headers=headers)
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}
    resp_info = {"status_code": resp.status_code, "headers": dict(resp.headers), "body": data}
    resp_json = json_module.dumps(resp_info, indent=2)

    # Extract customer data for display
    customer = {}
    if isinstance(data, dict) and "customer" in data:
        customer = data.get("customer", {})
    elif isinstance(data, dict) and "data" in data:
        customer = data.get("data", {})
    elif isinstance(data, dict):
        customer = data

    return render(request, "customer_detail.html", {"req": req_json, "resp": resp_json, "customer": customer, "customer_id": customer_id})
