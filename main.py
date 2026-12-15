"""Checla application entry point.

Contains the app configuration, reusable UI helpers, help content, tab views,
and the Flet application shell. Feature logic remains in the checks package.
"""

import asyncio
import json

import flet as ft

from checks import fx, network, prices, qr, scan

try:
    import flet_camera as fc
    import flet_permission_handler as fph
except ImportError:  # camera extras not installed: the scan button explains
    fc = fph = None

# ============================================================================
# 1. APP CONFIGURATION AND BRANDING
# ============================================================================
BRAND = "#0F8B8D"        # Checla teal
BRAND_DEEP = "#0B5F73"
# Mid-tone status colors that stay readable on both the light and dark theme.
STATUS = {"ok": "#2E9E5B", "warn": "#E0900B", "bad": "#D64545"}
ICONS = {"ok": ft.Icons.CHECK_CIRCLE, "warn": ft.Icons.WARNING_AMBER_ROUNDED, "bad": ft.Icons.GPP_BAD}
MUTED = ft.Colors.ON_SURFACE_VARIANT


# ============================================================================
# 2. REUSABLE UI COMPONENTS AND HELPERS
# ============================================================================
def muted(text: str, size: int = 12, **kw) -> ft.Text:
    return ft.Text(text, size=size, color=MUTED, **kw)


def say(ctrl: ft.Text, text: str = "") -> None:
    """Set a text line and hide it when empty, so blank lines leave no gap."""
    ctrl.value = text
    ctrl.visible = bool(text)


def head(title: str, sub: str) -> ft.Column:
    return ft.Column([ft.Text(title, size=18, weight=ft.FontWeight.BOLD), muted(sub)], spacing=2)


def tint(color: str, opacity: float) -> str:
    return ft.Colors.with_opacity(opacity, color)


