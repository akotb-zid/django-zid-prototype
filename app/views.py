# app/views.py
import json as json_module
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect
def logout_view(request):
    """
    Log out the user by clearing session tokens and redirecting to home.
    """
    request.session.flush()
    return redirect("home")
from django.shortcuts import render
import requests

def home(request):
    """
    Simple homepage with 'Login with Zid' button and quick token/session dump.
    Shows login button if not logged in, shows store name if logged in.
    """
    tokens = request.session.get("zid_tokens")
    is_logged_in = bool(tokens)
    store_name = None
    
    # Try to extract store name from tokens if available
    if is_logged_in and isinstance(tokens, dict):
        store_name = tokens.get("store_name") or tokens.get("name") or "Your Store"
    
    return render(request, "home.html", {
        "tokens": json_module.dumps(tokens, indent=2) if tokens else "null",
        "is_logged_in": is_logged_in,
        "store_name": store_name
    })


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


def list_orders(request):
    """
    Call the Zid orders list endpoint and show request/response details.
    Query params: page, per_page, order_status, customer_id, search_term, etc.
    """
    page = request.GET.get("page") or "1"
    per_page = request.GET.get("per_page") or "10"
    order_status = request.GET.get("order_status") or ""
    search_term = request.GET.get("search_term") or ""

    headers, err = _build_auth_headers(request.session)
    if err:
        return HttpResponse(f"Authentication required: {err} <a href='/'>Home</a>")

    url = f"{settings.ZID_API_BASE}/managers/store/orders"
    params = {
        "page": page,
        "per_page": per_page,
    }
    if order_status:
        params["order_status"] = order_status
    if search_term:
        params["search_term"] = search_term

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

    # Extract orders list from response for display
    orders = []
    if isinstance(data, dict) and "orders" in data:
        orders = data.get("orders", [])
    elif isinstance(data, dict) and "data" in data:
        orders = data.get("data", [])
    elif isinstance(data, list):
        orders = data

    # Normalize each order into a simple dict for templates to avoid template lookup errors
    normalized = []
    for o in orders:
        try:
            # attempt dictionary-style access safely
            oid = o.get("id") or o.get("invoice_number") or o.get("order_id") or o.get("code")
        except Exception:
            oid = None

        # customer name could be nested
        customer_name = None
        try:
            cust = o.get("customer") if isinstance(o, dict) else None
            if isinstance(cust, dict):
                customer_name = cust.get("name") or cust.get("full_name")
        except Exception:
            customer_name = None
        if not customer_name:
            customer_name = o.get("customer_name") or o.get("customer_display_name")

        # status extraction
        status = None
        try:
            s = o.get("order_status") or o.get("display_status") or o.get("status")
            if isinstance(s, dict):
                status = s.get("name") or s.get("code")
            else:
                status = s
        except Exception:
            status = None

        # total and created
        total = o.get("order_total_string") or o.get("order_total") or o.get("total")
        created = o.get("created_at") or o.get("created") or o.get("issue_date")

        normalized.append({
            "id": oid,
            "customer_name": customer_name,
            "order_status": status,
            "total": total,
            "created_at": created,
            # keep original for debugging if needed
            "raw": o,
        })

    return render(request, "orders.html", {
        "req": req_json,
        "resp": resp_json,
        "orders": normalized,
        "page": page,
        "per_page": per_page,
        "order_status": order_status,
        "search_term": search_term,
    })


def get_order(request, order_id):
    """
    Retrieve single order by ID and show request/response.
    """
    headers, err = _build_auth_headers(request.session)
    if err:
        return HttpResponse(f"Authentication required: {err} <a href='/'>Home</a>")

    url = f"{settings.ZID_API_BASE}/managers/store/orders/{order_id}/view"
    req_info = {"method": "GET", "url": url, "headers": headers}
    req_json = json_module.dumps(req_info, indent=2)
    resp = requests.get(url, headers=headers)
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}
    resp_info = {"status_code": resp.status_code, "headers": dict(resp.headers), "body": data}
    resp_json = json_module.dumps(resp_info, indent=2)

    # Extract order data for display (keep original raw for debugging)
    order_raw = {}
    if isinstance(data, dict) and "order" in data:
        order_raw = data.get("order", {})
    elif isinstance(data, dict) and "data" in data:
        order_raw = data.get("data", {})
    elif isinstance(data, dict):
        order_raw = data

    # Normalize order into simple keys for template safety
    oid = None
    try:
        oid = order_raw.get("id") or order_raw.get("invoice_number") or order_raw.get("order_id") or order_raw.get("code")
    except Exception:
        oid = None

    customer_name = None
    customer_email = None
    try:
        cust = order_raw.get("customer") if isinstance(order_raw, dict) else None
        if isinstance(cust, dict):
            customer_name = cust.get("name") or cust.get("full_name")
            customer_email = cust.get("email")
    except Exception:
        customer_name = None
        customer_email = None
    if not customer_name:
        customer_name = order_raw.get("customer_name") or order_raw.get("customer_display_name")

    status = None
    try:
        s = order_raw.get("order_status") or order_raw.get("display_status") or order_raw.get("status")
        if isinstance(s, dict):
            status = s.get("name") or s.get("code") or s.get("id")
        else:
            status = s
    except Exception:
        status = None

    total = order_raw.get("order_total_string") or order_raw.get("order_total") or order_raw.get("total") or order_raw.get("total_string")
    created = order_raw.get("created_at") or order_raw.get("created") or order_raw.get("issue_date")
    updated = order_raw.get("updated_at") or order_raw.get("updated")
    payment_status = order_raw.get("payment_status") or (order_raw.get("payment") or {}).get("transaction_status")

    order = {
        "id": oid,
        "customer_name": customer_name,
        "customer_email": customer_email,
        "order_status": status,
        "total": total,
        "created_at": created,
        "updated_at": updated,
        "payment_status": payment_status,
        # include raw copy for advanced display if needed
        "raw": order_raw,
    }

    # Get available statuses for the dropdown
    statuses = _get_order_statuses(request.session)

    return render(request, "order_detail.html", {
        "req": req_json,
        "resp": resp_json,
        "order": order,
        "order_raw": order_raw,
        "order_id": order_id,
        "statuses": statuses,
    })


def _get_order_statuses(session):
    """
    Get available order statuses from Zid API.
    Falls back to standard statuses if API fails.
    Returns list of status objects.
    """
    # Standard Zid order statuses (always available as fallback)
    standard_statuses = [
        {"code": "new", "name": "new", "id": "new"},
        {"code": "preparing", "name": "preparing", "id": "preparing"},
        {"code": "ready", "name": "ready", "id": "ready"},
        {"code": "indelivery", "name": "indelivery", "id": "indelivery"},
        {"code": "delivered", "name": "delivered", "id": "delivered"},
        {"code": "cancelled", "name": "cancelled", "id": "cancelled"},
    ]

    headers, err = _build_auth_headers(session)
    if err:
        return standard_statuses

    url = f"{settings.ZID_API_BASE}/managers/store/orders/custom-statuses"
    try:
        resp = requests.get(url, headers=headers)
        data = resp.json()
        if isinstance(data, dict) and "statuses" in data:
            api_statuses = data.get("statuses", [])
            # Return API statuses if available, otherwise use standard
            return api_statuses if api_statuses else standard_statuses
        elif isinstance(data, list):
            return data if data else standard_statuses
    except Exception:
        pass
    return standard_statuses


def get_order_statuses(request):
    """
    API endpoint to get available order statuses.
    Returns JSON response.
    """
    headers, err = _build_auth_headers(request.session)
    if err:
        return HttpResponse(json_module.dumps({"error": err}), content_type="application/json", status=400)

    url = f"{settings.ZID_API_BASE}/managers/store/orders/custom-statuses"
    try:
        resp = requests.get(url, headers=headers)
        data = resp.json()
        return HttpResponse(json_module.dumps(data), content_type="application/json")
    except Exception as e:
        return HttpResponse(json_module.dumps({"error": str(e)}), content_type="application/json", status=500)


