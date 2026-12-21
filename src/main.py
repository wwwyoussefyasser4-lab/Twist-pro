# -*- coding: utf-8 -*-
"""
Twist Pro — تطبيق أندرويد مبني على منطق TWS_V9s.py
الواجهة: Flet  •  المنطق: core.py (TwistClient الأصلي بدون تعديل)
"""
import threading
import time
import datetime as _dt

import flet as ft

import core
from core import PACKAGES, TwistClient, egypt_now, format_elapsed_arabic, strip_html
from lib.device_guard import is_android_emulator
from lib.update_policy import fetch_update_policy, requires_update

APP_VERSION = "2.2.0"
UPDATE_CHANNELS = ("https://t.me/TEAM_J_O_E", "https://t.me/C_8_G_8")

# ============ الألوان ============
W = lambda a: ft.Colors.with_opacity(a, "white")
BG = "#07070F"
BG_GRAD = ["#0D0A24", "#090914", "#061420"]
CARD = W(0.07)
CARD2 = W(0.11)
BORDER = W(0.13)
DLG = "#1C1C26"
ACCENT = "#0A84FF"
ACCENT2 = "#64D2FF"
PURPLE = "#BF5AF2"
GOLD = "#FFD60A"
DANGER = "#FF453A"
OK = "#30D158"
MUTED = W(0.58)
TXT = "#FFFFFF"
R = 22


def card(content, padding=16, color=CARD, gradient=None, expand=False):
    return ft.Container(
        content=content, padding=padding, bgcolor=None if gradient else color, gradient=gradient,
        border_radius=R, border=ft.border.all(0.8, BORDER), expand=expand,
    )


def title(t, size=16):
    return ft.Text(t, size=size, weight=ft.FontWeight.BOLD, color=TXT)


def muted(t, size=13):
    return ft.Text(t, size=size, color=MUTED)


class TwistApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.emulator_blocked = is_android_emulator()
        self.update_checking = not self.emulator_blocked
        self.force_update = False
        self.update_policy = {}
        self.op_lock = threading.Lock()
        self.tab = 0
        self._busy_dlg = None
        self._busy_txt = None
        self.bulk_sel = {}
        # تسجيل الدخول أصبح صفحة مستقلة بدل AlertDialog حتى لا تضيع الحالة
        # عند الرجوع من تطبيق الرسائل أو شاشة الإشعارات لإحضار كود OTP.
        self.login_active = False
        self.login_existing = None
        self.login_dev = None
        self.login_otp_sent = False
        self.login_phone = ""
        self.login_phone_field = None
        self.login_code_field = None

        page.title = "Twist Pro"
        page.rtl = True
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = BG
        page.spacing = 0
        page.padding = 0
        page.fonts = {"Cairo": "fonts/Cairo.ttf"}
        th = ft.Theme(
            font_family="Cairo", color_scheme_seed=ACCENT,
            page_transitions=ft.PageTransitionsTheme(android=ft.PageTransitionTheme.CUPERTINO),
            filled_button_theme=ft.FilledButtonTheme(shape=ft.RoundedRectangleBorder(radius=16), bgcolor=ACCENT, foreground_color="white"),
            outlined_button_theme=ft.OutlinedButtonTheme(shape=ft.RoundedRectangleBorder(radius=14), border_side=ft.BorderSide(0.8, BORDER), bgcolor=CARD, foreground_color=TXT),
            text_button_theme=ft.TextButtonTheme(shape=ft.RoundedRectangleBorder(radius=12), foreground_color=ACCENT2),
        )
        page.theme = th
        page.dark_theme = th
        try:
            page.window.width = 410
            page.window.height = 860
        except Exception:
            pass

        self.body = ft.Container(expand=True, padding=ft.padding.only(left=16, right=16, top=8))
        self.NAV_ITEMS = [
            (ft.Icons.HOME_ROUNDED, "الرئيسية"),
            (ft.Icons.PEOPLE_ALT_ROUNDED, "حساباتي"),
            (ft.Icons.AUTO_AWESOME_ROUNDED, "الذكي"),
            (ft.Icons.INSIGHTS_ROUNDED, "إحصائيات"),
            (ft.Icons.SETTINGS_ROUNDED, "المزيد"),
        ]
        self.nav = ft.Container(
            bgcolor=W(0.09), border=ft.border.all(0.8, W(0.14)), border_radius=30,
            padding=ft.padding.symmetric(6, 6), margin=ft.margin.only(left=12, right=12, bottom=10, top=4),
        )
        self._build_nav()
        app_root = ft.Container(
            expand=True,
            gradient=ft.LinearGradient(begin=ft.alignment.top_left, end=ft.alignment.bottom_right, colors=BG_GRAD),
            content=ft.SafeArea(ft.Column([self.body, self.nav], spacing=0, expand=True), expand=True),
        )
        self._splash_done = threading.Event()
        self._splash_logo = ft.Container(
            content=ft.Image(src="icon.png", width=218, height=218, fit=ft.ImageFit.CONTAIN),
            width=238, height=238, padding=8, border_radius=34,
            bgcolor=ft.Colors.with_opacity(0.08, "white"), border=ft.border.all(1, W(0.16)),
            shadow=ft.BoxShadow(blur_radius=42, spread_radius=-10,
                                color=ft.Colors.with_opacity(0.34, ACCENT), offset=ft.Offset(0, 12)),
            scale=0.94, animate_scale=ft.Animation(520, ft.AnimationCurve.EASE_OUT),
        )
        self.splash = ft.Container(
            left=0, right=0, top=0, bottom=0, bgcolor=BG,
            gradient=ft.LinearGradient(begin=ft.alignment.top_left, end=ft.alignment.bottom_right,
                                      colors=["#10102B", "#080812", "#06141B"]),
            opacity=0, animate_opacity=ft.Animation(450, ft.AnimationCurve.EASE_OUT),
            content=ft.Column([
                self._splash_logo,
                ft.Text("TWIST PRO", size=26, weight=ft.FontWeight.BOLD, color=TXT,
                        font_family="Cairo", text_align=ft.TextAlign.CENTER),
                ft.Text("إدارة حسابك بأسلوب أذكى", size=14, color=ACCENT2,
                        font_family="Cairo", text_align=ft.TextAlign.CENTER),
                ft.ProgressRing(width=30, height=30, stroke_width=3, color=ACCENT2),
                ft.Text("جاري تجهيز التطبيق بأمان…", size=12, color=MUTED,
                        font_family="Cairo", text_align=ft.TextAlign.CENTER),
                ft.TextButton("اضغط للدخول", on_click=lambda e: self._splash_done.set(),
                              style=ft.ButtonStyle(color=ACCENT2)),
            ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=15, tight=True),
        )
        self.access_gate = ft.Container(
            left=0, right=0, top=0, bottom=0, visible=False, bgcolor=BG,
            gradient=ft.LinearGradient(begin=ft.alignment.top_left, end=ft.alignment.bottom_right,
                                      colors=["#10102B", "#080812", "#06141B"]),
        )
        self.root_stack = ft.Stack([app_root, self.splash, self.access_gate], expand=True)
        page.add(self.root_stack)

        core.NOTIFY_LISTENERS.append(self._on_notify)
        try:
            page.on_app_lifecycle_state_change = self._on_lifecycle
        except Exception:
            pass

        self.render()
        if self.emulator_blocked:
            return
        self.splash.opacity = 1
        self._splash_logo.scale = 1.0
        page.update()
        page.run_thread(self._dismiss_splash)
        threading.Thread(target=self._check_update_policy, name="twist-update-check", daemon=True).start()

    # ============ أدوات عامة ============
    def toast(self, msg, color="#2A2A36"):
        self.page.open(ft.SnackBar(ft.Text(strip_html(msg), color=TXT), bgcolor=color, duration=4000, behavior=ft.SnackBarBehavior.FLOATING, shape=ft.RoundedRectangleBorder(radius=18), margin=ft.margin.only(left=14, right=14, bottom=90)))

    def _on_notify(self, t, body):
        try:
            self.toast(f"{t}: {body}")
            self.render()
        except Exception:
            pass

    def _on_lifecycle(self, e):
        st = str(getattr(e, "state", getattr(e, "data", ""))).lower()
        if "resume" in st:
            self.page.run_thread(self._catch_up)

    def _dismiss_splash(self):
        for scale in (1.045, 0.98, 1.025, 1.0):
            if self._splash_done.wait(0.42):
                break
            try:
                self._splash_logo.scale = scale
                self.page.update()
            except Exception:
                return
        self._splash_done.wait(0.45)
        try:
            self.splash.opacity = 0
            self.page.update()
            time.sleep(0.48)
            self.splash.visible = False
            self.page.update()
        except Exception:
            pass

    def _catch_up(self):
        """نفس run_due_smart_on_sync: لو فات وقت تجميع/سحب والتطبيق مقفول، ينفذ أول ما يتفتح"""
        if not core.bulk_lock.acquire(blocking=False):
            return
        try:
            notes = []
            for ph, acc in core.accounts_snapshot():
                c = TwistClient(acc)
                try:
                    # فحص سريع عند العودة للتطبيق بدل الاعتماد على حالة محفوظة قديمة.
                    if (c.token or c.tg_token) and (int(time.time()) - int(c.last_keepalive_ts or 0) >= 300):
                        c.keep_alive()
                        c.last_keepalive_ts = int(time.time())
                        core.save_client(c, set_active=False)
                    if c.session_expired:
                        continue
                    n = core.run_due_smart_on_sync(c)
                    notes += [f"{ph}: {x}" for x in n]
                finally:
                    c.close()
            if notes:
                self.toast("\n".join(notes))
                self.render()
        finally:
            core.bulk_lock.release()

    def run_task(self, stages, fn, done=None):
        """بديل animate() في البوت: لودر بمراحل والشغل في Thread"""
        if not self.op_lock.acquire(blocking=False):
            self.toast("⏳ استنى لحظة، فيه عملية شغالة...")
            return
        self._busy_txt = ft.Text(stages[0], color=TXT, size=15, text_align=ft.TextAlign.CENTER)
        self._busy_dlg = ft.AlertDialog(
            modal=True, bgcolor=DLG, shape=ft.RoundedRectangleBorder(radius=26),
            content=ft.Column(
                [ft.ProgressRing(color=ACCENT, width=46, height=46), self._busy_txt],
                tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=18,
            ),
        )
        self.page.open(self._busy_dlg)

        def worker():
            box = {}

            def inner():
                try:
                    box["r"] = fn()
                except Exception as ex:
                    box["r"] = (False, f"⚠️ خطأ: {ex}")

            t = threading.Thread(target=inner, daemon=True)
            t.start()
            i = 0
            while t.is_alive():
                self._busy_txt.value = stages[i % len(stages)] + " " + "•" * (1 + i % 3)
                try:
                    self.page.update()
                except Exception:
                    pass
                i += 1
                t.join(0.9)
            try:
                self.page.close(self._busy_dlg)
            except Exception:
                pass
            self.op_lock.release()
            try:
                if done:
                    done(box.get("r"))
            finally:
                self.render()

        threading.Thread(target=worker, daemon=True).start()

    def show_text(self, head, html_text, actions=None):
        dlg = ft.AlertDialog(
            bgcolor=DLG, shape=ft.RoundedRectangleBorder(radius=26),
            title=ft.Text(head, weight=ft.FontWeight.BOLD, color=TXT),
            content=ft.Container(
                ft.Column([ft.Text(strip_html(html_text), color=TXT, size=14, selectable=True)], scroll=ft.ScrollMode.AUTO),
                width=380, height=None,
            ),
        )
        btns = []
        for label, cb in (actions or []):
            def _mk(cb=cb):
                return lambda e: (self.page.close(dlg), cb())
            btns.append(ft.TextButton(label, on_click=_mk()))
        btns.append(ft.TextButton("تمام", on_click=lambda e: self.page.close(dlg)))
        dlg.actions = btns
        self.page.open(dlg)

    def confirm(self, head, body, on_yes, yes_text="تأكيد", danger=False):
        dlg = ft.AlertDialog(bgcolor=DLG, shape=ft.RoundedRectangleBorder(radius=26), title=ft.Text(head, weight=ft.FontWeight.BOLD), content=ft.Text(strip_html(body)))

        def yes(e):
            self.page.close(dlg)
            on_yes()

        dlg.actions = [
            ft.TextButton("إلغاء", on_click=lambda e: self.page.close(dlg)),
            ft.FilledButton(yes_text, on_click=yes, style=ft.ButtonStyle(bgcolor=DANGER if danger else ACCENT)),
        ]
        self.page.open(dlg)

    def prompt(self, head, label, on_ok, value="", hint="", keyboard=ft.KeyboardType.TEXT, multiline=False):
        tf = ft.TextField(label=label, value=value, hint_text=hint, keyboard_type=keyboard, autofocus=True,
                          multiline=multiline, min_lines=3 if multiline else 1, max_lines=8 if multiline else 1,
                          border_radius=12, text_align=ft.TextAlign.LEFT if not multiline else ft.TextAlign.LEFT)
        dlg = ft.AlertDialog(bgcolor=DLG, shape=ft.RoundedRectangleBorder(radius=26), title=ft.Text(head, weight=ft.FontWeight.BOLD), content=tf)

        def ok(e):
            v = (tf.value or "").strip()
            self.page.close(dlg)
            on_ok(v)

        tf.on_submit = ok if not multiline else None
        dlg.actions = [ft.TextButton("إلغاء", on_click=lambda e: self.page.close(dlg)), ft.FilledButton("تأكيد", on_click=ok)]
        self.page.open(dlg)

    def _build_nav(self):
        items = []
        for i, (ic, lb) in enumerate(self.NAV_ITEMS):
            sel = i == self.tab
            items.append(ft.Container(
                expand=True, border_radius=24, padding=ft.padding.symmetric(7, 2),
                bgcolor=ft.Colors.with_opacity(0.20, ACCENT) if sel else None,
                animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
                on_click=lambda e, i=i: self.go(i),
                content=ft.Column([
                    ft.Icon(ic, size=22, color=ACCENT if sel else W(0.55)),
                    ft.Text(lb, size=10.5, weight=ft.FontWeight.W_600 if sel else ft.FontWeight.NORMAL,
                            color=TXT if sel else W(0.55), no_wrap=True),
                ], spacing=1, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            ))
        self.nav.content = ft.Row(items, spacing=2)

    def go(self, idx):
        self.tab = idx
        self._build_nav()
        self.render()

    def _open_update_channel(self, url):
        try:
            self.page.launch_url(url)
        except Exception:
            self.toast("تعذر فتح تيليجرام؛ افتح الرابط يدويًا.", DANGER)

    def _check_update_policy(self):
        required = False
        try:
            self.update_policy = fetch_update_policy()
            required = requires_update(APP_VERSION, self.update_policy)
        except Exception:
            # Fail open if the public policy host is unavailable; do not brick users offline.
            pass
        self.force_update = required
        self.update_checking = False
        if not required:
            core.start_scheduler()
            try:
                self.page.run_thread(self._catch_up)
            except Exception:
                pass
        try:
            self.page.run_thread(self.render)
        except Exception:
            self.render()

    def _access_gate_view(self):
        if self.emulator_blocked:
            heading = "التطبيق غير متاح على المحاكي"
            detail = "شغّل Twist Pro على هاتف أو جهاز Android حقيقي. لا يتم حظر الأجهزة الحقيقية بناءً على نوع المعالج وحده."
            buttons = []
            icon = ft.Icons.PHONE_ANDROID
        elif self.update_checking:
            heading = "جارٍ التحقق من إصدار التطبيق"
            detail = "لحظات من فضلك…"
            buttons = [ft.ProgressRing(width=36, height=36, color=ACCENT2)]
            icon = ft.Icons.SYSTEM_UPDATE
        else:
            heading = "تحديث إجباري مطلوب"
            detail = "إصدارك لم يعد مدعومًا. حمّل النسخة الجديدة من قنوات المطور الرسمية ثم أعد فتح التطبيق."
            buttons = [
                ft.FilledButton("قناة TEAM JOE", icon=ft.Icons.OPEN_IN_NEW,
                                on_click=lambda e: self._open_update_channel(UPDATE_CHANNELS[0]),
                                style=ft.ButtonStyle(bgcolor=ACCENT), expand=True),
                ft.OutlinedButton("قناة C_8_G_8", icon=ft.Icons.OPEN_IN_NEW,
                                  on_click=lambda e: self._open_update_channel(UPDATE_CHANNELS[1]),
                                  expand=True),
            ]
            icon = ft.Icons.SYSTEM_UPDATE
        return ft.Container(
            expand=True, padding=28,
            content=ft.Column([
                ft.Icon(icon, size=60, color=ACCENT2),
                ft.Text(heading, size=23, weight=ft.FontWeight.BOLD, color=TXT,
                        text_align=ft.TextAlign.CENTER),
                ft.Text(detail, size=15, color=MUTED, text_align=ft.TextAlign.CENTER),
                *buttons,
            ], alignment=ft.MainAxisAlignment.CENTER,
               horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=18, expand=True),
        )

    def render(self):
        if self.emulator_blocked or self.update_checking or self.force_update:
            self.nav.visible = False
            self.access_gate.content = self._access_gate_view()
            self.access_gate.visible = True
            self.page.update()
            return
        self.access_gate.visible = False
        views = [self.view_home, self.view_accounts, self.view_smart, self.view_stats, self.view_more]
        try:
            self.nav.visible = not self.login_active
            self.body.content = self.view_login() if self.login_active else views[self.tab]()
        except Exception as ex:
            self.body.content = ft.Text(f"خطأ في العرض: {ex}", color=DANGER)
        self.page.update()

    # ============ صفحة تسجيل الدخول الثابتة ============
    def start_login_page(self, existing=None):
        self.login_active = True
        self.login_existing = existing
        self.login_dev = None
        self.login_otp_sent = False
        self.login_phone = existing or ""
        self.login_phone_field = None
        self.login_code_field = None
        self.render()

    def cancel_login_page(self):
        self.login_active = False
        self.login_existing = None
        self.login_dev = None
        self.login_otp_sent = False
        self.render()

    def send_login_otp(self):
        phone = (self.login_phone_field.value or "").strip() if self.login_phone_field else ""
        if not phone:
            self.toast("اكتب رقم الموبايل الأول", DANGER)
            return
        c = core.get_account_client(self.login_existing) if self.login_existing else TwistClient()
        if not c:
            c = TwistClient()

        def fn():
            try:
                ok = c.send_otp(phone)
                return ok, c.phone, c.device_fields()
            finally:
                c.close()

        def done(result):
            ok, normalized, dev = result if isinstance(result, tuple) and len(result) == 3 else (False, phone, None)
            if not ok:
                self.toast("تعذر إرسال الكود. تأكد من الرقم والاتصال وحاول مرة أخرى.", DANGER)
                return
            self.login_phone = normalized
            self.login_dev = dev
            self.login_otp_sent = True
            self.render()
            self.toast(f"تم إرسال كود التحقق إلى {normalized}", OK)

        self.run_task(["جاري الاتصال بسيرفر تويست", "جاري إرسال كود التحقق"], fn, done)

    def verify_login_otp(self):
        code = (self.login_code_field.value or "").strip() if self.login_code_field else ""
        if not code:
            self.toast("اكتب كود التحقق الأول", DANGER)
            return
        existing = self.login_existing
        c = core.get_account_client(existing) if existing else TwistClient()
        if not c:
            c = TwistClient()
        c.phone = self.login_phone
        if self.login_dev:
            c.apply_device_fields(self.login_dev)

        def fn():
            try:
                ok = c.verify_otp(code)
                if ok:
                    # الحفظ يتم فور نجاح OTP، قبل الانتقال لأي شاشة أخرى.
                    core.save_client(c, set_active=not existing)
                return ok
            finally:
                c.close()

        def done(ok):
            if ok is not True:
                self.toast("الكود غير صحيح أو انتهت صلاحيته. اطلب كودًا جديدًا.", DANGER)
                return
            self.login_active = False
            self.login_existing = None
            self.login_dev = None
            self.login_otp_sent = False
            self.toast("تم تسجيل الدخول وحفظ الجلسة بنجاح", OK)
            self.go(0)

        self.run_task(["جاري التحقق من الكود", "جاري تحميل بيانات الحساب", "جاري حفظ الجلسة"], fn, done)

    def view_login(self):
        back = ft.IconButton(ft.Icons.ARROW_BACK, icon_color=TXT, tooltip="رجوع", on_click=lambda e: self.cancel_login_page())
        if not self.login_otp_sent:
            self.login_phone_field = ft.TextField(
                label="رقم الموبايل", value=self.login_phone, hint_text="01012345678",
                keyboard_type=ft.KeyboardType.PHONE, text_align=ft.TextAlign.LEFT,
                autofocus=True, border_radius=14,
            )
            content = [
                ft.Icon(ft.Icons.PHONE_ANDROID, size=58, color=ACCENT),
                title("تسجيل الدخول", 22),
                muted("اكتب رقمك، ثم ارجع للتطبيق بعد وصول كود التحقق. الصفحة ستظل مفتوحة ولن تضيع البيانات.", 13),
                self.login_phone_field,
                ft.FilledButton("إرسال كود التحقق", icon=ft.Icons.SMS, on_click=lambda e: self.send_login_otp(), style=ft.ButtonStyle(bgcolor=ACCENT), width=300),
            ]
        else:
            self.login_code_field = ft.TextField(
                label="كود التحقق", hint_text="اكتب الكود الذي وصلك",
                keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER,
                autofocus=True, border_radius=14,
            )
            content = [
                ft.Icon(ft.Icons.MARK_EMAIL_READ, size=58, color=OK),
                title("أدخل كود التحقق", 22),
                muted(f"تم إرسال الكود إلى {self.login_phone}\nيمكنك الخروج مؤقتًا لجلبه ثم الرجوع؛ هذه الصفحة لن تتغير.", 13),
                self.login_code_field,
                ft.FilledButton("تأكيد وتسجيل الدخول", icon=ft.Icons.LOGIN, on_click=lambda e: self.verify_login_otp(), style=ft.ButtonStyle(bgcolor=ACCENT), width=300),
                ft.OutlinedButton("إرسال الكود مرة أخرى", icon=ft.Icons.REFRESH, on_click=lambda e: self.send_login_otp(), width=300),
                ft.TextButton("تغيير الرقم", on_click=lambda e: self._reset_login_phone()),
            ]
        return ft.Column([
            ft.Row([back, ft.Container(expand=True), ft.Text("Twist Pro", size=19, weight=ft.FontWeight.BOLD, color=TXT)]),
            ft.Container(expand=True),
            card(ft.Column(content, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14), padding=24),
            ft.Container(expand=True),
        ], expand=True, spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def _reset_login_phone(self):
        self.login_otp_sent = False
        self.login_dev = None
        self.render()

    def action_btn(self, icon, text, on_click, color=ACCENT, sub=None):
        return ft.Container(
            content=ft.Column(
                [ft.Container(ft.Icon(icon, color=color, size=26), bgcolor=ft.Colors.with_opacity(0.16, color), border_radius=16, padding=11),
                 ft.Text(text, size=13, weight=ft.FontWeight.W_600, color=TXT, text_align=ft.TextAlign.CENTER),
                 *( [ft.Text(sub, size=11, color=MUTED, text_align=ft.TextAlign.CENTER)] if sub else [] )],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6, tight=True,
            ),
            bgcolor=CARD, border=ft.border.all(0.8, BORDER), border_radius=R, padding=14,
            on_click=lambda e: on_click(), ink=True, ink_color=W(0.08), col={"xs": 6, "sm": 4},
        )

    def header(self, t, icon):
        return ft.Row([ft.Icon(icon, color=ACCENT), ft.Text(t, size=20, weight=ft.FontWeight.BOLD, color=TXT)], spacing=8)

    # ============ الرئيسية ============
    def view_home(self):
        c = core.get_active_client()
        top = ft.Row([
            ft.Column([ft.Text("Twist Pro", size=22, weight=ft.FontWeight.BOLD, color=TXT),
                       muted(egypt_now().strftime("%Y-%m-%d  •  %I:%M %p"), 12)], spacing=0, expand=True),
            ft.IconButton(ft.Icons.REFRESH, icon_color=TXT, tooltip="تحديث", on_click=lambda e: self.do_balance()),
        ])
        if not c:
            return ft.Column([
                top,
                card(ft.Column([
                    ft.Icon(ft.Icons.MUSIC_NOTE, size=56, color=ACCENT),
                    title("أهلاً بيك في Twist Pro", 20),
                    muted("سجّل دخولك برقمك عشان تبدأ تجمع الكوينز وتسحب الباقات وتشغّل النظام الذكي."),
                    ft.FilledButton("تسجيل الدخول", icon=ft.Icons.LOGIN, on_click=lambda e: self.login_flow(),
                                    style=ft.ButtonStyle(bgcolor=ACCENT, padding=16)),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12), padding=24),
            ], spacing=14, scroll=ft.ScrollMode.AUTO)
        try:
            st = c.smart_info()
            used = c.monthly_used
            sess = (ft.Container(ft.Text("الجلسة منتهية", size=11, color="white"), bgcolor=DANGER, border_radius=20, padding=ft.padding.symmetric(3, 10))
                    if c.session_expired else
                    ft.Container(ft.Text("نشط", size=11, color="black"), bgcolor=OK, border_radius=20, padding=ft.padding.symmetric(3, 10)))
            mode = ("🛡️ محمي" if c.smart_lock else "🔓 حر") + "  •  " + ("🤖 أوتو" if (c.auto_collect or c.auto_redeem_on) else "👤 يدوي")
            hero = ft.Container(
                gradient=ft.LinearGradient(begin=ft.alignment.top_right, end=ft.alignment.bottom_left, colors=["#5E5CE6", "#3A3AB8", "#1A1A4A"]),
                border_radius=28, padding=20, border=ft.border.all(0.8, W(0.18)),
                shadow=ft.BoxShadow(blur_radius=30, spread_radius=-8, color=ft.Colors.with_opacity(0.45, "#5E5CE6"), offset=ft.Offset(0, 12)),
                content=ft.Column([
                    ft.Row([ft.Icon(ft.Icons.PHONE_ANDROID, color="white", size=18), ft.Text(c.phone or "", color="white", size=15, weight=ft.FontWeight.W_600), ft.Container(expand=True), sess]),
                    ft.Text("رصيد الكوينز", color=W(0.78), size=13),
                    ft.Text(f"{c.balance:,}", color="white", size=40, weight=ft.FontWeight.BOLD),
                    ft.Row([ft.Text(f"المسحوب الشهري {used}/2000", color=W(0.78), size=12), ft.Container(expand=True),
                            ft.Text(f"{int(min(100, used / 20))}%", color="white", size=12)]),
                    ft.ProgressBar(value=min(1.0, used / 2000), color=GOLD, bgcolor=W(0.18), bar_height=8, border_radius=8),
                    ft.Row([ft.Text(f"المتبقي {st['remaining_units']} وحدة", color=W(0.78), size=12), ft.Container(expand=True),
                            ft.Text(f"التجديد خلال {st['remaining_days']} يوم", color=W(0.78), size=12)]),
                ], spacing=6),
            )
            mini = ft.Row([
                card(ft.Column([muted("حصة اليوم", 12), title(f"{c.daily_used}/{st['active_daily_limit']}w")], spacing=2), padding=12, expand=True),
                card(ft.Column([muted("الوضع", 12), ft.Text(mode, size=13, color=TXT, weight=ft.FontWeight.W_600)], spacing=2), padding=12, expand=True),
            ], spacing=10)
            cd = c.collect_cooldown_left()
            rc = c.redeem_cooldown_left()
            alerts = []
            if c.session_expired:
                alerts.append(card(ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=DANGER), ft.Text("الجلسة منتهية — جدّدها عشان الجدولة ترجع تشتغل", color=TXT, expand=True, size=13),
                                           ft.TextButton("تجديد", on_click=lambda e, p=c.phone: self.relogin_flow(p))]), padding=10, color=ft.Colors.with_opacity(0.16, DANGER)))
            if cd > 0:
                alerts.append(card(ft.Row([ft.Icon(ft.Icons.HOURGLASS_TOP, color=GOLD), ft.Text(f"تهدئة التجميع: {format_elapsed_arabic(cd)}", color=TXT, size=13)]), padding=10))
            if rc > 0:
                alerts.append(card(ft.Row([ft.Icon(ft.Icons.TIMER, color=GOLD), ft.Text(f"مهلة السحب: {rc} ثانية", color=TXT, size=13)]), padding=10))
            grid = ft.ResponsiveRow([
                self.action_btn(ft.Icons.CARD_GIFTCARD, "تجميع الكوينز", self.do_collect, OK),
                self.action_btn(ft.Icons.BOLT, "سحب أقصى باقة", self.do_auto_redeem, GOLD),
                self.action_btn(ft.Icons.INVENTORY_2, "الباقات", self.open_packages, ACCENT),
                self.action_btn(ft.Icons.TRACK_CHANGES, "فحص المهام", self.do_check_tasks, ACCENT2),
                self.action_btn(ft.Icons.VERIFIED_USER, "فحص الجلسة", self.do_check_session, ACCENT2),
                self.action_btn(ft.Icons.SYNC, "تحديث ومزامنة", self.do_balance, ACCENT),
            ], spacing=10, run_spacing=10)
            return ft.Column([top, hero, mini, *alerts, grid,
                              ft.TextButton("تسجيل خروج من الحساب ده", icon=ft.Icons.LOGOUT, icon_color=DANGER, style=ft.ButtonStyle(color=DANGER),
                                            on_click=lambda e: self.do_logout(c.phone)),
                              ft.Container(height=10)], spacing=12, scroll=ft.ScrollMode.AUTO)
        finally:
            c.close()

    # ============ عمليات الحساب النشط ============
    def _with_active(self, fn_name):
        c = core.get_active_client()
        if not c:
            self.toast("⚠️ لا يوجد حساب نشط، سجّل دخولك الأول.")
            return None
        return c

    def do_collect(self):
        c = self._with_active("collect")
        if not c:
            return
        cd = c.collect_cooldown_left()
        if cd > 0:
            self.show_text("تجميع الكوينز", c._collect_rate_limit_msg(cd))
            return

        def fn():
            try:
                r = c.collect_coins()
                core.save_client(c)
                return r
            finally:
                c.close()
        self.run_task(["جاري الاتصال بسيرفر تويست", "جاري فحص المهام", "جاري تجميع الكوينز"], fn,
                      lambda r: self.show_text("تجميع الكوينز", r[1] if isinstance(r, tuple) else "⚠️ خطأ"))

    def do_balance(self):
        c = core.get_active_client()
        if not c:
            self.render()
            return

        def sync_history_in_background(phone):
            sync_client = core.get_account_client(phone)
            if not sync_client:
                return
            try:
                min_monthly = sync_client.monthly_used
                min_daily = sync_client.daily_used
                if not sync_client.sync_history_usage(min_monthly=min_monthly, min_daily=min_daily):
                    return

                # Merge only usage counters under the database lock, so a concurrent
                # collect/redeem cannot be overwritten by this sync.
                with core.db_lock:
                    latest_data = dict(core.DB["accounts"].get(phone, {}))
                    if not latest_data:
                        return
                    latest = TwistClient(latest_data)
                    try:
                        if latest.last_month == sync_client.last_month:
                            latest.monthly_used = max(latest.monthly_used, sync_client.monthly_used)
                        else:
                            latest.last_month = sync_client.last_month
                            latest.monthly_used = sync_client.monthly_used
                        if latest.last_day == sync_client.last_day:
                            latest.daily_used = max(latest.daily_used, sync_client.daily_used)
                        else:
                            latest.last_day = sync_client.last_day
                            latest.daily_used = sync_client.daily_used
                        core.save_client(latest, set_active=False)
                    finally:
                        latest.close()
                try:
                    self.page.run_thread(self.render)
                except Exception:
                    pass
            finally:
                sync_client.close()

        def fn():
            try:
                ok = c.update_balance(sync_history=False)
                core.save_client(c)
                notes = core.run_due_smart_on_sync(c) if ok else []
                if ok:
                    threading.Thread(
                        target=sync_history_in_background,
                        args=(c.phone,),
                        name="twist-history-sync",
                        daemon=True,
                    ).start()
                return ok, notes
            finally:
                c.close()

        def done(r):
            ok, notes = r if isinstance(r, tuple) else (False, [])
            msg = "✅ تم تحديث الرصيد؛ مزامنة سجل السحب مستمرة بالخلفية" if ok else "🔑 انتهت الجلسة أو تعذر الاتصال"
            if notes:
                msg += "\n" + "\n".join(notes)
            self.toast(msg, OK if ok else DANGER)
        self.run_task(["جاري تحديث الرصيد", "جاري مزامنة سجل السحب"], fn, done)

    def do_check_session(self):
        c = self._with_active("s")
        if not c:
            return
        ph = c.phone

        def fn():
            try:
                t = c.inspect_session()
                core.save_client(c)
                return t
            finally:
                c.close()
        self.run_task(["فحص التوكنات المحلية", "اختبار الاتصال بسيرفر تويست", "تجهيز تقرير الجلسة"], fn,
                      lambda t: self.show_text("فحص الجلسة", t or "", [("تجديد الجلسة", lambda: self.relogin_flow(ph)), ("فحص المهام", self.do_check_tasks)]))

    def do_check_tasks(self):
        c = self._with_active("t")
        if not c:
            return

        def fn():
            try:
                t = c.inspect_tasks()
                core.save_client(c, set_active=False)
                return t
            finally:
                c.close()
        self.run_task(["فحص مسار المهام على السيرفر", "حساب المهام الجاهزة للتجميع"], fn,
                      lambda t: self.show_text("فحص المهام", t or "", [("تجميع الآن", self.do_collect)]))

    def open_packages(self):
        c = self._with_active("p")
        if not c:
            return
        try:
            st = c.smart_info()
            rc = c.redeem_cooldown_left()
            items = []
            for pid, p in PACKAGES.items():
                ok = c.balance >= p["cost"] and (c.monthly_used + p["units"] <= 2000)
                items.append(ft.Container(
                    col={"xs": 6},
                    content=ft.Column([
                        ft.Text(f"{p['units']}", size=26, weight=ft.FontWeight.BOLD, color=OK if ok else MUTED),
                        ft.Text("وحدة", size=12, color=MUTED),
                        ft.Text(f"{p['cost']:,} كوينز", size=13, color=TXT),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=0),
                    bgcolor=CARD2, border_radius=16, padding=12,
                    border=ft.border.all(1.5, OK if ok else BORDER),
                    on_click=lambda e, pid=pid: (self.page.close(sheet), self.confirm_redeem(pid)), ink=True,
                ))
            info = f"الرصيد {c.balance:,} • المتبقي {st['remaining_units']} وحدة • التجديد خلال {st['remaining_days']} يوم"
            extra = []
            if rc > 0:
                extra.append(ft.Text(strip_html(c._redeem_cooldown_msg(rc)), color=GOLD, size=12))
            if c.monthly_used >= 2000:
                extra.append(ft.Text(f"وصلت للحد الشهري 2000 — يتجدد خلال {st['remaining_days']} يوم.", color=GOLD, size=12))
            elif c.balance < 200:
                extra.append(ft.Text("رصيدك مش كفاية لأي باقة — اجمع كوينز الأول.", color=GOLD, size=12))
            sheet = ft.BottomSheet(
                bgcolor=DLG, show_drag_handle=True,
                content=ft.Container(ft.Column([
                    title("الباقات", 18), muted(info, 12), *extra,
                    ft.ResponsiveRow(items, spacing=10, run_spacing=10),
                    muted("🟢 متاح  •  ⚪ غير كافٍ", 11),
                ], tight=True, spacing=10, scroll=ft.ScrollMode.AUTO), padding=18),
            )
            self.page.open(sheet)
        finally:
            c.close()

    def confirm_redeem(self, pid):
        c = core.get_active_client()
        if not c:
            return
        rc = c.redeem_cooldown_left()
        if rc > 0:
            self.show_text("مهلة أمان", c._redeem_cooldown_msg(rc))
            c.close()
            return
        p = PACKAGES[pid]
        st = c.smart_info()
        lock = f"\n🛡️ قفل الحماية: متبقي من حصة اليوم {st['remaining_today']}w" if c.smart_lock else ""
        body = (f"📱 الحساب: {c.phone}\n📦 الباقة: {p['units']} وحدة\n💎 التكلفة: {p['cost']:,} كوينز\n"
                f"💰 رصيدك: {c.balance:,}\n📊 المتبقي الشهري: {max(0, 2000 - c.monthly_used)}/2000\n"
                f"⏳ التجديد خلال: {st['remaining_days']} يوم{lock}\n\nمتأكد من السحب؟")
        c.close()

        def go():
            cl = core.get_active_client()

            def fn():
                try:
                    r = cl.redeem_pkg(pid)
                    core.save_client(cl)
                    return r
                finally:
                    cl.close()
            self.run_task(["جاري تنفيذ السحب", "التحقق من الرصيد", "إتمام التحويل"], fn,
                          lambda r: self.show_text("نتيجة السحب", r[1] if isinstance(r, tuple) else "⚠️ خطأ"))
        self.confirm("تأكيد سحب الباقة", body, go, "تأكيد السحب")

    def do_auto_redeem(self):
        c = self._with_active("ar")
        if not c:
            return
        try:
            rc = c.redeem_cooldown_left()
            if rc > 0:
                self.show_text("مهلة أمان", c._redeem_cooldown_msg(rc))
                return
            pk = core._find_auto_redeem_pkg(c)
            if not pk:
                self.show_text("سحب أقصى باقة", core.auto_redeem_block_reason(c))
                return
        finally:
            c.close()
        self.confirm_redeem(pk)

    def do_logout(self, phone):
        def yes():
            core.drop_account(phone)
            self.toast(f"🔴 خروج من {phone}")
            self.render()
        self.confirm("تسجيل خروج", f"هيتم حذف الحساب {phone} من التطبيق.", yes, "خروج", danger=True)

    # ============ تسجيل الدخول / تجديد الجلسة ============
    def login_flow(self):
        self.start_login_page()

    def relogin_flow(self, phone):
        check = core.get_account_client(phone)
        if not check:
            self.toast("⚠️ الحساب غير موجود.", DANGER)
            return
        check.close()
        self.start_login_page(existing=phone)

    def _ask_otp(self, phone, existing=None, dev=None):
        def got_code(code):
            if not code:
                return
            c = core.get_account_client(existing) if existing else TwistClient()
            if not c:
                c = TwistClient()
            c.phone = phone
            if dev:
                c.apply_device_fields(dev)

            def fn():
                try:
                    ok = c.verify_otp(code)
                    if ok:
                        core.save_client(c, set_active=not existing)
                    return ok
                finally:
                    c.close()

            def done(ok):
                if ok is not True:
                    self.show_text("كود خاطئ", "🔁 تأكد من الكود اللي وصلك وجرب تاني.\n💡 لو الكود انتهت صلاحيته اطلب واحد جديد.",
                                   [("إدخال الكود تاني", lambda: self._ask_otp(phone, existing, dev))])
                    return
                self.toast("🔄 تم تجديد الجلسة بنجاح" if existing else "🎉 تم الدخول بنجاح", OK)
                self.go(0)
            self.run_task(["جاري التحقق من الكود", "جاري فتح الحساب", "جاري تحميل بياناتك"], fn, done)
        self.prompt("كود التحقق", f"الكود اللي وصل على {phone}", got_code, keyboard=ft.KeyboardType.NUMBER)

    # ============ الحسابات ============
    def view_accounts(self):
        accs = core.accounts_snapshot()
        active = core.get_active_phone()
        rows = []
        for ph, a in accs:
            c = TwistClient(a)
            try:
                is_act = ph == active
                status = ("🔴 منتهية" if c.session_expired else "🟢 نشطة")
                rows.append(card(ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if is_act else ft.Icons.RADIO_BUTTON_UNCHECKED, color=ACCENT if is_act else MUTED),
                        ft.Column([ft.Text(ph, size=15, weight=ft.FontWeight.BOLD, color=TXT),
                                   muted(f"{status} • {c.balance:,} كوينز • {c.monthly_used}/2000", 12)], spacing=0, expand=True),
                    ]),
                    ft.Row([
                        ft.TextButton("تفعيل", icon=ft.Icons.SWAP_HORIZ, disabled=is_act, on_click=lambda e, p=ph: self.switch_acc(p)),
                        ft.TextButton("تجديد الجلسة", icon=ft.Icons.REFRESH, on_click=lambda e, p=ph: self.relogin_flow(p)),
                        ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=DANGER, on_click=lambda e, p=ph: self.do_logout(p)),
                    ], spacing=0, wrap=True),
                ], spacing=4), padding=12, color=CARD2 if is_act else CARD))
            finally:
                c.close()
        if not rows:
            rows.append(card(muted("مفيش حسابات لسه. اضغط إضافة حساب."), padding=20))
        return ft.Column([
            self.header(f"حساباتي ({len(accs)})", ft.Icons.PHONE_ANDROID),
            ft.Row([
                ft.FilledButton("إضافة حساب", icon=ft.Icons.ADD, on_click=lambda e: self.login_flow(), style=ft.ButtonStyle(bgcolor=ACCENT), expand=True),
            ]),
            ft.Row([
                ft.OutlinedButton("تجميع الكل", icon=ft.Icons.CARD_GIFTCARD, on_click=lambda e: self.collect_all(), expand=True, disabled=not accs),
                ft.OutlinedButton("سحب جماعي", icon=ft.Icons.BOLT, on_click=lambda e: self.bulk_redeem(), expand=True, disabled=not accs),
            ]),
            *rows, ft.Container(height=10),
        ], spacing=10, scroll=ft.ScrollMode.AUTO)

    def switch_acc(self, ph):
        core.set_active_phone(ph)
        self.toast(f"🔄 الحساب النشط: {ph}")
        self.go(0)

    def collect_all(self):
        accs = core.accounts_snapshot()
        if not accs:
            return

        def fn():
            report, total = [], 0
            for idx, (ph, a) in enumerate(accs, 1):
                self._busy_txt.value = f"تجميع جماعي ({idx}/{len(accs)})\n{ph}"
                cl = TwistClient(a)
                try:
                    ob = cl.balance
                    ok, _ = cl.collect_coins()
                    core.save_client(cl, set_active=False)
                    gain = max(0, cl.balance - ob)
                    total += gain
                    if cl.session_expired:
                        core.handle_expired_session_alert(cl)
                        report.append(f"🔑 {ph}: انتهت الجلسة")
                    elif ok and gain > 0:
                        report.append(f"✅ {ph}: +{gain} (الرصيد {cl.balance:,})")
                    elif cl.collect_cooldown_left() > 0:
                        report.append(f"⏳ {ph}: تهدئة مؤقتة (بعد {format_elapsed_arabic(cl.collect_cooldown_left())})")
                    elif ok:
                        report.append(f"✨ {ph}: لا مهام متاحة حالياً")
                    else:
                        report.append(f"⚠️ {ph}: تعذر التجميع")
                finally:
                    cl.close()
                time.sleep(0.5)
            return "\n".join(report) + f"\n\n💰 إجمالي الربح: +{total:,} كوينز"
        self.run_task([f"جاري تجميع كل حساباتك ({len(accs)})"], fn, lambda t: self.show_text("تقرير التجميع الجماعي", t or ""))

    def bulk_redeem(self):
        accs = core.accounts_snapshot()
        if not accs:
            return
        sel = {ph: self.bulk_sel.get(ph) for ph, _ in accs}
        controls = []
        for ph, a in accs:
            c = TwistClient(a)
            opts = [ft.dropdown.Option("skip", "تخطي")]
            for pid, p in PACKAGES.items():
                ok = c.balance >= p["cost"] and (c.monthly_used + p["units"] <= 2000)
                opts.append(ft.dropdown.Option(pid, f"{'🟢' if ok else '🔴'} {p['units']}w • {p['cost']}c"))
            dd = ft.Dropdown(label=f"{ph} • {c.balance:,}c", options=opts, value=sel.get(ph) or "skip", border_radius=12, dense=True)

            def ch(e, ph=ph):
                sel[ph] = None if e.control.value == "skip" else e.control.value
            dd.on_change = ch
            controls.append(dd)
            c.close()
        dlg = ft.AlertDialog(bgcolor=DLG, shape=ft.RoundedRectangleBorder(radius=26), title=ft.Text("سحب جماعي محدد", weight=ft.FontWeight.BOLD),
                             content=ft.Container(ft.Column([muted("اختر الباقة لكل حساب أو تخطي:", 12), *controls], scroll=ft.ScrollMode.AUTO, tight=True), width=380))

        def run(e):
            self.page.close(dlg)
            self.bulk_sel = dict(sel)
            targets = [(ph, a, sel.get(ph)) for ph, a in accs if sel.get(ph) in PACKAGES]
            if not targets:
                self.toast("⚠️ اختر باقة لحساب واحد على الأقل أولاً.")
                return
            summary = "\n".join(f"• {ph}: {PACKAGES[pk]['units']}w" for ph, _, pk in targets)
            tot = sum(PACKAGES[pk]["units"] for _, _, pk in targets)
            self.confirm("تأكيد السحب الجماعي", f"{summary}\n\nالإجمالي: {tot} وحدة", lambda: self._bulk_exec(targets), "تنفيذ")
        dlg.actions = [ft.TextButton("إلغاء", on_click=lambda e: self.page.close(dlg)), ft.FilledButton("متابعة", on_click=run)]
        self.page.open(dlg)

    def _bulk_exec(self, targets):
        def fn():
            report, total = [], 0
            for idx, (ph, a, pk) in enumerate(targets, 1):
                u = PACKAGES[pk]["units"]
                self._busy_txt.value = f"سحب جماعي ({idx}/{len(targets)})\n{ph} • {u}w"
                with core.db_lock:
                    cur = dict(core.DB["accounts"].get(ph, a))
                cl = TwistClient(cur)
                try:
                    if cl.session_expired:
                        core.handle_expired_session_alert(cl)
                        report.append(f"🔑 {ph}: الجلسة منتهية")
                        continue
                    rc = cl.redeem_cooldown_left()
                    if rc > 0:
                        report.append(f"⏳ {ph}: مهلة أمان (متبقي {rc} ثانية)")
                        continue
                    ok, msg = cl.redeem_pkg(pk)
                    core.save_client(cl, set_active=False)
                    if cl.session_expired:
                        core.handle_expired_session_alert(cl)
                        report.append(f"🔑 {ph}: انتهت الجلسة")
                    elif ok:
                        total += u
                        report.append(f"✅ {ph}: تم سحب {u}w")
                    else:
                        report.append(f"⚠️ {ph} ({u}w): {strip_html(msg).splitlines()[0] if msg else 'فشل السحب'}")
                finally:
                    cl.close()
                time.sleep(0.4)
            self.bulk_sel = {}
            return "\n".join(report) + f"\n\n📦 إجمالي المسحوب: {total:,} وحدة"
        self.run_task(["جاري تنفيذ السحب المحدد"], fn, lambda t: self.show_text("تقرير السحب الجماعي", t or ""))

    # ============ النظام الذكي ============
    def _mutate_active(self, fn, msg=None):
        c = core.get_active_client()
        if not c:
            return
        try:
            fn(c)
            core.save_client(c)
        finally:
            c.close()
        if msg:
            self.toast(msg)
        self.render()

    def pick_time(self, current, on_pick):
        try:
            h, m = [int(x) for x in current.split(":")]
        except Exception:
            h, m = 8, 0
        tp = ft.TimePicker(value=_dt.time(h, m), help_text="اختر الوقت",
                           time_picker_entry_mode=ft.TimePickerEntryMode.DIAL)

        def ch(e):
            v = tp.value
            if v:
                on_pick(f"{v.hour:02d}:{v.minute:02d}")
        tp.on_change = ch
        self.page.open(tp)

    def view_smart(self):
        c = core.get_active_client()
        if not c:
            return ft.Column([self.header("النظام الذكي", ft.Icons.PSYCHOLOGY), card(muted("سجّل دخولك الأول."), padding=20)])
        try:
            st = c.smart_info()
            md = "مخصص" if c.custom_daily_limit > 0 else "تلقائي"
            sug = "—"
            if st["suggested_pkg"] in PACKAGES:
                sp = PACKAGES[st["suggested_pkg"]]
                sug = f"{sp['units']}w بـ {sp['cost']}c"
            pkg = PACKAGES.get(c.auto_redeem_pkg, PACKAGES["1"])
            ac_t, ar_t = c.auto_collect_time, c.auto_redeem_time

            def stat(label, val, color=TXT):
                return ft.Container(ft.Column([muted(label, 11), ft.Text(val, size=16, weight=ft.FontWeight.BOLD, color=color)], spacing=0),
                                    bgcolor=CARD2, border_radius=14, padding=10, col={"xs": 6})

            info = card(ft.Column([
                ft.Row([title(c.phone or ""), ft.Container(expand=True), muted(f"التجديد خلال {st['remaining_days']} يوم", 12)]),
                ft.ResponsiveRow([
                    stat("المتبقي الشهري", f"{st['remaining_units']}/2000", GOLD),
                    stat(f"حصة اليوم ({md})", f"{st['active_daily_limit']}w", ACCENT2),
                    stat("استُهلك اليوم", f"{c.daily_used}/{st['active_daily_limit']}"),
                    stat("اقتراح", sug, OK),
                ], spacing=8, run_spacing=8),
            ], spacing=10))

            def toggle_ac(e):
                def f(c):
                    c.auto_collect = e.control.value
                    if c.auto_collect and egypt_now().strftime("%H:%M") <= c.auto_collect_time:
                        c.last_auto_collect_day = ""
                self._mutate_active(f)

            def toggle_ar(e):
                def f(c):
                    c.auto_redeem_on = e.control.value
                    if c.auto_redeem_on and egypt_now().strftime("%H:%M") <= c.auto_redeem_time:
                        c.last_auto_redeem_day = ""
                self._mutate_active(f)

            def set_ac_time(t):
                def f(c):
                    c.auto_collect_time = t
                    if c.auto_collect and egypt_now().strftime("%H:%M") <= t:
                        c.last_auto_collect_day = ""
                self._mutate_active(f, f"✅ وقت التجميع: {t}")

            def set_ar_time(t):
                def f(c):
                    c.auto_redeem_time = t
                    if c.auto_redeem_on and egypt_now().strftime("%H:%M") <= t:
                        c.last_auto_redeem_day = ""
                self._mutate_active(f, f"✅ وقت السحب: {t}")

            def set_pkg(e):
                v = e.control.value
                if v in PACKAGES:
                    self._mutate_active(lambda c: setattr(c, "auto_redeem_pkg", v), f"✅ باقة السحب: {PACKAGES[v]['units']}w")

            def set_limit(v):
                if not v.isdigit():
                    self.toast("⚠️ اكتب رقم صحيح.")
                    return
                self._mutate_active(lambda c: setattr(c, "custom_daily_limit", int(v)), f"✅ الحصة: {v}")

            def row(icon, label, sub, trailing):
                return ft.Row([ft.Icon(icon, color=ACCENT), ft.Column([ft.Text(label, color=TXT, size=14, weight=ft.FontWeight.W_600), muted(sub, 12)], spacing=0, expand=True), trailing])

            auto = card(ft.Column([
                title("الأتمتة"),
                row(ft.Icons.CARD_GIFTCARD, "تجميع تلقائي يومي", f"الساعة {c.auto_collect_time}", ft.CupertinoSwitch(value=c.auto_collect, on_change=toggle_ac, active_color=OK)),
                ft.TextButton(f"تغيير وقت التجميع ({c.auto_collect_time})", icon=ft.Icons.ALARM, on_click=lambda e: self.pick_time(ac_t, set_ac_time)),
                ft.Divider(color=BORDER),
                row(ft.Icons.BOLT, "سحب تلقائي يومي", f"{pkg['units']}w • الساعة {c.auto_redeem_time}", ft.CupertinoSwitch(value=c.auto_redeem_on, on_change=toggle_ar, active_color=OK)),
                ft.Dropdown(label="باقة السحب التلقائي", value=c.auto_redeem_pkg, border_radius=12, dense=True, on_change=set_pkg,
                            options=[ft.dropdown.Option(pid, f"{p['units']} وحدة • {p['cost']} كوينز") for pid, p in PACKAGES.items()]),
                ft.TextButton(f"تغيير وقت السحب ({c.auto_redeem_time})", icon=ft.Icons.ALARM, on_click=lambda e: self.pick_time(ar_t, set_ar_time)),
                ft.Divider(color=BORDER),
                row(ft.Icons.SHIELD, "قفل الحماية", "يمنع السحب فوق حصة اليوم", ft.CupertinoSwitch(value=c.smart_lock, active_color=OK,
                    on_change=lambda e: self._mutate_active(lambda c: setattr(c, "smart_lock", e.control.value)))),
                ft.TextButton(f"الحصة اليومية: {c.custom_daily_limit or 'تلقائي'}", icon=ft.Icons.TRACK_CHANGES,
                              on_click=lambda e: self.prompt("حصة يومية", "أقصى وحدة/يوم (0 = تلقائي)", set_limit, str(c.custom_daily_limit), keyboard=ft.KeyboardType.NUMBER)),
            ], spacing=6))
            return ft.Column([
                self.header("النظام الذكي", ft.Icons.PSYCHOLOGY), info, auto,
                ft.FilledButton("مزامنة الآن", icon=ft.Icons.SYNC, on_click=lambda e: self.smart_sync(), style=ft.ButtonStyle(bgcolor=ACCENT, padding=14)),
                muted("الجدولة بتشتغل والتطبيق مفتوح، ولو فات ميعاد وهو مقفول بيتنفذ أول ما تفتحه.", 11),
                ft.Container(height=10),
            ], spacing=12, scroll=ft.ScrollMode.AUTO)
        finally:
            c.close()

    def smart_sync(self):
        c = core.get_active_client()
        if not c:
            return

        def fn():
            try:
                ok = c.sync_history_usage()
                core.save_client(c)
                return ok, core.run_due_smart_on_sync(c), c.monthly_used
            finally:
                c.close()

        def done(r):
            ok, notes, mu = r if isinstance(r, tuple) and len(r) == 3 else (False, [], 0)
            n = f"✅ تمت المزامنة ({mu}/2000)" if ok else "⚠️ تعذر الوصول"
            if notes:
                n += "\n" + "\n".join(notes)
            self.toast(n, OK if ok else DANGER)
        self.run_task(["جاري المزامنة"], fn, done)

    # ============ الإحصائيات ============
    def view_stats(self):
        c = core.get_active_client()
        if not c:
            return ft.Column([self.header("إحصائياتي", ft.Icons.BAR_CHART), card(muted("سجّل دخولك الأول."), padding=20)])
        try:
            st = c.smart_info()

            def box(label, val, icon, color):
                return ft.Container(ft.Column([ft.Icon(icon, color=color), ft.Text(val, size=18, weight=ft.FontWeight.BOLD, color=TXT), muted(label, 11)],
                                              spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                    bgcolor=CARD, border=ft.border.all(0.8, BORDER), border_radius=R, padding=12, col={"xs": 6})
            hist = []
            for it in (getattr(self, "_history", None) or [])[:12]:
                ts = int(it.get("date", 0) or 0)
                debit = it.get("direction") == "DEBIT"
                t = _dt.datetime.fromtimestamp(ts / 1000.0, tz=core.EGYPT_TZ).strftime("%m-%d %H:%M") if ts else "--"
                hist.append(ft.Container(ft.Row([
                    ft.Icon(ft.Icons.ARROW_UPWARD if debit else ft.Icons.ARROW_DOWNWARD, color=DANGER if debit else OK, size=18),
                    ft.Column([ft.Text((it.get("description") or "").strip()[:40], size=13, color=TXT), muted(t, 11)], spacing=0, expand=True),
                    ft.Text(f"{'-' if debit else '+'}{int(it.get('amount', 0) or 0):,}", color=DANGER if debit else OK, weight=ft.FontWeight.BOLD),
                ]), padding=ft.padding.symmetric(8, 4), border=ft.border.only(bottom=ft.BorderSide(1, BORDER))))
            if not hist:
                hist = [muted("اضغط تحميل السجل لعرض آخر العمليات من سيرفر تويست.", 12)]
            return ft.Column([
                self.header("إحصائياتي", ft.Icons.BAR_CHART),
                ft.ResponsiveRow([
                    box("اليوم", f"{c.today_redeemed}w", ft.Icons.TODAY, ACCENT2),
                    box("هذا الأسبوع", f"{c.week_redeemed}w", ft.Icons.DATE_RANGE, ACCENT),
                    box("هذا الشهر", f"{c.month_redeemed}w", ft.Icons.CALENDAR_MONTH, GOLD),
                    box("الإجمالي", f"{c.total_redeemed:,}w", ft.Icons.EMOJI_EVENTS, OK),
                ], spacing=10, run_spacing=10),
                card(ft.Column([
                    ft.Row([title("المسحوب الشهري"), ft.Container(expand=True), ft.Text(f"{c.monthly_used}/2000", color=GOLD, weight=ft.FontWeight.BOLD)]),
                    ft.ProgressBar(value=min(1.0, c.monthly_used / 2000), color=GOLD, bgcolor=CARD2, bar_height=10, border_radius=8),
                    muted(f"الرصيد {c.balance:,} نقطة • تجديد الـ 2000 خلال {st['remaining_days']} يوم", 12),
                ], spacing=8)),
                card(ft.Column([
                    ft.Row([title("سجل تويست"), ft.Container(expand=True),
                            ft.TextButton("تحميل السجل", icon=ft.Icons.CLOUD_DOWNLOAD, on_click=lambda e: self.load_history())]),
                    *hist,
                ], spacing=4)),
                ft.Container(height=10),
            ], spacing=12, scroll=ft.ScrollMode.AUTO)
        finally:
            c.close()

    def load_history(self):
        c = core.get_active_client()
        if not c:
            return

        def fn():
            try:
                return c.fetch_history()
            finally:
                c.close()

        def done(h):
            self._history = h if isinstance(h, list) else []
            if not self._history:
                self.toast("📭 لا توجد عمليات على السيرفر")
        self.run_task(["جاري تحميل سجلك من تويست"], fn, done)

    # ============ المزيد: الإعدادات / قنوات المطور / سجل ============
    def view_more(self):
        log_text = "\n".join(core.LOG_LINES[-120:]) or "لا يوجد سجل بعد."
        telegram_links = [
            ("قناة C_8_G_8", "آخر أخبار وتحديثات التطبيق", "https://t.me/C_8_G_8"),
            ("قناة TEAM J.O.E", "قناة فريق التطوير", "https://t.me/TEAM_J_O_E"),
            ("المطور @J5_77", "الحساب الخاص بالمطور على تيليجرام", "https://t.me/J5_77"),
        ]
        telegram_tiles = [
            ft.ListTile(
                leading=ft.Container(ft.Icon(ft.Icons.SEND_ROUNDED, color="#29A9E8", size=21),
                                     bgcolor=ft.Colors.with_opacity(0.14, "#29A9E8"),
                                     border_radius=14, padding=10),
                title=ft.Text(label, color=TXT, weight=ft.FontWeight.W_600, size=14),
                subtitle=muted(description, 11),
                trailing=ft.Icon(ft.Icons.OPEN_IN_NEW, color=MUTED, size=18),
                on_click=lambda e, url=url: self.page.launch_url(url),
            )
            for label, description, url in telegram_links
        ]
        return ft.Column([
            self.header("الإعدادات والأدوات", ft.Icons.TUNE),
            card(ft.Column([
                ft.Row([ft.Icon(ft.Icons.SCHEDULE, color=ACCENT), ft.Text("تشغيل الجدولة التلقائية", color=TXT, expand=True),
                        ft.CupertinoSwitch(value=bool(core.get_setting("scheduler_on", True)), active_color=OK,
                                  on_change=lambda e: core.set_setting("scheduler_on", e.control.value))]),
                muted("بتراجع كل 30 ثانية: نبض الجلسة كل 40 دقيقة + التجميع والسحب في مواعيدهم لكل الحسابات.", 11),
            ])),
            card(ft.Column([
                ft.Row([ft.Icon(ft.Icons.SEND_ROUNDED, color="#29A9E8"), title("قنوات المطور", 16)]),
                muted("تابع القنوات أو تواصل مع المطور مباشرة عبر تيليجرام.", 12),
                *telegram_tiles,
            ], spacing=4)),
            card(ft.Column([
                ft.Row([title("سجل العمليات"), ft.Container(expand=True),
                        ft.IconButton(ft.Icons.REFRESH, on_click=lambda e: self.render()),
                        ft.IconButton(ft.Icons.DELETE_OUTLINE, on_click=lambda e: (core.LOG_LINES.clear(), self.render()))]),
                ft.Container(ft.Column([ft.Text(log_text, size=11, color=MUTED, selectable=True, font_family="monospace", text_align=ft.TextAlign.LEFT, rtl=False)],
                                       scroll=ft.ScrollMode.AUTO, auto_scroll=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), height=260, bgcolor=ft.Colors.with_opacity(0.35, "black"), border_radius=12, padding=10),
            ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
            ft.Container(height=10),
        ], spacing=12, scroll=ft.ScrollMode.AUTO)


def _blocked_screen(page: ft.Page, reason):
    page.title = "Twist Pro"
    page.rtl = True
    page.bgcolor = BG
    page.add(ft.Container(expand=True, alignment=ft.alignment.center, padding=30, content=ft.Column([
        ft.Icon(ft.Icons.GPP_BAD_ROUNDED, color=DANGER, size=72),
        ft.Text("تم إيقاف التطبيق", size=22, weight=ft.FontWeight.BOLD, color=TXT),
        ft.Text("توقيع النسخة دي مش مطابق للنسخة الأصلية، وممكن تكون معدّلة أو معاد توقيعها. "
                "نزّل النسخة الأصلية من قنوات المطور.", size=14, color=MUTED, text_align=ft.TextAlign.CENTER),
        ft.Text(f"({reason})", size=11, color=MUTED),
    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER, spacing=14)))
    page.update()


def main(page: ft.Page):
    from lib.integrity import verify_signature
    ok, reason = verify_signature()
    core.print(f"[integrity] {reason}")
    if not ok:
        _blocked_screen(page, reason)
        return
    TwistApp(page)


ft.app(target=main, assets_dir="assets")
