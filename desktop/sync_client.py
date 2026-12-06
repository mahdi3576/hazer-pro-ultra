"""Small standard-library client for HAZER Cloud desktop snapshot sync."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

class HazerCloudError(RuntimeError):
    pass

class HazerCloudClient:
    def __init__(self, base_url: str, timeout: int = 20):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token = ""

    def _request(self, method: str, path: str, payload=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(self.base_url + path, data=body, headers=headers, method=method)
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("detail", str(exc))
            except Exception:
                detail = str(exc)
            raise HazerCloudError(f"HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise HazerCloudError(f"ارتباط با HAZER Cloud برقرار نشد: {exc.reason}") from exc

    def login(self, email: str, password: str):
        result = self._request("POST", "/api/v1/auth/login", {"email": email, "password": password})
        self.token = result["access_token"]
        return result.get("user", {})

    def push_snapshot(self, payload: dict):
        return self._request("PUT", "/api/v1/sync/desktop", {"payload": payload})

    def pull_snapshot(self):
        return self._request("GET", "/api/v1/sync/desktop")
