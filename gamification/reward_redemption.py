from __future__ import annotations

import json
import os
import platform
import tempfile
from typing import Any, Dict, Optional

import requests
from aqt import mw
from aqt.qt import *

from ..ui_kit.onigiri_notifications import notify_info as showInfo
from . import redeem_net
from ..core.translations import tr


REWARD_API_URL = "https://script.google.com/macros/s/AKfycbyQl6b_cPnXJEJeEJryvsuRzZYclfIt_LWN1Mqqf63FjzCbKdPKV_uHIgYtHIXmAbnB/exec"
BUY_CODES_URL = "https://buymeacoffee.com/peacemonk/extras"


def _qt_version() -> tuple[int, int, int]:
    """Return the running Qt version without assuming a specific PyQt major."""
    try:
        # aqt.qt is the compatibility layer used by Anki's supported add-on
        # API. Keep the fallback for older builds that did not re-export it.
        from aqt.qt import QT_VERSION_STR
    except (ImportError, AttributeError):
        try:
            from PyQt6.QtCore import QT_VERSION_STR
        except ImportError:
            try:
                from PyQt5.QtCore import QT_VERSION_STR
            except ImportError:
                return (0, 0, 0)

    try:
        parts = [int(part) for part in QT_VERSION_STR.split(".")[:3]]
        return tuple((parts + [0, 0, 0])[:3])
    except (AttributeError, TypeError, ValueError):
        return (0, 0, 0)


def _use_deferred_redeem_progress() -> bool:
    """Avoid Qt's macOS busy-cursor conversion in Qt 6.9 and newer.

    Qt's immediate override-cursor path can crash inside CoreGraphics on
    macOS. On older Anki/PyQt versions we retain the immediate progress UI.
    """
    return platform.system() == "Darwin" and _qt_version() >= (6, 9, 0)


def _start_redeem_progress() -> None:
    progress = getattr(mw, "progress", None)
    if progress is None:
        return

    if _use_deferred_redeem_progress():
        progress.start(label="Redeeming code...")
    else:
        progress.start(label="Redeeming code...", immediate=True)


def _night_mode() -> bool:
    try:
        return bool(mw and mw.pm and mw.pm.night_mode())
    except Exception:
        return False


def _profile_name() -> str:
    try:
        return mw.pm.name or "default"
    except Exception:
        return "default"


def _addon_path() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _device_pixel_ratio(widget=None) -> float:
    candidates = []
    if widget is not None:
        try:
            candidates.append(widget.devicePixelRatioF())
        except Exception:
            pass
        try:
            screen = widget.screen()
            if screen is not None:
                candidates.append(screen.devicePixelRatio())
        except Exception:
            pass
    try:
        app = getattr(mw, "app", None)
        screen = app.primaryScreen() if app else None
        if screen is not None:
            candidates.append(screen.devicePixelRatio())
    except Exception:
        pass

    for value in candidates:
        try:
            ratio = float(value)
        except (TypeError, ValueError):
            continue
        if ratio > 0:
            return max(1.0, min(ratio, 4.0))
    return 1.0


def _atomic_write_json(path: str, data: Dict[str, Any]) -> None:
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix="reward_", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass
        raise


class RewardCodeDialog(QDialog):
    def __init__(self, parent=None, context: str = "reward") -> None:
        super().__init__(parent)
        self.context = context
        self.setWindowTitle(tr("redeem_reward_title"))
        self.setFixedWidth(430)
        self.setModal(True)
        self.finished.connect(self.deleteLater)
        self._setup_ui()

    def _setup_ui(self) -> None:
        if self.context == "hex":
            self._setup_hex_ui()
            return
        if self.context == "onigimon":
            self._setup_onigimon_ui()
            return

        dark = _night_mode()
        bg = "#101820" if dark else "#f7fbff"
        panel = "#182634" if dark else "#ffffff"
        text = "#f5fbff" if dark else "#18313f"
        muted = "#9fb4c2" if dark else "#607989"
        accent = "#28a6ff" if self.context == "hex" else "#ffbd24"
        accent_2 = "#36d6a1" if self.context == "hex" else "#f06aa8"

        title_text = "Redeem Hex Code" if self.context == "hex" else "Redeem Onigimon Code"
        hint_text = (
            "Paste a Hex Coins code from Hexagon Land."
            if self.context == "hex"
            else "Paste a Comet Shards, Star Pieces, or Onigimon item code."
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 24, 24, 22)
        layout.setSpacing(16)

        hero = QWidget()
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(18, 18, 18, 18)
        hero_layout.setSpacing(8)

        icon = QLabel("HX" if self.context == "hex" else "ON")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(48, 48)
        icon.setStyleSheet(f"""
            QLabel {{
                background: {accent};
                color: {"#05131f" if self.context == "hex" else "#3b2606"};
                border-radius: 14px;
                font-size: 15px;
                font-weight: 900;
            }}
        """)
        hero_layout.addWidget(icon, alignment=Qt.AlignmentFlag.AlignCenter)

        title = QLabel(title_text)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {text}; font-size: 23px; font-weight: 900;")
        hero_layout.addWidget(title)

        subtitle = QLabel(hint_text)
        subtitle.setWordWrap(True)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet(f"color: {muted}; font-size: 13px; font-weight: 600;")
        hero_layout.addWidget(subtitle)
        hero.setStyleSheet(f"""
            QWidget {{
                background: {panel};
                border: 1px solid {"#2a4052" if dark else "#dbeaf2"};
                border-radius: 18px;
            }}
        """)
        layout.addWidget(hero)

        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText(tr("paste_code_short"))
        self.code_input.setClearButtonEnabled(True)
        self.code_input.setFixedHeight(46)
        self.code_input.returnPressed.connect(self.accept)
        self.code_input.setStyleSheet(f"""
            QLineEdit {{
                background: {panel};
                color: {text};
                border: 2px solid {"#2a4052" if dark else "#cfe2ed"};
                border-radius: 12px;
                padding: 0 14px;
                font-size: 15px;
                font-weight: 700;
            }}
            QLineEdit:focus {{
                border-color: {accent};
            }}
        """)
        layout.addWidget(self.code_input)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        cancel_btn = QPushButton(tr("cancel"))
        cancel_btn.clicked.connect(self.reject)
        redeem_btn = QPushButton(tr("redeem_action"))
        redeem_btn.clicked.connect(self.accept)
        for btn in (cancel_btn, redeem_btn):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(42)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {muted};
                border: none;
                border-radius: 12px;
                font-size: 14px;
                font-weight: 800;
            }}
            QPushButton:hover {{ color: {text}; }}
        """)
        redeem_btn.setStyleSheet(f"""
            QPushButton {{
                background: {accent};
                color: {"#05131f" if self.context == "hex" else "#3b2606"};
                border: none;
                border-radius: 12px;
                font-size: 15px;
                font-weight: 900;
                padding: 0 24px;
            }}
            QPushButton:hover {{
                background: {accent_2};
            }}
        """)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(redeem_btn)
        layout.addLayout(buttons)

        self.setLayout(layout)
        self.setStyleSheet(f"QDialog {{ background: {bg}; }}")

    def _setup_hex_ui(self) -> None:
        dark = _night_mode()
        bg = "#1b1f24" if dark else "#f4f6f8"
        panel = "#22272e" if dark else "#ffffff"
        border = "#33393f" if dark else "#e3e7ea"
        text = "#eef1f4" if dark else "#1c2530"
        muted = "#8b94a0" if dark else "#69727e"
        accent = "#1fb6ff"
        accent_bg = "rgba(31, 182, 255, 0.18)" if dark else "rgba(31, 182, 255, 0.1)"

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 24, 24, 22)
        layout.setSpacing(16)

        hero = QWidget()
        hero.setObjectName("hexHeroCard")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(16, 16, 16, 16)
        hero_layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        coin = QLabel()
        coin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        coin.setFixedSize(40, 40)
        coin_icon_path = os.path.join(_addon_path(), "system_files", "gamification_images", "Hexagon_world.webp")
        if os.path.exists(coin_icon_path):
            dpr = _device_pixel_ratio(self)
            target = max(1, round(26 * dpr))
            coin_pixmap = QPixmap(coin_icon_path).scaled(
                target,
                target,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            coin_pixmap.setDevicePixelRatio(dpr)
            coin.setPixmap(coin_pixmap)
        else:
            coin.setText("HC")
        coin.setStyleSheet(f"""
            QLabel {{
                background: {accent_bg};
                color: {accent};
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
            }}
        """)
        top_row.addWidget(coin)

        title = QLabel(tr("redeem_hex_coins"))
        title.setStyleSheet(f"color: {text}; font-size: 16px; font-weight: 600;")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(title, 1)
        hero_layout.addLayout(top_row)

        subtitle = QLabel(tr("redeem_hex_coins_desc"))
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(f"color: {muted}; font-size: 13px; font-weight: 400;")
        hero_layout.addWidget(subtitle)

        self._add_support_row(hero_layout, muted, accent, border, accent_bg)

        hero.setStyleSheet(f"""
            QWidget#hexHeroCard {{
                background: {panel};
                border: 1px solid {border};
                border-radius: 12px;
            }}
        """)
        layout.addWidget(hero)

        self._add_code_controls(layout, panel, text, muted, accent, "#ffffff", "#159be0", border=border)
        self.setLayout(layout)
        self.setStyleSheet(f"QDialog {{ background: {bg}; }}")

    def _setup_onigimon_ui(self) -> None:
        dark = _night_mode()
        bg = "#211318" if dark else "#f4f6f8"
        panel = "#2b1a20" if dark else "#ffffff"
        border = "#3f2c33" if dark else "#e3e7ea"
        text = "#fbeef2" if dark else "#1c2530"
        muted = "#c8a3ad" if dark else "#69727e"
        accent = "#f06aa8"
        accent_bg = "rgba(240, 106, 168, 0.18)" if dark else "rgba(240, 106, 168, 0.12)"

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 24, 24, 22)
        layout.setSpacing(16)

        hero = QWidget()
        hero.setObjectName("onigimonHeroCard")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(16, 16, 16, 16)
        hero_layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        mart = QLabel()
        mart.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mart.setFixedSize(40, 40)
        mart_icon_path = os.path.join(_addon_path(), "system_files", "gamification_images", "Mart.webp")
        if os.path.exists(mart_icon_path):
            dpr = _device_pixel_ratio(self)
            target = max(1, round(26 * dpr))
            mart_pixmap = QPixmap(mart_icon_path).scaled(
                target,
                target,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            mart_pixmap.setDevicePixelRatio(dpr)
            mart.setPixmap(mart_pixmap)
        else:
            mart.setText("ON")
        mart.setStyleSheet(f"""
            QLabel {{
                background: {accent_bg};
                color: {accent};
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
            }}
        """)
        top_row.addWidget(mart)

        title = QLabel(tr("redeem_onigimon_title"))
        title.setStyleSheet(f"color: {text}; font-size: 16px; font-weight: 600;")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(title, 1)
        hero_layout.addLayout(top_row)

        subtitle = QLabel(tr("redeem_onigimon_desc"))
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(f"color: {muted}; font-size: 13px; font-weight: 400;")
        hero_layout.addWidget(subtitle)

        self._add_support_row(hero_layout, muted, accent, border, accent_bg)

        hero.setStyleSheet(f"""
            QWidget#onigimonHeroCard {{
                background: {panel};
                border: 1px solid {border};
                border-radius: 12px;
            }}
        """)
        layout.addWidget(hero)

        self._add_code_controls(layout, panel, text, muted, accent, "#ffffff", "#d44e8c", border=border)
        self.setLayout(layout)
        self.setStyleSheet(f"QDialog {{ background: {bg}; }}")

    def _add_code_controls(
        self,
        layout: QVBoxLayout,
        panel: str,
        text: str,
        muted: str,
        accent: str,
        accent_text: str,
        hover: str,
        border: str = "rgba(127, 151, 164, 0.35)",
    ) -> None:
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText(tr("paste_code_short"))
        self.code_input.setClearButtonEnabled(True)
        self.code_input.setFixedHeight(40)
        self.code_input.returnPressed.connect(self.accept)
        self.code_input.setStyleSheet(f"""
            QLineEdit {{
                background: {panel};
                color: {text};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 0 12px;
                font-size: 14px;
                font-weight: 400;
            }}
            QLineEdit:focus {{
                border-color: {accent};
            }}
        """)
        layout.addWidget(self.code_input)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel_btn = QPushButton(tr("cancel"))
        cancel_btn.clicked.connect(self.reject)
        redeem_btn = QPushButton(tr("redeem_action"))
        redeem_btn.clicked.connect(self.accept)
        for btn in (cancel_btn, redeem_btn):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(34)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {muted};
                border: none;
                border-radius: 8px;
                font-size: 13px;
                font-weight: 500;
                padding: 0 12px;
            }}
            QPushButton:hover {{ color: {text}; }}
        """)
        redeem_btn.setStyleSheet(f"""
            QPushButton {{
                background: {accent};
                color: {accent_text};
                border: none;
                border-radius: 8px;
                font-size: 13px;
                font-weight: 600;
                padding: 0 16px;
            }}
            QPushButton:hover {{ background: {hover}; }}
        """)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(redeem_btn)
        layout.addLayout(buttons)

    def _add_support_row(
        self,
        layout: QVBoxLayout,
        muted: str,
        accent: str,
        border: str,
        hover_bg: str,
    ) -> None:
        support_text = QLabel(tr("support_onigiri_coins"))
        support_text.setWordWrap(True)
        support_text.setStyleSheet(f"color: {muted}; font-size: 12px; font-weight: 400;")
        layout.addWidget(support_text)

        buy_row = QHBoxLayout()
        buy_row.addStretch(1)
        buy_btn = QPushButton(tr("buy_coin_codes"))
        buy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        buy_btn.setFixedHeight(32)
        buy_btn.setMinimumWidth(220)
        buy_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(BUY_CODES_URL)))
        buy_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {accent};
                border: 1px solid {border};
                border-radius: 8px;
                font-size: 13px;
                font-weight: 500;
            }}
            QPushButton:hover {{ background: {hover_bg}; }}
        """)
        buy_row.addWidget(buy_btn)
        buy_row.addStretch(1)
        layout.addLayout(buy_row)

    def code(self) -> str:
        return self.code_input.text().strip()


def open_reward_redeem_dialog(parent=None, context: str = "reward") -> bool:
    dialog = RewardCodeDialog(parent, context)
    try:
        if not dialog.exec():
            return False
        code = dialog.code()
    finally:
        dialog.deleteLater()
    if not code:
        return False
    return redeem_reward_code(code, parent=parent, context=context)


def fetch_reward_code(
    code: str,
    context: str = "reward",
    *,
    profile: Optional[str] = None,
    request_id: Optional[str] = None,
    clear_request_id: bool = True,
) -> Dict[str, Any]:
    """Validate a reward code without touching Qt UI or local game state.

    Keeping the network-only portion separate lets WebView surfaces run it via
    Anki's background-operation API and report the result in their own inline
    UI.  Pass ``profile``, ``request_id``, and ``clear_request_id=False`` when
    calling from a background thread so ``mw.pm`` and ``safe_storage`` are only
    touched on the main thread.
    """
    try:
        payload = {
            "code": code,
            "client": "onigiri",
            "profile": profile if profile is not None else _profile_name(),
            "context": context,
            # Stable across retries of the same code, so a lost response can be
            # replayed by the server instead of burning the code.
            "request_id": (
                request_id if request_id is not None else redeem_net.request_id_for_code(code)
            ),
        }
        response = redeem_net.post_redeem(REWARD_API_URL, payload)
        data = response.json()
        if clear_request_id:
            redeem_net.clear_request_id(code)
    except requests.exceptions.ReadTimeout:
        return {"ok": False, "message": tr("err_reward_timeout")}
    except requests.exceptions.Timeout:
        return {"ok": False, "message": tr("err_reward_unreachable")}
    except requests.exceptions.ConnectionError:
        return {"ok": False, "message": tr("err_reward_connect")}
    except Exception as exc:
        return {"ok": False, "message": tr("err_redeem_code").format(exc)}

    if data.get("result") != "success":
        message = data.get("message") or tr("err_invalid_code")
        return {
            "ok": False,
            "message": tr("err_redemption_failed").format(message),
            "clear_request_id": True,
        }
    return {"ok": True, "data": data, "clear_request_id": True}


def redeem_reward_code(code: str, parent=None, context: str = "reward") -> bool:
    clean_code = str(code or "").strip()
    if not clean_code:
        showInfo(tr("err_invalid_code"))
        return False

    profile = _profile_name()
    request_id = redeem_net.request_id_for_code(clean_code)
    _start_redeem_progress()

    def _work() -> Dict[str, Any]:
        return fetch_reward_code(
            clean_code,
            context=context,
            profile=profile,
            request_id=request_id,
            clear_request_id=False,
        )

    def _done(future) -> None:
        try:
            mw.progress.finish()
        except Exception:
            pass
        try:
            result = future.result()
        except Exception as exc:
            showInfo(tr("err_redeem_code").format(exc))
            return

        if result.get("clear_request_id") or result.get("ok"):
            redeem_net.clear_request_id(clean_code)

        if not result.get("ok"):
            showInfo(str(result.get("message") or tr("err_invalid_code")))
            return

        data = result.get("data") or {}
        try:
            message = apply_reward(data)
        except Exception as exc:
            showInfo(tr("err_reward_not_applied").format(exc))
            return

        showInfo(message)
        _refresh_visible_surfaces(parent)

    try:
        mw.taskman.run_in_background(_work, _done)
        return True
    except Exception as exc:
        try:
            mw.progress.finish()
        except Exception:
            pass
        showInfo(tr("err_redeem_code").format(exc))
        return False


def apply_reward(data: Dict[str, Any]) -> str:
    reward_type = str(data.get("reward_type") or "").strip().lower().replace("-", "_").replace(" ", "_")
    # Older code endpoints sent ``coins`` without a type; newer variants may
    # send ``amount``.  Both are Taiyaki rewards in the legacy store flow.
    if not reward_type and ("coins" in data or "amount" in data):
        reward_type = "taiyaki_coins"

    if reward_type == "taiyaki_coins":
        amount = int(data.get("amount", data.get("coins", 0)) or 0)
        _add_taiyaki_coins(amount)
        return tr("reward_redeemed").format(amount=amount, item=tr("store_taiyaki_coins"))

    if reward_type == "hex_coins":
        amount = int(data.get("amount", data.get("coins", 0)) or 0)
        from . import hexagon_land

        state = hexagon_land.manager.load()
        state.hex_coins = int(state.hex_coins) + amount
        hexagon_land.manager.save(state)
        return tr("reward_redeemed").format(amount=amount, item=tr("hexland_hex_coins"))

    if reward_type == "onigimon_coins":
        amount = int(data.get("amount", data.get("coins", 0)) or 0)
        currency = str(data.get("currency") or "comet_shards").strip().lower()
        from .onigimon import manager

        state = manager.load()
        if currency in ("star_piece", "star_pieces", "stars"):
            state.star_pieces = int(state.star_pieces) + amount
            label = tr("onigimon_item_valuable_star_piece")
        else:
            state.comet_shards = int(state.comet_shards) + amount
            label = tr("onigimon_item_valuable_comet_shard")
        # Redeemed rewards go to disk right away - a queued write is fine for
        # per-review drift, not for something the user paid a code for.
        manager.save(immediate=True)
        return tr("reward_redeemed").format(amount=amount, item=label)

    if reward_type in {"onigimon_item", "onigimon_items"}:
        item_key = str(
            data.get("item_key") or data.get("item") or data.get("item_id")
            or data.get("key") or ""
        ).strip().lower().replace("-", "_").replace(" ", "_")
        amount = int(data.get("amount", 1) or 1)
        if not item_key:
            raise ValueError("Missing Onigimon item key.")
        from .onigimon import ITEMS, manager

        # Store payloads have used both item IDs and human-readable labels.
        # Accept either format so a valid paid code never silently fails to
        # reach the user's Onigimon backpack.
        if item_key not in ITEMS:
            labels = {
                str(item.get("label") or "").lower().replace("-", "_").replace(" ", "_"): key
                for key, item in ITEMS.items()
            }
            item_key = labels.get(item_key, item_key)
        if item_key not in ITEMS:
            raise ValueError(f"Unknown Onigimon item: {item_key}")
        state = manager.load()
        state.inventory[item_key] = int(state.inventory.get(item_key, 0) or 0) + amount
        manager.save(immediate=True)
        from .onigimon import _onigimon_item_label
        label = _onigimon_item_label(item_key)
        return tr("reward_redeemed").format(amount=amount, item=label)

    raise ValueError(f"Unknown reward type: {reward_type or 'blank'}")


def _add_taiyaki_coins(amount: int) -> None:
    amount = int(amount)
    if amount <= 0:
        return
    from ..core import safe_storage
    from .gamification import get_gamification_manager

    gamification = get_gamification_manager()
    # Flush any queued review save before reloading so redeemed coins are added
    # on top of the latest balance and persisted through the single atomic,
    # mirrored writer (updating .bak, snapshots, external mirror, and token).
    safe_storage.flush_pending(gamification._get_data_path())
    gamification.reload()
    current_coins = max(0, int(gamification.restaurant_data.taiyaki_coins or 0))
    gamification.update_restaurant_data(
        {"taiyaki_coins": current_coins + amount},
        immediate=True,
    )


def _refresh_visible_surfaces(parent: Optional[QObject] = None) -> None:
    try:
        if parent and hasattr(parent, "push_payload"):
            parent.push_payload()
        elif parent and hasattr(parent, "render_page"):
            parent.render_page()
    except Exception:
        pass
    try:
        if mw and getattr(mw, "deckBrowser", None):
            mw.deckBrowser.refresh()
    except Exception:
        pass