def card(level: str, title: str, lines=(), trailing: ft.Control | None = None) -> ft.Container:
    """One result: status icon, bold title, small detail lines. Text wraps, never overlaps."""
    color = STATUS[level]
    body = [ft.Text(title, size=14, weight=ft.FontWeight.W_600, selectable=True)]
    body += [ft.Text(line, size=12, color=MUTED, selectable=True) for line in lines]
    row = [ft.Icon(ICONS[level], color=color, size=20), ft.Column(body, spacing=2, expand=True)]
    if trailing is not None:
        row.append(trailing)
    return ft.Container(
        ft.Row(row, spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
        padding=ft.Padding.all(10),
        border_radius=12,
        bgcolor=tint(color, 0.10),
        border=ft.Border.all(1, tint(color, 0.35)),
    )


def banner(level: str, text: str) -> ft.Container:
    """The big verdict at the top of a result."""
    return ft.Container(
        ft.Row(
            [ft.Icon(ICONS[level], color=ft.Colors.WHITE, size=24),
             ft.Text(text, size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, expand=True)],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        border_radius=14,
        bgcolor=STATUS[level],
    )


def panel(*controls: ft.Control) -> ft.Container:
    return ft.Container(
        ft.Column(list(controls), spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        padding=ft.Padding.all(12),
        border_radius=14,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
    )


def kv(key: str, value: str) -> ft.Column:
    return ft.Column([muted(key, 11), ft.Text(value, size=13, selectable=True)], spacing=0)


def btn(label: str, icon, filled: bool = True, **kw) -> ft.Control:
    cls = ft.FilledButton if filled else ft.OutlinedButton
    return cls(
        content=label,
        icon=icon,
        height=40,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            padding=ft.Padding.symmetric(horizontal=14),
            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600),
        ),
        **kw,
    )


def field(label: str | None = None, **kw) -> ft.TextField:
    return ft.TextField(
        label=label,
        dense=True,
        text_size=13,
        label_style=ft.TextStyle(size=12),
        border_radius=10,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        **kw,
    )


def dropdown(label: str, value: str, options: list[str], **kw) -> ft.Dropdown:
    return ft.Dropdown(
        label=label,
        value=value,
        options=[ft.dropdown.Option(o) for o in options],
        dense=True,
        text_size=13,
        label_style=ft.TextStyle(size=12),
        border_radius=10,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        **kw,
    )


def stack(spacing: int = 8) -> ft.Column:
    """A column whose children fill the width (cards, banners, panels)."""
    return ft.Column(spacing=spacing, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def tab_column(*controls: ft.Control) -> ft.Column:
    return ft.Column(
        list(controls),
        spacing=10,
        expand=True,
        scroll=ft.ScrollMode.AUTO,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


# ============================================================================
# 3. HELP CONTENT AND HELP DIALOG
# ============================================================================
LEGEND = [
    ("ok", "Green: nothing suspicious found."),
    ("warn", "Amber: take a second look before you trust it."),
    ("bad", "Red: don't log in or pay."),
]

HELP = {
    "Network": {
        "what": "Checks whether the Wi-Fi or mobile network you're on is tampering with connections "
                "to banks, payment apps and exchanges.",
        "how": [
            "Tap Check this network. It takes a few seconds.",
            "Red on a site means the site's ID didn't check out. Don't log in to it on this network.",
            "A \"couldn't connect\" site is blocked or down here, which is different from being tampered with.",
        ],
        "terms": [
            ("Certificate / Issuer", "A site's ID card, and the company that vouches for it (for example DigiCert). "
                                     "If the ID is fake or from an unknown issuer, something is in the middle."),
            ("Block page", "A filter on the network answering in place of the real site. Often your router, "
                           "ISP or a DNS filter. It's deliberate blocking, but still not the real site."),
            ("DNS", "The phone book that turns a name into an address. We compare your network's answer "
                    "with Cloudflare's. Different answers can be harmless (big sites use many servers) "
                    "or a redirect."),
        ],
    },
    "QR": {
        "what": "Looks inside a payment QR code or link before you pay or open it. Nothing is opened or paid.",
        "how": [
            "Tap Scan with camera, or paste the QR's text or link and tap Inspect.",
            "Check the merchant name and amount match what the shop told you.",
            "A valid payment QR is always amber on purpose: it can't prove the shop is honest.",
        ],
        "terms": [
            ("CRC check", "A built-in checksum. If it fails, the QR was altered or damaged. Don't pay."),
            ("Redirect chain", "Links that hop through other addresses. Long chains or a final address you "
                               "don't recognise are a warning sign."),
            ("Merchant", "Who the money goes to, as encoded in the QR. Compare it with the shop's real name."),
        ],
    },
    "Prices": {
        "what": "Compares one coin's price across several exchanges and measures how fast each answers. "
                "A far-off price can mean a bad data feed or a risky exchange.",
        "how": [
            "Pick an asset and the exchanges to compare, then tap Start. It refreshes every 5 seconds. Tap Stop to end.",
            "Each row shows how far that exchange is from the group's middle price.",
        ],
        "terms": [
            ("Median", "The middle price across exchanges. We compare each one against it."),
            ("Divergence", "How far an exchange is from the median. Over 0.3% is amber, over 1% is red."),
            ("Latency", "How many milliseconds the exchange takes to answer. The first sample is slower "
                        "because it includes connection setup."),
            ("Book spread", "The gap between the best buy and sell offer. A wide gap means a thin market."),
            ("USDT vs USD", "Some exchanges quote USDT and others USD, so gaps near 0.1% are normal."),
            ("Exchange chips", "Tap a name to include or skip it. Some exchanges are blocked in some countries; "
                              "skip those so they don't clutter the results. On the amber card, "
                              "Stop checking these skips every unreachable exchange at once. "
                              "Your choice is remembered."),
        ],
    },
    "FX": {
        "what": "Shows the true cost of sending money abroad, fees and exchange-rate markup together, "
                "compared with the mid-market rate.",
        "how": [
            "Pick the currencies and tap Get rate.",
            "For each provider, type what their app shows: what you pay (including every fee) and what "
            "the person receives. Tap Add quote.",
            "Add several providers to rank them cheapest first.",
        ],
        "terms": [
            ("Reference rate", "The mid-market rate: the fair rate banks trade at. It's a daily rate, "
                               "so results can be off by a few tenths of a percent."),
            ("Total cost %", "How much of your money is lost compared with the reference rate."),
            ("Markup", "The extra the provider adds to the exchange rate. It's a hidden fee."),
            ("Implied fee", "The fee hiding in the gap between what you pay and what the rate would give."),
        ],
    },
}


def help_dialog(page: ft.Page, tab: str) -> ft.AlertDialog:
    h = HELP[tab]
    items: list[ft.Control] = [ft.Text(h["what"], size=13)]

    items.append(ft.Text("How to use it", size=14, weight=ft.FontWeight.BOLD))
    for i, step in enumerate(h["how"], 1):
        items.append(
            ft.Row(
                [ft.Text(f"{i}.", size=13, color=BRAND, weight=ft.FontWeight.BOLD),
                 ft.Text(step, size=13, expand=True)],
                vertical_alignment=ft.CrossAxisAlignment.START,
                spacing=6,
            )
        )

    items.append(ft.Text("What the colors mean", size=14, weight=ft.FontWeight.BOLD))
    for level, text in LEGEND:
        items.append(
            ft.Row([ft.Icon(ICONS[level], color=STATUS[level], size=18), ft.Text(text, size=13, expand=True)],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)
        )

    items.append(ft.Text("Words you'll see", size=14, weight=ft.FontWeight.BOLD))
    for term, meaning in h["terms"]:
        items.append(ft.Column([ft.Text(term, size=13, weight=ft.FontWeight.W_600), muted(meaning, 12)], spacing=1))

    items.append(ft.Divider(height=1))
    items.append(muted("Checla has no account and no server of its own. Its checks run on your phone, "
                       "and it never opens links or moves money. It's a second opinion, not a guarantee.", 11))

    return ft.AlertDialog(
        title=ft.Text(f"Help: {tab}", size=17, weight=ft.FontWeight.BOLD),
        content=ft.Container(ft.Column(items, spacing=8, scroll=ft.ScrollMode.AUTO, tight=True), width=330),
        actions=[ft.TextButton("Got it", on_click=lambda e: page.pop_dialog())],
        content_padding=ft.Padding(20, 8, 20, 0),
        shape=ft.RoundedRectangleBorder(radius=16),
    )


# ============================================================================
# 4. TAB VIEWS
# ============================================================================
# ---- Network tab ----------------------------------------------------------
def network_tab(page: ft.Page) -> ft.Control:
    result = stack()
    progress = ft.ProgressRing(visible=False, width=18, height=18, stroke_width=2.5)
    button = btn("Check this network", ft.Icons.WIFI_FIND, expand=True)

    async def run(e):
        button.disabled = True
        progress.visible = True
        result.controls.clear()
        result.controls.append(muted("Checking six sites, this takes a few seconds..."))
        page.update()

        results = await asyncio.to_thread(network.run_all)
        level, msg = network.overall_verdict(results)

        result.controls.clear()
        result.controls.append(banner(level, msg))
        notes = network.summary_notes(results)
        if notes:
            result.controls.append(muted(" ".join(notes), 12, italic=True))
        for r in results:
            lines = ([f"Issuer: {r.issuer}"] if r.tls_ok else []) + r.notes
            result.controls.append(card(r.level, r.domain, lines or ["No issues found"]))
        button.disabled = False
        progress.visible = False
        page.update()

    button.on_click = run
    return tab_column(
        head("Network check", "Is this Wi-Fi safe for banking and payments?"),
        ft.Row([button, progress], spacing=10),
        result,
    )


# ---- QR inspection and camera scanning ----------------------------------
def qr_tab(page: ft.Page) -> ft.Control:
    text_in = field("Paste QR text or link", multiline=True, min_lines=2, max_lines=4)
    out = stack()
    progress = ft.ProgressRing(visible=False, width=18, height=18, stroke_width=2.5)
    scan_note = muted("", 12, visible=False)
    inspect_btn = btn("Inspect", ft.Icons.QR_CODE_2, expand=True)
    scan_btn = btn("Scan with camera", ft.Icons.CAMERA_ALT, filled=False, expand=True)

    async def run(e):
        if not (text_in.value or "").strip():
            return
        inspect_btn.disabled = True
        progress.visible = True
        out.controls.clear()
        page.update()

        r = await asyncio.to_thread(qr.analyze, text_in.value)

        title = {"ok": "Looks fine", "warn": "Check before you pay", "bad": "Do not pay"}[r.level]
        out.controls.append(banner(r.level, title))
        if r.fields:
            out.controls.append(panel(*[kv(k, str(v)) for k, v in r.fields.items()]))
        if len(r.hops) > 1:
            out.controls.append(
                panel(
                    ft.Text("Redirect chain", size=13, weight=ft.FontWeight.W_600),
                    *[muted(f"{i + 1}. {h}", 12, selectable=True) for i, h in enumerate(r.hops)],
                )
            )
        for f in r.findings:
            out.controls.append(card(f.level, f.text))
        inspect_btn.disabled = False
        progress.visible = False
        page.update()

    inspect_btn.on_click = run

    # ---- full-screen camera scanner (Android, iOS, or the browser build) ----
    scan_state = {"gen": 0, "active": False, "layer": None}
    perms = fph.PermissionHandler() if fph else None
    if perms:
        page.services.append(perms)

    def camera_supported() -> bool:
        on_phone = page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)
        return fc is not None and scan.available() and (page.web or on_phone)

    def set_chrome(visible: bool) -> None:
        """The scanner takes the whole screen: hide the header and tab bar while it's open."""
        if page.appbar is not None:
            page.appbar.visible = visible
        if page.navigation_bar is not None:
            page.navigation_bar.visible = visible

    def close_camera() -> None:
        set_chrome(True)
        scan_state["active"] = False
        layer = scan_state["layer"]
        if layer is not None and layer in page.overlay:
            page.overlay.remove(layer)
        scan_state["layer"] = None

    def stop_scan() -> None:
        scan_state["gen"] += 1
        close_camera()

    def build_scanner(cam: ft.Control, status: ft.Text) -> ft.Container:
        def on_cancel(e):
            stop_scan()
            say(scan_note, "")
            page.update()

        frame = ft.Container(
            width=240,
            height=240,
            border=ft.Border.all(3, ft.Colors.WHITE),
            border_radius=24,
        )
        top = ft.Container(
            ft.SafeArea(
                ft.Row(
                    [ft.IconButton(ft.Icons.CLOSE, icon_color=ft.Colors.WHITE, on_click=on_cancel, tooltip="Close"),
                     ft.Text("Scan a QR code", size=16, weight=ft.FontWeight.W_600, color=ft.Colors.WHITE)],
                    spacing=4,
                ),
            ),
            bgcolor=tint("#000000", 0.45),
            padding=ft.Padding.symmetric(horizontal=6, vertical=4),
        )
        bottom = ft.Container(
            ft.SafeArea(
                ft.Column(
                    [status,
                     ft.FilledButton(content="Cancel", icon=ft.Icons.CLOSE, on_click=on_cancel,
                                     style=ft.ButtonStyle(bgcolor=tint("#FFFFFF", 0.2), color=ft.Colors.WHITE,
                                                          shape=ft.RoundedRectangleBorder(radius=10)))],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=10,
                ),
            ),
            bgcolor=tint("#000000", 0.45),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            alignment=ft.Alignment(0, 0),
        )
        return ft.Container(
            ft.Stack(
                [
                    ft.Container(cam, expand=True, alignment=ft.Alignment(0, 0)),
                    ft.Column([top, ft.Container(frame, expand=True, alignment=ft.Alignment(0, 0)), bottom],
                              spacing=0, expand=True),
                ],
                expand=True,
            ),
            expand=True,
            bgcolor=ft.Colors.BLACK,
        )

    async def on_scan(e):
        if scan_state["active"]:
            return
        if not camera_supported():
            say(scan_note, (
                "Camera scanning works on Android, iOS, or in the browser "
                "(flet run --web). On desktop, paste the QR text instead."
            ))
            page.update()
            return
        if not page.web and perms:
            status = await perms.request(fph.Permission.CAMERA)
            if status != fph.PermissionStatus.GRANTED:
                say(scan_note, "Camera permission denied. Enable it in system settings.")
                page.update()
                return

        scan_state["gen"] += 1
        gen = scan_state["gen"]
        scan_state["active"] = True
        say(scan_note, "")
        out.controls.clear()

        cam = fc.Camera(expand=True, preview_enabled=True)
        status_text = ft.Text("Starting camera...", size=13, color=ft.Colors.WHITE, text_align=ft.TextAlign.CENTER)
        layer = build_scanner(cam, status_text)
        scan_state["layer"] = layer
        set_chrome(False)
        page.overlay.append(layer)
        page.update()

        found = None
        try:
            cams = await cam.get_available_cameras()
            if not cams:
                raise RuntimeError("no camera found")
            back = next((c for c in cams if c.lens_direction == fc.CameraLensDirection.BACK), cams[0])
            await cam.initialize(
                description=back,
                resolution_preset=fc.ResolutionPreset.MEDIUM,
                enable_audio=False,
                image_format_group=fc.ImageFormatGroup.JPEG,
            )
            status_text.value = "Fit the QR code in the frame. Nothing is opened or paid."
            page.update()
            while scan_state["active"] and scan_state["gen"] == gen:
                data = await cam.take_picture()
                found = await asyncio.to_thread(scan.decode_qr, data)
                if found:
                    break
                await asyncio.sleep(0.3)
        except Exception as ex:
            if scan_state["gen"] == gen and scan_state["active"]:
                say(scan_note, f"Camera error: {ex}")

        if scan_state["gen"] != gen:  # closed or replaced while we were working
            return
        close_camera()
        if found:
            say(scan_note, "QR code read. Nothing was opened or paid.")
            text_in.value = found
            page.update()
            await run(None)
        else:
            page.update()

    scan_btn.on_click = on_scan
    col = tab_column(
        head("QR payment inspector", "Look inside a payment QR before you pay."),
        text_in,
        ft.Row([inspect_btn, scan_btn, progress], spacing=8),
        scan_note,
        out,
    )
    col.data = stop_scan
    return col


# ---- Exchange price and latency monitor ----------------------------------
def prices_tab(page: ft.Page, prefs: ft.SharedPreferences) -> ft.Control:
    monitor = prices.Monitor()
    state = {"gen": 0, "running": False, "chosen": list(prices.DEFAULT_EXCHANGES)}

    asset = dropdown("Asset", prices.ASSETS[0], prices.ASSETS, width=120)
    toggle = btn("Start", ft.Icons.PLAY_ARROW, expand=True)
    result = stack()
    result.controls.append(muted("Press Start to poll the exchanges every 5 seconds."))
    footnote = muted(
        "Some exchanges quote USDT and others USD, so ~0.1% gaps can be normal. "
        "The first latency sample includes connection setup.",
        11,
        italic=True,
    )

    # ---- exchange picker: some exchanges are blocked in some countries ----
    chips: dict[str, ft.Chip] = {}

    async def on_chip(e) -> None:
        name = e.control.data
        if e.control.selected and name not in state["chosen"]:
            state["chosen"].append(name)
        elif not e.control.selected and name in state["chosen"]:
            state["chosen"].remove(name)
        try:
            await prefs.set("exchanges", json.dumps(state["chosen"]))
        except Exception:
            pass

    for name in prices.EXCHANGES:
        chips[name] = ft.Chip(
            label=ft.Text(name, size=12),
            selected=name in state["chosen"],
            show_checkmark=True,
            data=name,
            on_select=on_chip,
        )
    picker = ft.Row(list(chips.values()), wrap=True, spacing=6, run_spacing=0)

    async def hide(names: list[str]) -> None:
        """One tap: untick the exchanges that couldn't be reached on this network."""
        for n in names:
            if n in state["chosen"]:
                state["chosen"].remove(n)
            chips[n].selected = False
        try:
            await prefs.set("exchanges", json.dumps(state["chosen"]))
        except Exception:
            pass
        result.controls[:] = [c for c in result.controls
                              if not (isinstance(c, ft.Row) and c.controls and isinstance(c.controls[0], ft.TextButton))]
        # drop the unreachable card too (it is the last card left holding those names)
        result.controls[:] = [c for c in result.controls if not _is_down_card(c)]
        page.update()

    def _is_down_card(c: ft.Control) -> bool:
        try:
            return "unreachable" in c.content.controls[1].controls[0].value
        except Exception:
            return False

    async def restore_choice() -> None:
        try:
            saved = json.loads(await prefs.get("exchanges") or "null")
        except Exception:
            return
        if isinstance(saved, list):
            state["chosen"] = [n for n in saved if n in prices.EXCHANGES]
            for n, c in chips.items():
                c.selected = n in state["chosen"]
            page.update()

    page.run_task(restore_choice)

    def render(snap: prices.Snapshot) -> None:
        result.controls.clear()
        result.controls.append(banner(snap.level, snap.message))
        extra = f"Median: {snap.median:,.2f}" if snap.median else ""
        # unreachable exchanges get their own card below, so skip that note here
        notes = [n for n in snap.notes if not n.startswith("Unreachable:")]
        if notes:
            extra += ("   " if extra else "") + " ".join(notes)
        if extra:
            result.controls.append(muted(extra, 12))
        for q in snap.quotes:
            if q.ok:
                title = f"{q.exchange}   {q.mid:,.2f} {q.quote_ccy}"
                lines = [
                    f"{q.latency_ms:.0f} ms (avg {q.avg_latency_ms:.0f})",
                    f"{q.divergence_pct:+.3f}% vs median, book spread {q.book_spread_pct:.3f}%",
                ]
                result.controls.append(card(q.level, title, lines))
        down = [q for q in snap.quotes if not q.ok]
        if down:
            by_reason: dict[str, list[str]] = {}
            for q in down:  # same reason for several exchanges is shown once
                by_reason.setdefault(q.error, []).append(q.exchange)
            lines = [f"{', '.join(names)}: {reason}" for reason, names in by_reason.items()]
            lines.append(
                "If this only happens on this network, it may be blocking them."
            )
            result.controls.append(card("warn", f"{len(down)} exchange(s) unreachable", lines))
            result.controls.append(
                ft.Row([ft.TextButton("Stop checking these", icon=ft.Icons.VISIBILITY_OFF,
                                      on_click=lambda e, names=[q.exchange for q in down]: hide(names))])
            )

    async def loop(gen: int) -> None:
        while state["running"] and state["gen"] == gen:
            snap = await asyncio.to_thread(monitor.poll, asset.value, list(state["chosen"]))
            if not (state["running"] and state["gen"] == gen):
                break
            render(snap)
            page.update()
            await asyncio.sleep(5)

    async def on_toggle(e):
        if not state["running"] and len(state["chosen"]) < 2:
            result.controls.clear()
            result.controls.append(card("warn", "Pick at least 2 exchanges", ["Tap the names above to choose."]))
            page.update()
            return
        if state["running"]:
            state["running"] = False
            toggle.content, toggle.icon = "Start", ft.Icons.PLAY_ARROW
            page.update()
            return
        state["running"] = True
        state["gen"] += 1
        toggle.content, toggle.icon = "Stop", ft.Icons.STOP
        result.controls.clear()
        result.controls.append(muted("Polling..."))
        page.update()
        page.run_task(loop, state["gen"])

    toggle.on_click = on_toggle
    return tab_column(
        head("Price & latency monitor", "Spot a bad price feed or a slow exchange."),
        ft.Row([asset, toggle], spacing=10),
        muted("Exchanges to compare", 11),
        picker,
        result,
        footnote,
    )


# ---- Remittance / foreign-exchange comparison ----------------------------
def fx_tab(page: ft.Page) -> ft.Control:
    state = {"mid": None, "quotes": []}

    src = dropdown("Send", "USD", fx.CURRENCIES, expand=True)
    dst = dropdown("Receive", "PHP", fx.CURRENCIES, expand=True)
    swap_btn = ft.IconButton(ft.Icons.SWAP_HORIZ, tooltip="Swap currencies", icon_size=22)
    rate_btn = btn("Get rate", ft.Icons.REFRESH, filled=False)
    progress = ft.ProgressRing(visible=False, width=18, height=18, stroke_width=2.5)
    ref_text = muted("", 12, visible=False)
    attribution = ft.Text(
        spans=[ft.TextSpan("Rates By Exchange Rate API", url="https://www.exchangerate-api.com")],
        size=11,
        visible=False,
    )

    name_f = field("Provider (e.g. GCash, Wise)")
    pays_f = field(keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    gets_f = field(keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    rate_f = field("Rate shown by provider (optional)", keyboard_type=ft.KeyboardType.NUMBER)
    add_btn = btn("Add quote", ft.Icons.ADD)
    clear_btn = ft.TextButton("Clear all")
    msg = ft.Text("", size=12, color=STATUS["bad"], visible=False)
    verdict = stack()

    def relabel() -> None:
        pays_f.label = f"You pay ({src.value})"
        gets_f.label = f"They get ({dst.value})"

    relabel()

    def render() -> None:
        verdict.controls.clear()
        mid = state["mid"]
        if not (mid and state["quotes"]):
            return
        ranked = fx.rank(state["quotes"], mid.rate)
        best = ranked[0]
        verdict.controls.append(
            banner(best.level, f"Cheapest: {best.quote.name}, {best.cost_pct:.2f}% total cost")
        )
        for r in ranked:
            q = r.quote
            lines = [
                f"Pay {q.pays:,.2f} {mid.base}, they get {q.gets:,.2f} {mid.quote} "
                f"(effective rate {r.effective_rate:,.4f})",
                f"Reference would give {r.ideal_gets:,.2f}: you lose {r.lost_target:,.2f} {mid.quote} "
                f"(about {r.lost_source:,.2f} {mid.base})",
            ]
            if r.markup_pct is not None:
                lines.append(f"Rate markup {r.markup_pct:.2f}%, implied fee {r.implied_fee:,.2f} {mid.base}")
            lines += r.notes
            verdict.controls.append(
                card(
                    r.level,
                    f"{q.name}   {r.cost_pct:.2f}%",
                    lines,
                    trailing=ft.IconButton(
                        ft.Icons.DELETE_OUTLINE, tooltip="Remove", icon_size=18,
                        on_click=lambda e, q=q: remove(q),
                    ),
                )
            )

    def remove(q: fx.Quote) -> None:
        state["quotes"].remove(q)
        render()
        page.update()

    def on_pair_change(e) -> None:
        # quotes are in the old currencies, so they no longer apply
        state["mid"] = None
        state["quotes"].clear()
        relabel()
        say(ref_text)
        say(msg)
        attribution.visible = False
        verdict.controls.clear()
        page.update()

    def on_swap(e) -> None:
        src.value, dst.value = dst.value, src.value
        on_pair_change(e)

    src.on_select = on_pair_change
    dst.on_select = on_pair_change
    swap_btn.on_click = on_swap

    async def get_rate(e=None) -> bool:
        progress.visible = True
        say(msg)
        page.update()
        try:
            mid = await asyncio.to_thread(fx.fetch_mid, src.value, dst.value)
        except fx.RateError as ex:
            say(msg, str(ex))
            progress.visible = False
            page.update()
            return False
        state["mid"] = mid
        say(
            ref_text,
            f"Reference: 1 {mid.base} = {mid.rate:,.4f} {mid.quote} ({mid.source}, {mid.date}). "
            "Daily rate, not live, so costs can be off by a few tenths of a percent.",
        )
        attribution.visible = mid.source == "ExchangeRate-API"
        progress.visible = False
        render()
        page.update()
        return True

    def num(s: str | None) -> float:
        return float((s or "").replace(",", "").strip())

    async def on_add(e) -> None:
        say(msg)
        try:
            pays, gets = num(pays_f.value), num(gets_f.value)
            rate = num(rate_f.value) if (rate_f.value or "").strip() else None
        except ValueError:
            say(msg, "Enter numbers for the amounts (and the rate, if you fill it in).")
            page.update()
            return
        if pays <= 0 or gets <= 0 or (rate is not None and rate <= 0):
            say(msg, "Amounts and rate must be greater than zero.")
            page.update()
            return
        if state["mid"] is None and not await get_rate():
            return
        name = (name_f.value or "").strip() or f"Provider {len(state['quotes']) + 1}"
        state["quotes"].append(fx.Quote(name, pays, gets, rate))
        # keep the pay amount: you usually compare providers for the same send amount
        name_f.value = gets_f.value = rate_f.value = ""
        render()
        page.update()

    def on_clear(e) -> None:
        state["quotes"].clear()
        render()
        page.update()

    rate_btn.on_click = get_rate
    add_btn.on_click = on_add
    clear_btn.on_click = on_clear

    return tab_column(
        head("Remittance true cost", "What does sending money really cost?"),
        ft.Row([src, swap_btn, dst], spacing=4),
        ft.Row([rate_btn, progress], spacing=10),
        ref_text,
        attribution,
        panel(
            ft.Text("Add a provider's quote", size=13, weight=ft.FontWeight.W_600),
            muted("Type what the provider's app shows. \"You pay\" must include all fees.", 11),
            name_f,
            ft.Row([pays_f, gets_f], spacing=8),
            rate_f,
            ft.Row([add_btn, clear_btn], spacing=8),
        ),
        msg,
        verdict,
    )


# ============================================================================
# 5. BRANDING, SPLASH SCREEN, AND APP SHELL
# ============================================================================
def brand_mark() -> ft.Control:
    """Shield logo + 'Che|cla' wordmark. 'cla' is the family mark shared with docla."""
    logo = ft.Container(
        ft.Icon(ft.Icons.VERIFIED_USER, color=ft.Colors.WHITE, size=20),
        width=32,
        height=32,
        alignment=ft.Alignment(0, 0),
        border_radius=10,
        gradient=ft.LinearGradient(
            begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1), colors=[BRAND, BRAND_DEEP]
        ),
    )
    word = ft.Text(
        spans=[ft.TextSpan("Che", ft.TextStyle(weight=ft.FontWeight.W_800)),
               ft.TextSpan("cla", ft.TextStyle(weight=ft.FontWeight.W_800, color=BRAND))],
        size=20,
    )
    return ft.Row([logo, word], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)


TAGLINE = "Check before you trust"
SPLASH_BG = "#0B5F73"  # same as [tool.flet.splash] color in pyproject.toml


def splash_layer(on_skip) -> tuple[ft.Container, dict]:
    """Opening animation: shield, wordmark, then the tagline. Returns the layer and its parts."""
    shield = ft.Container(
        ft.Icon(ft.Icons.VERIFIED_USER, color=ft.Colors.WHITE, size=120),
        scale=0.88,
        animate_scale=ft.Animation(550, ft.AnimationCurve.EASE_OUT_BACK),
    )
    word = ft.Container(
        ft.Text(
            spans=[ft.TextSpan("Che", ft.TextStyle(weight=ft.FontWeight.W_800, color=ft.Colors.WHITE)),
                   ft.TextSpan("cla", ft.TextStyle(weight=ft.FontWeight.W_800, color="#7FE0DD"))],
            size=36,
        ),
        opacity=0,
        offset=ft.Offset(0, 0.25),
        animate_opacity=ft.Animation(450, ft.AnimationCurve.EASE_OUT),
        animate_offset=ft.Animation(450, ft.AnimationCurve.EASE_OUT),
    )
    tag = ft.Container(
        ft.Text(TAGLINE, size=15, color=ft.Colors.with_opacity(0.85, ft.Colors.WHITE),
                text_align=ft.TextAlign.CENTER),
        opacity=0,
        animate_opacity=ft.Animation(500, ft.AnimationCurve.EASE_OUT),
    )
    layer = ft.Container(
        ft.Column([shield, word, tag], alignment=ft.MainAxisAlignment.CENTER,
                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
        expand=True,
        bgcolor=SPLASH_BG,
        alignment=ft.Alignment(0, 0),
        opacity=1,
        animate_opacity=ft.Animation(350, ft.AnimationCurve.EASE_IN),
        on_click=on_skip,  # tap to skip
    )
    return layer, {"shield": shield, "word": word, "tag": tag}


# ---- Main application setup ----------------------------------------------
def main(page: ft.Page):
    page.title = "Checla"
    page.padding = 0
    page.theme = ft.Theme(color_scheme_seed=BRAND, visual_density=ft.VisualDensity.COMPACT)
    page.dark_theme = ft.Theme(color_scheme_seed=BRAND, visual_density=ft.VisualDensity.COMPACT)
    page.theme_mode = ft.ThemeMode.SYSTEM

    prefs = ft.SharedPreferences()
    page.services.append(prefs)

    tabs = [
        ("Network", ft.Icons.WIFI, network_tab(page)),
        ("QR", ft.Icons.QR_CODE_SCANNER, qr_tab(page)),
        ("Prices", ft.Icons.SHOW_CHART, prices_tab(page, prefs)),
        ("FX", ft.Icons.CURRENCY_EXCHANGE, fx_tab(page)),
    ]
    current = {"i": 0}
    body = ft.Container(tabs[0][2], expand=True, padding=ft.Padding.symmetric(horizontal=14, vertical=8))

    # ---- night mode (remembered between launches when storage is available) ----
    def is_dark() -> bool:
        if page.theme_mode == ft.ThemeMode.DARK:
            return True
        if page.theme_mode == ft.ThemeMode.LIGHT:
            return False
        return page.platform_brightness == ft.Brightness.DARK

    theme_btn = ft.IconButton(tooltip="Night mode")

    def sync_theme_icon() -> None:
        theme_btn.icon = ft.Icons.LIGHT_MODE if is_dark() else ft.Icons.DARK_MODE
        theme_btn.tooltip = "Switch to day mode" if is_dark() else "Switch to night mode"

    async def on_theme(e):
        page.theme_mode = ft.ThemeMode.LIGHT if is_dark() else ft.ThemeMode.DARK
        sync_theme_icon()
        page.update()
        try:
            await prefs.set("theme", "dark" if page.theme_mode == ft.ThemeMode.DARK else "light")
        except Exception:
            pass

    theme_btn.on_click = on_theme
    sync_theme_icon()

    def on_help(e):
        page.show_dialog(help_dialog(page, tabs[current["i"]][0]))

    page.appbar = ft.AppBar(
        title=brand_mark(),
        center_title=False,
        toolbar_height=56,
        bgcolor=ft.Colors.SURFACE,
        actions=[
            ft.IconButton(ft.Icons.HELP_OUTLINE, tooltip="Help for this screen", on_click=on_help),
            theme_btn,
            ft.Container(width=4),
        ],
    )

    def on_nav(e):
        leaving = body.content
        if callable(getattr(leaving, "data", None)):
            leaving.data()  # e.g. release the camera when leaving the QR tab
        current["i"] = e.control.selected_index
        body.content = tabs[current["i"]][2]
        page.update()

    page.navigation_bar = ft.NavigationBar(
        destinations=[ft.NavigationBarDestination(icon=i, label=l) for l, i, _ in tabs],
        on_change=on_nav,
        height=64,
        label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
    )
    # SafeArea keeps content clear of system bars. Don't pass bottom=False: in
    # Flet 1.1.4 it turns the whole body into a gray error box.
    # Opening animation. The header and tab bar stay hidden until it finishes.
    skipped = {"v": False}

    def finish_splash() -> None:
        if layer in page.overlay:
            page.overlay.remove(layer)
        page.appbar.visible = True
        page.navigation_bar.visible = True
        page.update()

    async def skip(e=None) -> None:
        skipped["v"] = True

    layer, parts = splash_layer(skip)
    page.appbar.visible = False
    page.navigation_bar.visible = False
    page.overlay.append(layer)
    page.add(ft.SafeArea(body, expand=True))

    async def play_splash() -> None:
        async def wait(seconds: float) -> None:
            for _ in range(int(seconds * 20)):  # check for a tap every 50 ms
                if skipped["v"]:
                    return
                await asyncio.sleep(0.05)

        await wait(0.15)
        parts["shield"].scale = 1.0
        page.update()
        await wait(0.45)
        parts["word"].opacity, parts["word"].offset = 1, ft.Offset(0, 0)
        page.update()
        await wait(0.5)
        parts["tag"].opacity = 1
        page.update()
        await wait(1.3)
        layer.opacity = 0  # fade out
        page.update()
        await asyncio.sleep(0.4)
        finish_splash()

    page.run_task(play_splash)

    async def restore_theme():
        try:
            saved = await prefs.get("theme")
        except Exception:
            return
        if saved in ("dark", "light"):
            page.theme_mode = ft.ThemeMode.DARK if saved == "dark" else ft.ThemeMode.LIGHT
            sync_theme_icon()
            page.update()

    page.run_task(restore_theme)


if __name__ == "__main__":
    ft.run(main)