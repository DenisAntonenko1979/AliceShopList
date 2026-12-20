from __future__ import annotations

import html
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from .. import __version__

router = APIRouter()


def _find_card_js_path(configured_path: str) -> Path | None:
    candidates = [
        Path(configured_path),
        Path(__file__).resolve().parents[3] / "ha" / "www" / "alice-shopping-card.js",
        Path("/app/ha/www/alice-shopping-card.js"),
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


@router.get("/webapp-static/alice-shopping-card.js")
def serve_webapp_card_js(request: Request) -> Response:
    cfg = request.app.state.settings
    path = _find_card_js_path(cfg.webapp_card_path)
    if not path:
        raise HTTPException(status_code=404, detail="alice-shopping-card.js not found")
    return Response(
        content=path.read_bytes(),
        media_type="application/javascript; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )


@router.get("/webapp/{token}", response_class=HTMLResponse)
def serve_webapp_page(request: Request, token: str) -> HTMLResponse:
    db = request.app.state.db
    hh = db.get_household_by_token(token)
    if not hh:
        return HTMLResponse(
            content="""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>Доступ закрыт</title>
  <style>
    body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
           background: #f4f7fb; color: #0f172a; display: flex; min-height: 100vh; align-items: center; justify-content: center; padding: 20px; }
    .box { max-width: 380px; background: #fff; border-radius: 20px; padding: 28px 24px; text-align: center;
           box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08); border: 1px solid rgba(15, 23, 42, 0.08); }
    h1 { margin: 0 0 10px; font-size: 20px; }
    p { margin: 0; font-size: 14px; color: #52627a; line-height: 1.5; }
  </style>
</head>
<body>
  <div class="box">
    <h1>🔒 Доступ закрыт</h1>
    <p>Ссылка недействительна или доступ для этой семьи приостановлен. Попросите новую ссылку в Telegram-боте.</p>
  </div>
</body>
</html>""",
            status_code=403,
            headers={"Cache-Control": "no-store"},
        )

    safe_title = html.escape(f"Купить пожрать · {hh['name']}")
    token_json = json.dumps(token)
    hh_name_json = json.dumps(hh["name"])
    version_json = json.dumps(__version__)

    page = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover" />
  <title>{safe_title}</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {{
      color-scheme: light;
      --primary-background-color: #f4f7fb;
      --card-background-color: #ffffff;
      --secondary-background-color: #eef4fa;
      --primary-text-color: #0f172a;
      --secondary-text-color: #52627a;
      --primary-color: #0d9488;
      --accent-color: #0f766e;
      --divider-color: rgba(15, 23, 42, 0.10);
      --ha-card-border-radius: 18px;
      --ha-card-box-shadow: 0 8px 28px rgba(15, 23, 42, 0.06);
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      min-height: 100%;
      background: linear-gradient(180deg, #eaf3f9 0%, #f6f9fc 35%, #f4f7fb 100%);
      color: #0f172a;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif;
      -webkit-font-smoothing: antialiased;
    }}
    .shell {{
      max-width: 780px;
      margin: 0 auto;
      padding: 10px 10px calc(24px + env(safe-area-inset-bottom, 0px));
    }}
    alice-shopping-card {{
      display: block;
    }}
    .boot-msg {{
      text-align: center;
      padding: 48px 16px;
      color: #52627a;
      font-size: 14px;
    }}
  </style>
</head>
<body>
  <div class="shell" id="app">
    <div class="boot-msg">Загружаем список покупок…</div>
  </div>
  <script>
    (function () {{
      const TOKEN = {token_json};
      const HH_NAME = {hh_name_json};
      const APP_VERSION = {version_json};

      const tg = window.Telegram && window.Telegram.WebApp;
      let userName = HH_NAME;
      if (tg) {{
        try {{
          tg.ready();
          tg.expand();
          if (tg.setHeaderColor) tg.setHeaderColor('#eaf3f9');
          if (tg.setBackgroundColor) tg.setBackgroundColor('#f4f7fb');
          const u = tg.initDataUnsafe && tg.initDataUnsafe.user;
          if (u && (u.first_name || u.username)) {{
            userName = u.first_name || u.username;
          }}
        }} catch (_e) {{}}
      }}

      const viaHaProxy = window.location.pathname.indexOf('/api/alice_shopping/webapp/') !== -1;
      const scriptUrl = viaHaProxy
        ? '/api/alice_shopping/webapp-static/alice-shopping-card.js?v=' + encodeURIComponent(APP_VERSION)
        : '/webapp-static/alice-shopping-card.js?v=' + encodeURIComponent(APP_VERSION);
      const apiBase = viaHaProxy
        ? '/api/alice_shopping/webapp-api/' + encodeURIComponent(TOKEN)
        : '/api';

      const s = document.createElement('script');
      s.src = scriptUrl;
      s.onload = function () {{
        const root = document.getElementById('app');
        root.innerHTML = '';
        const card = document.createElement('alice-shopping-card');
        card.setConfig({{
          title: 'Купить пожрать · ' + HH_NAME,
          webapp_api_base: apiBase,
          webapp_token: viaHaProxy ? '' : TOKEN,
          webapp_user: userName,
          standalone: true
        }});
        root.appendChild(card);
      }};
      s.onerror = function () {{
        document.getElementById('app').innerHTML =
          '<div class="boot-msg">Не удалось загрузить интерфейс. Обновите страницу.</div>';
      }};
      document.head.appendChild(s);
    }})();
  </script>
</body>
</html>"""
    return HTMLResponse(
        content=page,
        status_code=200,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )
