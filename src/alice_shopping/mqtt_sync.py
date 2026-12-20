from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any

import paho.mqtt.client as mqtt

from .config import Settings
from .db import ShoppingDB
from .formatter import (
    content_hash,
    format_price_prompt,
    format_telegram_keyboard,
    format_telegram_message,
)

logger = logging.getLogger(__name__)


class MqttSync:
    """Публикует состояние списка в Home Assistant (MQTT Discovery) и триггерит живой пост в Telegram."""

    def __init__(self, settings: Settings, db: ShoppingDB) -> None:
        self.settings = settings
        self.db = db
        self._client: mqtt.Client | None = None
        self._connected = False
        self._debounce_timer: threading.Timer | None = None
        self._timer_lock = threading.Lock()
        self._last_tg_hash: str = ""
        self._pending_force_new: bool = False
        self._pending_price_item_id: int | None = None
        self._pending_price_timer: threading.Timer | None = None

    @property
    def prefix(self) -> str:
        return self.settings.mqtt_prefix.strip("/") or "alice-shopping"

    def start(self) -> None:
        if not self.settings.mqtt_host:
            logger.info("MQTT_HOST not set; MQTT sync disabled")
            return

        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"{self.prefix}_service",
        )
        if self.settings.mqtt_username:
            client.username_pw_set(self.settings.mqtt_username, self.settings.mqtt_password)

        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.reconnect_delay_set(min_delay=1, max_delay=30)

        try:
            client.connect_async(self.settings.mqtt_host, self.settings.mqtt_port, keepalive=60)
            client.loop_start()
            self._client = client
            logger.info("MQTT connecting to %s:%d", self.settings.mqtt_host, self.settings.mqtt_port)
        except Exception as exc:
            logger.warning("MQTT start failed: %s", exc)

    def stop(self) -> None:
        with self._timer_lock:
            if self._debounce_timer:
                self._debounce_timer.cancel()
                self._debounce_timer = None
            if self._pending_price_timer:
                self._pending_price_timer.cancel()
                self._pending_price_timer = None
        if self._client:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
            self._client = None

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        self._connected = True
        logger.info("MQTT connected (rc=%s)", reason_code)
        client.subscribe(f"{self.prefix}/telegram/callback", qos=1)
        client.subscribe(f"{self.prefix}/telegram/text", qos=1)
        self._publish_discovery()
        self.publish_state()
        self._publish_awaiting_price(False)

    def _publish_awaiting_price(self, active: bool) -> None:
        self._publish(f"{self.prefix}/state/awaiting_price", "ON" if active else "OFF", retain=True)

    def _clear_pending_price(self, *, notify_clear: bool = True) -> None:
        with self._timer_lock:
            self._pending_price_item_id = None
            if self._pending_price_timer:
                self._pending_price_timer.cancel()
                self._pending_price_timer = None
        self._publish_awaiting_price(False)
        if notify_clear:
            self._publish(f"{self.prefix}/telegram/prompt_clear", {"clear": True}, retain=False)

    def _start_pending_price(self, item: dict[str, Any]) -> None:
        with self._timer_lock:
            self._pending_price_item_id = int(item["id"])
            if self._pending_price_timer:
                self._pending_price_timer.cancel()
            self._pending_price_timer = threading.Timer(120.0, self._clear_pending_price)
            self._pending_price_timer.daemon = True
            self._pending_price_timer.start()
        self._publish_awaiting_price(True)
        prompt = format_price_prompt(item, currency=self.settings.currency)
        self._publish(f"{self.prefix}/telegram/prompt", prompt, retain=False)

    @staticmethod
    def _parse_price_text(raw: str) -> float | None:
        cleaned = re.sub(r"\s+", "", (raw or "").strip().lower()).replace(",", ".")
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:₸|тг|тенге|руб|р|₽)?", cleaned)
        if not m:
            return None
        val = float(m.group(1))
        return val if val >= 0 else None

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        if msg.topic == f"{self.prefix}/telegram/text":
            self._handle_telegram_text(msg.payload.decode("utf-8", errors="ignore"))
            return
        if msg.topic != f"{self.prefix}/telegram/callback":
            return
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except Exception as exc:
            logger.warning("Invalid telegram callback payload: %s", exc)
            return

        cmd = str(data.get("command") or "").strip()
        args_list = data.get("args") or []
        if not args_list and data.get("arg"):
            args_list = [data.get("arg")]
        arg0 = str(args_list[0]).strip() if len(args_list) > 0 else ""
        arg1 = str(args_list[1]).strip() if len(args_list) > 1 else ""
        logger.info("Telegram callback received: cmd=%r args=%r", cmd, args_list)

        if cmd == "/shop_toggle" and arg0.isdigit():
            item_id = int(arg0)
            item = self.db.get_item(item_id)
            if not item:
                return
            if not item["checked"]:
                # Запрашиваем цену перед переносом в «Куплено»
                self._start_pending_price(item)
            else:
                # Снятие галочки — сразу без лишних вопросов
                self._clear_pending_price(notify_clear=False)
                self.db.update_item(item_id, checked=False, learn_catalog=False, event_source="telegram")
                self.notify_change(immediate_telegram=True)
        elif cmd == "/shop_price" and arg0.isdigit():
            item_id = int(arg0)
            price_val: float | None = None
            if arg1 and arg1.lower() != "none":
                price_val = self._parse_price_text(arg1)
            self._clear_pending_price(notify_clear=True)
            item = self.db.get_item(item_id)
            if item:
                self.db.update_item(
                    item_id,
                    checked=True,
                    price=price_val,
                    learn_catalog=False,
                    event_source="telegram",
                )
                self.notify_change(immediate_telegram=True)
        elif cmd == "/shop_price_cancel":
            self._clear_pending_price(notify_clear=True)
        elif cmd == "/shop_new_list":
            self._clear_pending_price(notify_clear=True)
            self.db.create_list(close_previous=True, carry_over_unchecked=False)
            self.notify_change(immediate_telegram=True, force_new_telegram=True)
        elif cmd == "/shop_clear_checked":
            self._clear_pending_price(notify_clear=True)
            removed = self.db.clear_checked()
            if removed > 0:
                self.notify_change(immediate_telegram=True)

    def _handle_telegram_text(self, raw_payload: str) -> None:
        item_id = self._pending_price_item_id
        if item_id is None:
            return
        text = raw_payload.strip()
        try:
            parsed = json.loads(raw_payload)
            if isinstance(parsed, dict) and "text" in parsed:
                text = str(parsed["text"]).strip()
        except Exception:
            pass
        price_val = self._parse_price_text(text)
        if price_val is None:
            return
        logger.info("Telegram price reply received: item_id=%d price=%s", item_id, price_val)
        self._clear_pending_price(notify_clear=True)
        item = self.db.get_item(item_id)
        if item:
            self.db.update_item(
                item_id,
                checked=True,
                price=price_val,
                learn_catalog=False,
                event_source="telegram",
            )
            self.notify_change(immediate_telegram=True)

    def _on_disconnect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        self._connected = False
        logger.warning("MQTT disconnected (rc=%s)", reason_code)

    def _publish(self, topic: str, payload: str | dict[str, Any], retain: bool = False) -> None:
        if not self._client:
            return
        data = json.dumps(payload, ensure_ascii=False) if isinstance(payload, dict) else str(payload)
        try:
            self._client.publish(topic, data, qos=1, retain=retain)
        except Exception as exc:
            logger.warning("MQTT publish to %s failed: %s", topic, exc)

    def _publish_discovery(self) -> None:
        device = {
            "identifiers": ["alice_shopping_service"],
            "name": "Список покупок (Алиса)",
            "manufacturer": "Alice Shopping",
            "model": "Smart Shopping List",
        }
        sensors = [
            {
                "object_id": "alice_shopping_version",
                "unique_id": "alice_shopping_version",
                "name": "Версия списка покупок",
                "state_topic": f"{self.prefix}/state/version",
                "icon": "mdi:sync",
                "entity_category": "diagnostic",
                "device": device,
            },
            {
                "object_id": "alice_shopping_count",
                "unique_id": "alice_shopping_count",
                "name": "Товаров к покупке",
                "state_topic": f"{self.prefix}/state/count",
                "icon": "mdi:cart-outline",
                "unit_of_measurement": "шт",
                "device": device,
            },
        ]
        for cfg in sensors:
            uid = cfg["unique_id"]
            self._publish(f"homeassistant/sensor/{uid}/config", cfg, retain=True)

        self._publish(
            "homeassistant/binary_sensor/alice_shopping_awaiting_price/config",
            {
                "object_id": "alice_shopping_awaiting_price",
                "unique_id": "alice_shopping_awaiting_price",
                "name": "Ожидает цену в Telegram",
                "state_topic": f"{self.prefix}/state/awaiting_price",
                "payload_on": "ON",
                "payload_off": "OFF",
                "icon": "mdi:cash-register",
                "entity_category": "diagnostic",
                "device": device,
            },
            retain=True,
        )

    def publish_state(self) -> None:
        version = self.db.get_version()
        unchecked = self.db.list_items(include_checked=False)
        self._publish(f"{self.prefix}/state/version", str(version), retain=True)
        self._publish(f"{self.prefix}/state/count", str(len(unchecked)), retain=True)

    def notify_change(
        self,
        debounce_seconds: float | None = None,
        immediate_telegram: bool = False,
        force_new_telegram: bool = False,
    ) -> None:
        """Вызывается при любом изменении списка: мгновенно обновляет HA-сенсоры и планирует правку Telegram."""
        self.publish_state()
        if force_new_telegram:
            self._pending_force_new = True
        if immediate_telegram:
            self.flush_telegram_if_changed()
            return
        delay = max(
            0.5,
            float(debounce_seconds if debounce_seconds is not None else self.settings.telegram_debounce_seconds),
        )
        with self._timer_lock:
            if self._debounce_timer:
                self._debounce_timer.cancel()
            self._debounce_timer = threading.Timer(delay, self._flush_telegram_debounced)
            self._debounce_timer.daemon = True
            self._debounce_timer.start()

    def flush_telegram_if_changed(self) -> None:
        """Мгновенно отправляет/редактирует пост в Telegram, если список изменился (например, при закрытии навыка Алисы)."""
        with self._timer_lock:
            if self._debounce_timer:
                self._debounce_timer.cancel()
                self._debounce_timer = None
        self._flush_telegram_debounced()

    def _flush_telegram_debounced(self) -> None:
        active_list = self.db.get_active_list()
        items = self.db.list_items(include_checked=True, list_id=active_list["id"])
        force_new = self._pending_force_new
        h = f"{active_list['id']}:{active_list['title']}:{content_hash(items)}"
        if not force_new and h == self._last_tg_hash:
            return
        self._last_tg_hash = h
        self._pending_force_new = False
        self._publish_telegram_payload(items, list_title=active_list["title"], force_new=force_new)

    def trigger_telegram_sync(self, force_new: bool = False) -> str:
        """Немедленная синхронизация (или создание нового поста) в Telegram-канале."""
        with self._timer_lock:
            if self._debounce_timer:
                self._debounce_timer.cancel()
                self._debounce_timer = None
        active_list = self.db.get_active_list()
        items = self.db.list_items(include_checked=True, list_id=active_list["id"])
        self._last_tg_hash = f"{active_list['id']}:{active_list['title']}:{content_hash(items)}"
        self._pending_force_new = False
        return self._publish_telegram_payload(items, list_title=active_list["title"], force_new=force_new)

    def _publish_telegram_payload(
        self,
        items: list[dict[str, Any]],
        *,
        list_title: str = "Список покупок",
        force_new: bool = False,
    ) -> str:
        text = format_telegram_message(
            items,
            tz_name=self.settings.tz,
            currency=self.settings.currency,
            list_title=list_title,
        )
        keyboard = format_telegram_keyboard(items)
        unchecked_count = sum(1 for it in items if not it["checked"])
        self._publish(
            f"{self.prefix}/telegram/sync",
            {
                "text": text,
                "inline_keyboard": keyboard,
                "force_new": force_new,
                "unchecked_count": unchecked_count,
                "version": self.db.get_version(),
            },
            retain=False,
        )
        return text
