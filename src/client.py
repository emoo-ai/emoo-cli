"""HTTP client with auto token management, auto-refresh, 4083 retry, and request caching."""

import hashlib
import json as _json
import time
from typing import Optional

import requests

from . import config
from .errors import AuthError, ServerError, from_api_response

# Global cache shared across all client instances
_cache: dict[str, tuple[float, dict]] = {}
_cache_ttl: int = 300  # 5 minutes default, 0 = disabled


def set_cache_ttl(seconds: int):
    """Set request cache TTL. 0 disables caching."""
    global _cache_ttl
    _cache_ttl = seconds


def clear_cache():
    """Clear the request cache."""
    global _cache
    _cache = {}


class EmooClient:
    def __init__(self, base_url: Optional[str] = None, user_id: Optional[str] = None,
                 use_cache: bool = True):
        self.base_url = (base_url or config.get_base_url()).rstrip("/")
        self._use_api_key = config.is_api_key_auth()
        self.user_id = None if self._use_api_key else (user_id or config.get_default_user_id())
        self.use_cache = use_cache

    @property
    def cache_scope(self) -> str:
        """按部署和实际请求身份隔离本地数据，不在文件名中暴露凭证。"""
        if self._use_api_key:
            identity = ["api_key", config.get_api_key()]
        else:
            client_id, _ = config.get_client_credentials()
            if not client_id:
                raise AuthError("请先登录再使用知识图谱")
            if not self.user_id:
                raise AuthError("请用 --user-id 指定知识图谱所属员工")
            identity = ["oauth", client_id, self.user_id]
        raw = _json.dumps([self.base_url, identity])
        return hashlib.sha256(raw.encode()).hexdigest()

    def _ensure_token(self) -> None:
        if self._use_api_key:
            return
        token = config.get_token()
        if not token:
            self._refresh_token()
        else:
            expires = config.load().get("expires_at", 0)
            if time.time() > expires - 60:
                self._refresh_token()

    def _refresh_token(self) -> None:
        client_id, client_secret = config.get_client_credentials()
        if not client_id or not client_secret:
            raise AuthError("未配置 client_id/client_secret")
        cfg = config.load()
        cfg.update(self.fetch_token(self.base_url, client_id, client_secret))
        config.save(cfg)

    @staticmethod
    def fetch_token(base_url: str, client_id: str, client_secret: str) -> dict:
        try:
            resp = requests.get(
                f"{base_url.rstrip('/')}/auth/token",
                params={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                },
                timeout=30,
            )
        except requests.RequestException:
            # 换令牌的 URL 含密钥，不能把底层异常输出到终端。
            raise ServerError("获取令牌失败，请检查部署地址和网络连接") from None
        body = EmooClient._check_response(resp)
        data = body.get("data")
        if (body.get("code") != 200 or not isinstance(data, dict)
                or not isinstance(data.get("access_token"), str) or not data["access_token"]
                or not isinstance(data.get("expires_in"), (int, float)) or data["expires_in"] <= 0):
            raise ServerError("获取令牌失败，服务未返回有效的令牌和有效期")

        return {"access_token": data["access_token"],
                "expires_at": int(time.time()) + data["expires_in"]}

    def _headers(self) -> dict:
        if self._use_api_key:
            return {"Authorization": f"Bearer {config.get_api_key()}"}
        h = {"Authorization": f"Bearer {config.get_token()}"}
        if self.user_id:
            h["Emoo-User-Id"] = self.user_id
        return h

    @staticmethod
    def _check_response(resp: requests.Response) -> dict:
        """Check API response and return body or raise structured error."""
        try:
            body = resp.json()
        except ValueError:
            raise ServerError(f"API 返回非 JSON 响应 (HTTP {resp.status_code})", resp.status_code) from None
        if not isinstance(body, dict):
            raise ServerError("API 返回了无效的响应格式", resp.status_code)
        code = body.get("code")
        if code is not None and code != 200:
            raise from_api_response(
                code=code,
                http_status=resp.status_code,
                message=body.get("message", "") or body.get("error", ""),
            )
        if not resp.ok:
            raise from_api_response(
                code=resp.status_code,
                http_status=resp.status_code,
                message=body.get("message", "") or body.get("error", ""),
            )
        return body

    def _cache_key(self, headers: dict, method: str, path: str,
                   params: Optional[dict] = None,
                   body: Optional[dict] = None) -> str:
        """Generate a cache key from request parameters."""
        raw = _json.dumps([self.base_url, headers, method, path, params, body], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _request(self, method: str, path: str,
                 params: Optional[dict] = None, body: Optional[dict] = None) -> dict:
        """Make HTTP request, auto-refresh token on auth error and retry once.

        Caches GET requests according to _cache_ttl (default 5 min).
        """
        global _cache, _cache_ttl

        self._ensure_token()
        headers = self._headers()
        # Check cache (GET only for safety)
        if self.use_cache and _cache_ttl > 0 and method == "GET":
            key = self._cache_key(headers, method, path, params, body)
            if key in _cache:
                ts, data = _cache[key]
                if time.time() - ts < _cache_ttl:
                    return data
                del _cache[key]

        # Retry up to 3 times on transient network errors
        last_error = None
        for attempt in range(3):
            try:
                resp = requests.request(
                    method,
                    f"{self.base_url}{path}",
                    headers=headers,
                    params=params,
                    json=body,
                    timeout=60,
                )
                break
            except (requests.exceptions.SSLError,
                    requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout) as e:
                last_error = e
                if attempt < 2:
                    time.sleep(1 * (attempt + 1))
        else:
            raise last_error  # type: ignore[misc]

        try:
            result = self._check_response(resp)
        except AuthError:
            if not self._use_api_key:
                self._refresh_token()
                headers = self._headers()
                resp = requests.request(
                    method,
                    f"{self.base_url}{path}",
                    headers=headers,
                    params=params,
                    json=body,
                    timeout=60,
                )
                result = self._check_response(resp)
            else:
                raise

        # Store in cache
        if self.use_cache and _cache_ttl > 0 and method == "GET":
            key = self._cache_key(headers, method, path, params, body)
            _cache[key] = (time.time(), result)

        return result

    def request(self, method: str, path: str,
                params: Optional[dict] = None, body: Optional[dict] = None) -> dict:
        """Public raw request method (for L3 passthrough)."""
        return self._request(method, path, params=params, body=body)

    def get(self, path: str, params: Optional[dict] = None) -> dict:
        return self._request("GET", path, params=params)

    def post(self, path: str, body: Optional[dict] = None) -> dict:
        return self._request("POST", path, body=body)

    def put(self, path: str, body: dict | list | None = None) -> dict:
        return self._request("PUT", path, body=body)

    def delete(self, path: str, body: Optional[dict] = None) -> dict:
        return self._request("DELETE", path, body=body)