def update_order_status(request, order_id):
    """
    Update order status by ID.
    Expects POST request with 'new_status' in the body or GET params.
    """
    if request.method != "POST":
        return HttpResponse("Method not allowed. Use POST.", status=405)

    new_status = request.POST.get("new_status") or request.GET.get("new_status")
    if not new_status:
        return HttpResponse("Missing 'new_status' parameter.", status=400)

    # Optional inventory address id (required for some transitions, e.g. ready -> shipped)
    inventory_address_id = request.POST.get("inventory_address_id") or request.GET.get("inventory_address_id")

    headers, err = _build_auth_headers(request.session)
    if err:
        return HttpResponse(f"Authentication required: {err} <a href='/'>Home</a>")

    url = f"{settings.ZID_API_BASE}/managers/store/orders/{order_id}/change-order-status"
    # The Zid API expects form data with the key 'order_status' (or multipart/form-data).
    # Sending as form-encoded data (requests will set Content-Type: application/x-www-form-urlencoded)
    # or multipart/form-data (if files are present) is required. Do NOT send JSON with key 'status'.
    payload = {"order_status": new_status}
    if inventory_address_id:
        payload["inventory_address_id"] = inventory_address_id

    try:
        resp = requests.post(url, headers=headers, data=payload)
        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}

        resp_info = {
            "status_code": resp.status_code,
            "headers": dict(resp.headers),
            "body": data,
        }
        resp_json = json_module.dumps(resp_info, indent=2)

        # Redirect back to order detail with success message or error
        return render(request, "order_update_status.html", {
            "order_id": order_id,
            "new_status": new_status,
            "resp": resp_json,
            "success": resp.status_code < 400,
        })
    except Exception as e:
        return HttpResponse(f"Error updating order status: {str(e)}", status=500)


def api_console(request):
    """
    Simple API console to send arbitrary requests to Zid API (or any URL).
    By default it will include Authorization and X-Manager-Token headers built from session tokens.
    """
    result_req = None
    result_resp = None
    error = None

    if request.method == "POST":
        url = request.POST.get("endpoint") or ""
        method = (request.POST.get("method") or "GET").upper()
        body = request.POST.get("body") or ""
        content_type = request.POST.get("content_type") or "application/json"
        extra_headers_text = request.POST.get("extra_headers") or ""

        if not url:
            error = "Endpoint is required"
        else:
            # Build default headers from session tokens
            headers, err = _build_auth_headers(request.session)
            if err:
                # still allow sending if no tokens, but show message
                headers = {"Accept": "application/json"}
            else:
                # ensure Accept header
                headers.setdefault("Accept", "application/json")

            # Merge extra headers if provided as JSON (best-effort)
            if extra_headers_text:
                try:
                    extra = json_module.loads(extra_headers_text)
                    if isinstance(extra, dict):
                        headers.update({k: str(v) for k, v in extra.items()})
                except Exception:
                    # try parsing as key:value lines
                    for line in extra_headers_text.splitlines():
                        if ":" in line:
                            k, v = line.split(":", 1)
                            headers[k.strip()] = v.strip()

            # Prepare request payload
            try:
                if content_type and 'json' in content_type.lower():
                    # try to parse body as JSON
                    json_payload = None
                    data_payload = None
                    if body.strip():
                        try:
                            json_payload = json_module.loads(body)
                        except Exception:
                            # send raw text as body if cannot parse
                            data_payload = body
                    else:
                        json_payload = None
                    send_kwargs = { }
                    if json_payload is not None:
                        send_kwargs['json'] = json_payload
                    elif data_payload is not None:
                        send_kwargs['data'] = data_payload
                else:
                    # form or other content types
                    send_kwargs = {'data': body} if body else {}

                # Save request info for display
                result_req = {
                    "method": method,
                    "url": url,
                    "headers": headers,
                    "body": body,
                    "content_type": content_type,
                }

                # Perform the request
                resp = requests.request(method, url, headers=headers, timeout=30, **send_kwargs)

                # Parse response
                try:
                    resp_body = resp.json()
                except Exception:
                    resp_body = resp.text

                result_resp = {
                    "status_code": resp.status_code,
                    "headers": dict(resp.headers),
                    "body": resp_body,
                }
            except Exception as e:
                error = str(e)

    # Render console template
    return render(request, "console.html", {
        "req": json_module.dumps(result_req, indent=2) if result_req else "",
        "resp": json_module.dumps(result_resp, indent=2) if result_resp else "",
        "error": error,
    })
