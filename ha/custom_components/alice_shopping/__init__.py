"""Home Assistant proxy integration for Alice Shopping (Nabu Casa friendly).

Exposes HTTP endpoints inside Home Assistant:
1. POST /api/alice_shopping/webhook/{token} (requires_auth=False)
   -> Forwards Yandex Dialogs requests over Nabu Casa Remote UI to the local Docker backend.
2. GET|POST|PATCH|DELETE /api/alice_shopping/proxy/{subpath} (requires_auth=True)
   -> Authenticated proxy for the Lovelace dashboard card so it works both on LAN
      and remotely via Nabu Casa without mixed-content or LAN IP issues.
3. GET /api/alice_shopping/webapp/{token} (requires_auth=False)
   -> Standalone light-theme Telegram Mini App / WebApp for invited relatives (strictly token-scoped).
4. GET /api/alice_shopping/webapp-static/{filename} (requires_auth=False)
   -> Serves alice-shopping-card.js with Cache-Control: no-cache for the Mini App.
5. GET|POST|PATCH|DELETE /api/alice_shopping/webapp-api/{token}/{subpath} (requires_auth=False)
   -> Token-scoped API proxy for the Mini App (token validated per household in FastAPI backend).
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from urllib.parse import quote

import aiohttp
from aiohttp import web
import voluptuous as vol

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

_LOGGER = logging.getLogger(__name__)

DOMAIN = "alice_shopping"
CONF_BACKEND_URL = "backend_url"
CONF_WEBHOOK_TOKEN = "webhook_token"

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_BACKEND_URL): cv.url,
                vol.Required(CONF_WEBHOOK_TOKEN): cv.string,
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    conf = config.get(DOMAIN)
    if not conf:
        return True

    backend_url = conf[CONF_BACKEND_URL].rstrip("/")
    webhook_token = conf[CONF_WEBHOOK_TOKEN]

    hass.http.register_view(AliceWebhookView(hass, backend_url, webhook_token))
    hass.http.register_view(AliceApiProxyView(hass, backend_url))
    hass.http.register_view(AliceWebAppView(hass, backend_url))
    hass.http.register_view(AliceWebAppStaticView(hass, backend_url))
    hass.http.register_view(AliceWebAppApiProxyView(hass, backend_url))

    _LOGGER.info("alice_shopping proxy + webapp registered -> %s", backend_url)
    return True


class AliceWebhookView(HomeAssistantView):
    """Unauthenticated (token-protected) endpoint for Yandex Dialogs via Nabu Casa."""

    url = "/api/alice_shopping/webhook/{token}"
    name = "api:alice_shopping:webhook"
    requires_auth = False

    def __init__(self, hass: HomeAssistant, backend_url: str, webhook_token: str) -> None:
        self._hass = hass
        self._backend_url = backend_url
        self._webhook_token = webhook_token

    async def post(self, request: web.Request, token: str) -> web.Response:
        if not hmac.compare_digest(token or "", self._webhook_token):
            _LOGGER.warning("Rejected Alice webhook call with invalid token")
            return web.Response(status=403, text="Forbidden")

        try:
            body = await request.read()
            session = async_get_clientsession(self._hass)
            timeout = aiohttp.ClientTimeout(total=2.7)
            async with session.post(
                f"{self._backend_url}/alice/webhook",
                data=body,
                headers={"Content-Type": "application/json"},
                timeout=timeout,
            ) as resp:
                resp_body = await resp.read()
                return web.Response(
                    status=resp.status,
                    body=resp_body,
                    content_type="application/json",
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            _LOGGER.error("Alice webhook proxy error: %s", exc)
            fallback = {
                "version": "1.0",
                "response": {
                    "text": "Сервер списка покупок сейчас не отвечает. Попробуйте через минуту.",
                    "end_session": True,
                },
            }
            return web.json_response(fallback, status=200)


class AliceApiProxyView(HomeAssistantView):
    """Authenticated proxy for Lovelace dashboard card calls."""

    url = "/api/alice_shopping/proxy/{subpath:.*}"
    name = "api:alice_shopping:proxy"
    requires_auth = True

    def __init__(self, hass: HomeAssistant, backend_url: str) -> None:
        self._hass = hass
        self._backend_url = backend_url

    async def _forward(self, request: web.Request, subpath: str) -> web.Response:
        clean_path = subpath.lstrip("/")
        target = f"{self._backend_url}/api/{clean_path}"
        if request.query_string:
            target = f"{target}?{request.query_string}"

        headers: dict[str, str] = {}
        content_type = request.headers.get("Content-Type")
        if content_type:
            headers["Content-Type"] = content_type

        hass_user = request.get("hass_user")
        if hass_user and getattr(hass_user, "name", None):
            headers["X-HA-User"] = quote(str(hass_user.name), safe="")

        body = await request.read() if request.method in ("POST", "PATCH", "PUT") else None
        session = async_get_clientsession(self._hass)

        try:
            async with session.request(
                request.method,
                target,
                data=body,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=60.0),
            ) as resp:
                resp_body = await resp.read()
                return web.Response(
                    status=resp.status,
                    body=resp_body,
                    content_type=resp.content_type or "application/json",
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            _LOGGER.error("Alice shopping API proxy error (%s %s): %s", request.method, target, exc)
            return web.json_response(
                {"detail": f"Backend unreachable: {exc}"},
                status=502,
            )

    async def get(self, request: web.Request, subpath: str) -> web.Response:
        return await self._forward(request, subpath)

    async def post(self, request: web.Request, subpath: str) -> web.Response:
        return await self._forward(request, subpath)

    async def patch(self, request: web.Request, subpath: str) -> web.Response:
        return await self._forward(request, subpath)

    async def delete(self, request: web.Request, subpath: str) -> web.Response:
        return await self._forward(request, subpath)


class AliceWebAppView(HomeAssistantView):
    """Token-protected standalone Telegram Mini App HTML page for invited households."""

    url = "/api/alice_shopping/webapp/{token}"
    name = "api:alice_shopping:webapp"
    requires_auth = False

    def __init__(self, hass: HomeAssistant, backend_url: str) -> None:
        self._hass = hass
        self._backend_url = backend_url

    async def get(self, request: web.Request, token: str) -> web.Response:
        session = async_get_clientsession(self._hass)
        try:
            async with session.get(
                f"{self._backend_url}/webapp/{quote(token, safe='')}",
                timeout=aiohttp.ClientTimeout(total=15.0),
            ) as resp:
                resp_body = await resp.read()
                return web.Response(
                    status=resp.status,
                    body=resp_body,
                    content_type=resp.content_type or "text/html",
                    charset="utf-8",
                    headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            _LOGGER.error("Alice WebApp proxy error: %s", exc)
            return web.Response(status=502, text="Service unavailable")


class AliceWebAppStaticView(HomeAssistantView):
    """Serves the bundled shopping card JS to the Mini App with no-cache headers."""

    url = "/api/alice_shopping/webapp-static/{filename}"
    name = "api:alice_shopping:webapp_static"
    requires_auth = False

    def __init__(self, hass: HomeAssistant, backend_url: str) -> None:
        self._hass = hass
        self._backend_url = backend_url

    async def get(self, request: web.Request, filename: str) -> web.Response:
        if filename != "alice-shopping-card.js":
            return web.Response(status=404, text="Not found")
        session = async_get_clientsession(self._hass)
        try:
            async with session.get(
                f"{self._backend_url}/webapp-static/alice-shopping-card.js",
                timeout=aiohttp.ClientTimeout(total=15.0),
            ) as resp:
                resp_body = await resp.read()
                return web.Response(
                    status=resp.status,
                    body=resp_body,
                    content_type="application/javascript",
                    charset="utf-8",
                    headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            _LOGGER.error("Alice WebApp static proxy error: %s", exc)
            return web.Response(status=502, text="Service unavailable")


class AliceWebAppApiProxyView(HomeAssistantView):
    """Token-scoped API proxy for relatives' Telegram Mini App (never accesses HA APIs)."""

    url = "/api/alice_shopping/webapp-api/{token}/{subpath:.*}"
    name = "api:alice_shopping:webapp_api"
    requires_auth = False

    def __init__(self, hass: HomeAssistant, backend_url: str) -> None:
        self._hass = hass
        self._backend_url = backend_url

    async def _forward(self, request: web.Request, token: str, subpath: str) -> web.Response:
        clean_path = subpath.lstrip("/")
        target = f"{self._backend_url}/api/{clean_path}"
        if request.query_string:
            target = f"{target}?{request.query_string}"

        headers: dict[str, str] = {"X-Webapp-Token": token}
        content_type = request.headers.get("Content-Type")
        if content_type:
            headers["Content-Type"] = content_type
        ha_user = request.headers.get("X-HA-User")
        if ha_user:
            headers["X-HA-User"] = ha_user

        body = await request.read() if request.method in ("POST", "PATCH", "PUT") else None
        session = async_get_clientsession(self._hass)

        try:
            async with session.request(
                request.method,
                target,
                data=body,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=60.0),
            ) as resp:
                resp_body = await resp.read()
                out_headers = {}
                disp = resp.headers.get("Content-Disposition")
                if disp:
                    out_headers["Content-Disposition"] = disp
                return web.Response(
                    status=resp.status,
                    body=resp_body,
                    content_type=resp.content_type or "application/json",
                    headers=out_headers,
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            _LOGGER.error("Alice WebApp API proxy error (%s %s): %s", request.method, target, exc)
            return web.json_response({"detail": f"Backend unreachable: {exc}"}, status=502)

    async def get(self, request: web.Request, token: str, subpath: str) -> web.Response:
        return await self._forward(request, token, subpath)

    async def post(self, request: web.Request, token: str, subpath: str) -> web.Response:
        return await self._forward(request, token, subpath)

    async def patch(self, request: web.Request, token: str, subpath: str) -> web.Response:
        return await self._forward(request, token, subpath)

    async def delete(self, request: web.Request, token: str, subpath: str) -> web.Response:
        return await self._forward(request, token, subpath)
