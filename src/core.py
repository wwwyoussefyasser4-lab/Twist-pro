# -*- coding: utf-8 -*-
"""
core.py — منطق تويست الأساسي منقول حرفياً من TWS_V9s.py
(TwistClient + الباقات + النظام الذكي + البروكسيات) بدون أي تعديل في طريقة الشغل.
تم استبدال قاعدة بيانات البوت (مستخدمين تليجرام) بتخزين محلي لمستخدم واحد على الموبايل.
"""
import os, re, glob, shutil, json, time, uuid, logging, calendar, random, threading, builtins
from datetime import datetime, timezone, timedelta
from urllib.parse import quote as url_quote
import requests
from requests.adapters import HTTPAdapter
from lib.security import PinnedHTTPSAdapter, decrypt_text, encrypt_text, is_encrypted

EGYPT_TZ = timezone(timedelta(hours=2))
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.WARNING)

# ============ LOG (بدل print الكونسول) ============
LOG_LINES = []
_log_lock = threading.Lock()
LOG_LISTENERS = []


def print(*args, **kwargs):  # noqa: A001 — نفس print الأصلي بس بيتسجل جوه التطبيق
    msg = " ".join(str(a) for a in args).strip()
    if not msg:
        return
    line = f"{datetime.now(EGYPT_TZ).strftime('%H:%M:%S')}  {msg}"
    with _log_lock:
        LOG_LINES.append(line)
        del LOG_LINES[:-400]
    try:
        builtins.print(line)
    except Exception:
        pass
    for cb in list(LOG_LISTENERS):
        try:
            cb(line)
        except Exception:
            pass


class _LogHandler(logging.Handler):
    def emit(self, record):
        print(f"[{record.levelname}] {record.getMessage()}")


logging.getLogger().addHandler(_LogHandler())

PACKAGES = {
    "1": {"units": 50, "cost": 200, "id": "EAND_50_UNITS_ID_9"},
    "2": {"units": 100, "cost": 400, "id": "EAND_100_UNITS_ID_10"},
    "3": {"units": 150, "cost": 600, "id": "EAND_150_UNITS_ID_11"},
    "4": {"units": 300, "cost": 1200, "id": "EAND_300_UNITS_ID_12"},
    "5": {"units": 500, "cost": 2000, "id": "EAND_500_UNITS_ID_13"},
    "6": {"units": 750, "cost": 3000, "id": "EAND_750_UNITS_ID_14"},
    "7": {"units": 1000, "cost": 4000, "id": "EAND_1000_UNITS_ID_15"},
}
STEPS = [50, 100, 150, 300, 500, 750, 1000]

DEVICE_POOLS = {
    "builds": [
        "AP3A.240905.015.A2", "AP1A.240405.002", "TP1A.220624.014", "UP1A.231005.007",
        "SP1A.210812.016", "RP1A.200720.011", "TP1A.220905.004", "UP1A.230801.001",
        "AP2A.240505.005", "SP2A.220505.002", "RQ3A.210805.001", "SQ1A.220205.002",
    ],
    "models": [
        "Infinix X6885", "Samsung SM-A156B", "Xiaomi 220333QNY", "OPPO CPH2557",
        "Realme RMX3630", "Huawei ELS-NX9", "Vivo V2230", "Tecno KL4",
        "Redmi 12C", "Moto G84", "Infinix X6819", "Samsung SM-A055F",
        "Xiaomi 23108RN04Y", "OPPO CPH2487", "Realme RMX3710", "Tecno CI6",
    ],
    "android": ["11", "12", "13", "14", "15"],
}

def gen_device():
    return {
        "build": random.choice(DEVICE_POOLS["builds"]),
        "tg_device_id": str(random.randint(10000000, 99999999)),
        "session_id": str(uuid.uuid4()),
        "ua": f"Twist-Mobile/11.2.10 (Android; {random.choice(DEVICE_POOLS['android'])}; {random.choice(DEVICE_POOLS['models'])}; music; ar-EG)",
    }


def egypt_now():
    return datetime.now(EGYPT_TZ)


def now_month():
    return egypt_now().strftime("%Y-%m")


def now_day():
    return egypt_now().strftime("%Y-%m-%d")


def now_week():
    i = egypt_now().isocalendar()
    return f"{i[0]}-{i[1]:02d}"


def format_elapsed_arabic(seconds):
    sec = max(0, int(seconds or 0))
    if sec < 60:
        return f"{sec} ثانية"
    mins = sec // 60
    if mins < 60:
        return f"{mins} دقيقة"
    hours = mins // 60
    rem_m = mins % 60
    if hours < 24:
        return f"{hours} ساعة و {rem_m} دقيقة" if rem_m else f"{hours} ساعة"
    days = hours // 24
    rem_h = hours % 24
    return f"{days} يوم و {rem_h} ساعة" if rem_h else f"{days} يوم"



# ============ التخزين المحلي ============
def _data_dir():
    d = os.getenv("FLET_APP_STORAGE_DATA") or os.path.join(os.path.expanduser("~"), ".twist_app")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = os.getcwd()
    return d


DB_FILE = os.path.join(_data_dir(), "twist_data.json")
db_lock = threading.RLock()
DEFAULT_DB = {
    "accounts": {},
    "active_phone": None,
    "phone_stats": {},
    "settings": {
        "proxies": [],
        "auto_clean_proxies": True,
        "last_proxy_clean_ts": 0,
        "auto_collect_time": "08:00",
        "scheduler_on": True,
    },
}


def save_db(data=None):
    with db_lock:
        target = data if data is not None else DB
        try:
            tmp = f"{DB_FILE}.{threading.get_ident()}.tmp"
            snapshot = encrypt_text(json.dumps(target, ensure_ascii=False, indent=2))
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(snapshot)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, DB_FILE)
        except Exception as e:
            logging.warning(f"save_db: {e}")


def _normalize_db(data):
    base = json.loads(json.dumps(DEFAULT_DB))
    if not isinstance(data, dict):
        return base
    # استيراد ملف bot_data.json القديم من البوت: ناخد كل الحسابات من كل المستخدمين
    if "users" in data and "accounts" not in data:
        accs = {}
        for _uid, ud in (data.get("users") or {}).items():
            for ph, acc in (ud.get("accounts") or {}).items():
                if isinstance(acc, dict):
                    accs[ph] = acc
        base["accounts"] = accs
        base["active_phone"] = next(iter(accs), None)
        base["phone_stats"] = data.get("phone_stats") or {}
        s = data.get("settings") or {}
        for k in ("proxies", "auto_clean_proxies", "auto_collect_time"):
            if k in s:
                base["settings"][k] = s[k]
        return base
    for k, v in base.items():
        data.setdefault(k, v)
    for k, v in base["settings"].items():
        data["settings"].setdefault(k, v)
    if not isinstance(data.get("accounts"), dict):
        data["accounts"] = {}
    return data


def load_db():
    with db_lock:
        if not os.path.exists(DB_FILE):
            d = json.loads(json.dumps(DEFAULT_DB))
            save_db(d)
            return d
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                raw = f.read()
            if is_encrypted(raw):
                return _normalize_db(json.loads(decrypt_text(raw)))
            # One-time migration: rewrite legacy plaintext in-place using the
            # authenticated encrypted format; no plaintext backup is retained.
            migrated = _normalize_db(json.loads(raw))
            save_db(migrated)
            return migrated
        except Exception as e:
            logging.warning(f"load_db: {e}")
            # لا نكتب فوق ملف الحسابات لو فشلت قراءته: نحتفظ بنسخة منه عشان الجلسات ما تضيعش
            try:
                keep = f"{DB_FILE}.unreadable.{int(time.time())}"
                shutil.copy2(DB_FILE, keep)
                olds = sorted(glob.glob(f"{DB_FILE}.unreadable.*"))
                for old in olds[:-3]:
                    os.remove(old)
            except Exception:
                pass
            return json.loads(json.dumps(DEFAULT_DB))


DB = load_db()


def export_db_json():
    with db_lock:
        return json.dumps(DB, ensure_ascii=False, indent=2)


def import_db_json(raw):
    global DB
    data = _normalize_db(json.loads(raw))
    with db_lock:
        DB.clear()
        DB.update(data)
        save_db(DB)
    return len(DB["accounts"])

def get_proxies():
    # البروكسي اتشال من التطبيق: كل الطلبات بتروح مباشرة من نت الموبايل
    return []
    with db_lock:
        pl = DB["settings"].get("proxies")
        return [str(x).strip() for x in pl if str(x).strip()] if isinstance(pl, list) else []


def format_proxy_dict(proxy_str):
    if not proxy_str:
        return None
    p = proxy_str.strip()
    if "://" not in p:
        p = f"http://{p}"
    return {"http": p, "https": p}


def progress_bar(used, total=2000, length=10):
    r = min(1.0, max(0.0, used / total))
    f = int(round(length * r))
    return f"〔{'▓' * f}{'░' * (length - f)}〕 {int(round(r * 100))}%"


def parse_hhmm(raw):
    raw = raw.strip().replace("：", ":")
    if ":" not in raw:
        if raw.isdigit() and 0 <= int(raw) <= 23:
            return f"{int(raw):02d}:00"
        return None
    p = raw.split(":")
    if len(p) != 2 or not p[0].isdigit() or not p[1].isdigit():
        return None
    h, m = int(p[0]), int(p[1])
    return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m <= 59 else None


def test_and_clean_proxies(remove_dead=True, max_latency_ms=4000):
    ps = get_proxies()
    if not ps:
        return [], [], 0
    url = f"{TwistClient.BASE}/user/loyalty/balance/details"
    alive = []
    dead = []
    for p in ps:
        variants = [p] if "://" in p else [f"http://{p}", f"socks5://{p}"]
        ok_item = None
        for pu in variants:
            try:
                t0 = time.time()
                r = requests.get(
                    url,
                    proxies={"http": pu, "https": pu},
                    headers={"user-agent": "Twist-Mobile/11.2.10", "accept": "application/json"},
                    timeout=3.5,
                    verify=True,
                    allow_redirects=False,
                )
                ms = int((time.time() - t0) * 1000)
                if r.status_code in (200, 201, 400, 401, 404, 422, 429) and ms <= max_latency_ms:
                    ok_item = (p, pu, ms, r.status_code)
                    break
            except Exception:
                continue
        if ok_item:
            alive.append(ok_item)
        else:
            dead.append(p)

    removed_count = 0
    if remove_dead and dead:
        with db_lock:
            alive_raw = {x[0] for x in alive}
            cur = get_proxies()
            new_list = [x for x in cur if x in alive_raw]
            removed_count = max(0, len(cur) - len(new_list))
            DB["settings"]["proxies"] = new_list
            save_db(DB)
    return alive, dead, removed_count


class TwistClient:
    BASE = "https://api.twistmena.com/music"
    # تقليل الفاصل أكثر من ذلك يجعل API يرد بـ429 ويوقف بقية المهام.
    COLLECT_COOLDOWN_SEC = 180
    REDEEM_COOLDOWN_SEC = 60
    MAX_RETRY_AFTER_SEC = 120
    COLLECT_SUCCESS_CODES = (200, 201, 202, 204)

    def __init__(self, data=None):
        data = data or {}
        self._http = requests.Session()
        adapter = PinnedHTTPSAdapter(pool_connections=10, pool_maxsize=15)
        self._http.mount("https://", adapter)
        self._http.trust_env = False
        self._recovering_transport = False

        self.phone = data.get("phone")
        self.token = data.get("token")
        self.access_token = data.get("access_token")
        self.tg_token = data.get("tg_token")
        self.refresh_token = data.get("refresh_token")
        self.balance = int(data.get("balance", 0) or 0)
        # انتهاء محفوظ سابقًا قد يكون بسبب انقطاع مؤقت؛ أعد فحص أي حساب لديه توكن.
        self.session_expired = bool(data.get("session_expired", False))
        if self.token or self.tg_token:
            self.session_expired = False
        self.session_alerted = bool(data.get("session_alerted", False))
        now_ts = int(time.time())
        self.created_ts = int(data.get("created_ts", 0) or 0)
        self.last_keepalive_ts = int(data.get("last_keepalive_ts", 0) or 0)
        if not self.created_ts and (self.token or self.tg_token):
            self.created_ts = self.last_keepalive_ts or now_ts

        with db_lock:
            saved = dict(DB["phone_stats"].get(self.phone, {})) if self.phone else {}
            default_ac_time = DB["settings"].get("auto_collect_time", "08:00")

        self.collect_cooldown_until = int(
            data.get("collect_cooldown_until", saved.get("collect_cooldown_until", 0)) or 0
        )
        self.redeem_cooldown_until = int(
            data.get("redeem_cooldown_until", saved.get("redeem_cooldown_until", 0)) or 0
        )

        self.last_month = data.get("last_month") or saved.get("last_month", now_month())
        self.monthly_used = int(data.get("monthly_used", saved.get("monthly_used", 0)) or 0)
        self.last_day = data.get("last_day") or saved.get("last_day", now_day())
        self.daily_used = int(data.get("daily_used", saved.get("daily_used", 0)) or 0)

        self.total_redeemed = int(data.get("total_redeemed", saved.get("total_redeemed", 0)) or 0)
        self.last_redeemed_month = data.get("last_redeemed_month") or saved.get("last_redeemed_month", "")
        self.month_redeemed = int(data.get("month_redeemed", saved.get("month_redeemed", 0)) or 0)
        self.last_redeemed_week = data.get("last_redeemed_week") or saved.get("last_redeemed_week", "")
        self.week_redeemed = int(data.get("week_redeemed", saved.get("week_redeemed", 0)) or 0)
        self.last_redeemed_day = data.get("last_redeemed_day") or saved.get("last_redeemed_day", "")
        self.today_redeemed = int(data.get("today_redeemed", saved.get("today_redeemed", 0)) or 0)
        self.limit_warned = bool(data.get("limit_warned", saved.get("limit_warned", False)))
        self.history = []

        cm, cd, cw = now_month(), now_day(), now_week()
        if self.last_month != cm:
            self.last_month = cm
            self.monthly_used = 0
            self.daily_used = 0
            self.limit_warned = False
        if self.last_day != cd:
            self.last_day = cd
            self.daily_used = 0
        if self.last_redeemed_month != cm:
            self.last_redeemed_month = cm
            self.month_redeemed = 0
        if self.last_redeemed_week != cw:
            self.last_redeemed_week = cw
            self.week_redeemed = 0
        if self.last_redeemed_day != cd:
            self.last_redeemed_day = cd
            self.today_redeemed = 0

        self.smart_lock = bool(data.get("smart_lock", saved.get("smart_lock", False)))
        self.custom_daily_limit = int(data.get("custom_daily_limit", saved.get("custom_daily_limit", 0)) or 0)
        self.auto_collect = bool(data.get("auto_collect", saved.get("auto_collect", False)))
        self.auto_collect_time = data.get("auto_collect_time") or saved.get("auto_collect_time") or default_ac_time
        self.last_auto_collect_day = data.get("last_auto_collect_day") or saved.get("last_auto_collect_day", "")
        self.auto_redeem_on = bool(data.get("auto_redeem_on", saved.get("auto_redeem_on", False)))
        self.auto_redeem_pkg = str(data.get("auto_redeem_pkg") or saved.get("auto_redeem_pkg", "1"))
        if self.auto_redeem_pkg not in PACKAGES:
            self.auto_redeem_pkg = "1"
        self.auto_redeem_time = data.get("auto_redeem_time") or saved.get("auto_redeem_time", "09:00")
        self.last_auto_redeem_day = data.get("last_auto_redeem_day") or saved.get("last_auto_redeem_day", "")

        dev = gen_device()
        self.device_id = data.get("device_id") or dev["build"]
        self.tg_device_id = str(data.get("tg_device_id") or dev["tg_device_id"])
        self.session_id = data.get("session_id") or dev["session_id"]
        self.user_agent = data.get("user_agent") or dev["ua"]

    def close(self):
        try:
            self._http.close()
        except Exception:
            pass

    def collect_cooldown_left(self):
        return max(0, int(self.collect_cooldown_until or 0) - int(time.time()))

    def redeem_cooldown_left(self):
        return max(0, int(self.redeem_cooldown_until or 0) - int(time.time()))

    @staticmethod
    def _collect_rate_limit_msg(seconds_left):
        wait_txt = format_elapsed_arabic(seconds_left) if seconds_left > 0 else "دقائق قليلة"
        return (
            "⏳ <b>ضغط مؤقت على السيرفر</b>\n"
            "المهام لسه موجودة، بس السيرفر طالب نهدّي شوية قبل المحاولة الجاية.\n"
            f"💡 <i>جرب تاني بعد <code>{wait_txt}</code> ✨</i>"
        )

    @staticmethod
    def _redeem_cooldown_msg(seconds_left):
        sec = max(1, int(seconds_left))
        return (
            "⏳ <b>مهلة أمان بعد السحب</b>\n"
            "تم السحب من هذا الحساب منذ لحظات.\n"
            f"💡 <i>يمكنك السحب مرة أخرى بعد <code>{sec}</code> ثانية ✨</i>"
        )

    def sync_stats(self):
        if not self.phone:
            return
        with db_lock:
            DB["phone_stats"][self.phone] = {
                "last_month": self.last_month, "monthly_used": self.monthly_used,
                "last_day": self.last_day, "daily_used": self.daily_used,
                "total_redeemed": self.total_redeemed, "last_redeemed_month": self.last_redeemed_month,
                "month_redeemed": self.month_redeemed, "last_redeemed_week": self.last_redeemed_week,
                "week_redeemed": self.week_redeemed, "last_redeemed_day": self.last_redeemed_day,
                "today_redeemed": self.today_redeemed, "limit_warned": self.limit_warned,
                "collect_cooldown_until": self.collect_cooldown_until,
                "redeem_cooldown_until": self.redeem_cooldown_until,
                "smart_lock": self.smart_lock, "custom_daily_limit": self.custom_daily_limit,
                "auto_collect": self.auto_collect, "auto_collect_time": self.auto_collect_time,
                "last_auto_collect_day": self.last_auto_collect_day,
                "auto_redeem_on": self.auto_redeem_on, "auto_redeem_pkg": self.auto_redeem_pkg,
                "auto_redeem_time": self.auto_redeem_time, "last_auto_redeem_day": self.last_auto_redeem_day,
            }

    def get_headers(self, auth=True):
        h = {
            "user-agent": self.user_agent, "app_version": "11.2.10", "appversion": "11.2.10",
            "channel": "mobileapp", "platform": "android", "accept": "application/json",
            "accept-language": "ar", "content-type": "application/json",
            "tgdeviceid": self.tg_device_id, "device_token": "",
            "device_id": self.device_id, "sessionid": self.session_id,
        }
        if not auth:
            return h
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        if self.access_token:
            h["access-token"] = self.access_token
        if self.tg_token:
            h["tg-token"] = self.tg_token
        if self.refresh_token:
            h["tg-refresh-token"] = self.refresh_token
        return h

    def req(self, method, ep, payload=None, timeout=15, auth=True):
        """يرسل الطلب، ويجرب استرجاع هوية النقل قبل إعلان رفض الجلسة.

        بعض جلسات Twist تظل صالحة أيامًا لكن sessionid المحلي القديم يتوقف
        عن القبول. نعيد إنشاء sessionid فقط ونحافظ على التوكنات، ثم نعيد
        الطلب مرة واحدة. لا يتم اعتبار الجلسة منتهية من هنا؛ المسارات
        الأساسية هي التي تؤكد الرفض النهائي.
        """
        res = self._req_once(method, ep, payload, timeout, auth)
        if not auth:
            return res
        retries = ((401, 2), (403, 1))
        for code, times in retries:
            for n in range(times):
                if res is None or res.status_code != code:
                    break
                time.sleep(1.2 * (n + 1))
                nxt = self._req_once(method, ep, payload, timeout, auth)
                if nxt is None:
                    break
                res = nxt
        if (
            res is not None
            and res.status_code in (401, 403)
            and not self._recovering_transport
        ):
            self._recovering_transport = True
            old_session_id = self.session_id
            try:
                self.session_id = str(uuid.uuid4())
                time.sleep(0.8)
                recovered = self._req_once(method, ep, payload, timeout, auth)
                if recovered is not None and recovered.status_code not in (401, 403):
                    logging.info("session transport recovered for %s", ep)
                    return recovered
            except Exception as e:
                logging.warning(f"session transport recovery: {e}")
            finally:
                self._recovering_transport = False
            # احتفظ بالـsessionid الجديد حتى لو ظل السيرفر رافضًا؛ قد يقبله
            # طلب لاحق بعد انتهاء الرفض المؤقت.
            if self.session_id == old_session_id:
                self.session_id = str(uuid.uuid4())
        return res

    def _req_once(self, method, ep, payload=None, timeout=15, auth=True):
        url = f"{self.BASE}{ep}"
        proxies_list = get_proxies()
        candidates = []
        if proxies_list:
            sampled = random.sample(proxies_list, min(len(proxies_list), 2))
            candidates.extend([format_proxy_dict(p) for p in sampled])
        candidates.append(None)

        hdrs = self.get_headers(auth=auth)
        for idx, px in enumerate(candidates):
            attempts = 2 if px is None and idx == len(candidates) - 1 else 1
            for _ in range(attempts):
                try:
                    if method == "GET":
                        return self._http.get(
                            url, headers=hdrs, proxies=px,
                            timeout=(4, timeout), verify=True, allow_redirects=False
                        )
                    return self._http.post(
                        url, json=payload, headers=hdrs, proxies=px,
                        timeout=(4, timeout), verify=True, allow_redirects=False
                    )
                except requests.exceptions.ReadTimeout as e:
                    logging.warning(f"req {ep} timeout (proxy={bool(px)}): {e}")
                    if attempts > 1:
                        time.sleep(0.4)
                        continue
                except Exception as e:
                    logging.warning(f"req {ep} (proxy={bool(px)}): {e}")
                    break
        return None

    def device_fields(self):
        return {"device_id": self.device_id, "tg_device_id": self.tg_device_id,
                "session_id": self.session_id, "user_agent": self.user_agent}

    def apply_device_fields(self, dev):
        for k in ("device_id", "tg_device_id", "session_id", "user_agent"):
            if dev.get(k):
                setattr(self, k, dev[k])

    def clean_phone(self, phone):
        phone = phone.strip().replace(" ", "").replace("+", "")
        if phone.startswith("0"):
            return "20" + phone[1:]
        if phone.startswith("20"):
            return phone
        return "20" + phone

    def send_otp(self, phone):
        self.phone = self.clean_phone(phone)
        # جلسة دخول جديدة نظيفة زي التطبيق الرسمي: sessionid جديد ومن غير التوكنات القديمة المنتهية
        self.session_id = str(uuid.uuid4())
        try:
            r = self.req("POST", "/Dlogin/sendCode", {"dial": self.phone}, timeout=12, auth=False)
            if r is not None:
                print(f"[login] sendCode -> {r.status_code}")
            return r is not None and r.status_code == 200
        except Exception:
            return False

    @staticmethod
    def _pick(d, *keys):
        if not isinstance(d, dict):
            return None
        for k in keys:
            v = d.get(k)
            if v:
                return v
        for nest in ("data", "result", "user", "tokens"):
            sub = d.get(nest)
            if isinstance(sub, dict):
                v = TwistClient._pick(sub, *keys)
                if v:
                    return v
        return None

    def verify_otp(self, code):
        try:
            res = self.req("POST", "/Dlogin/verify", {
                "dial": self.phone, "verifyCode": str(code).strip(),
                "socialServiceName": "", "socialServiceToken": "",
            }, timeout=12, auth=False)
            if res is None:
                return False
            print(f"[login] verify -> {res.status_code}")
            if res.status_code != 200:
                return False
            d = res.json()
            new_token = self._pick(d, "token", "accessToken", "access_token")
            if not new_token:
                keys = list(d.keys()) if isinstance(d, dict) else type(d).__name__
                print(f"[login] verify: no token in response, keys={keys}")
                return False
            # استبدال كامل للتوكنات (مفيش أي توكن قديم يفضل)
            self.token = self._pick(d, "token") or new_token
            self.access_token = self._pick(d, "accessToken", "access_token")
            self.tg_token = self._pick(d, "tgToken", "tg_token")
            self.refresh_token = self._pick(d, "refreshToken", "tgRefreshToken", "refresh_token")
            tgd = self._pick(d, "tgDeviceId", "tg_device_id")
            if tgd:
                self.tg_device_id = str(tgd)
            sid = self._pick(d, "sessionId", "sessionid", "session_id")
            if sid:
                self.session_id = str(sid)
            now_ts = int(time.time())
            self.created_ts = now_ts
            self.last_keepalive_ts = now_ts
            self.session_expired = False
            self.session_alerted = False
            # تفعيل الجلسة بنفس الطلبات اللي التطبيق الرسمي بيعملها بعد الدخول
            for ep in ("/featureFlags/authed", "/user/loyalty/balance/details", "/user/loyalty/achievements/v2"):
                try:
                    r = self.req("GET", ep, timeout=8)
                    print(f"[login] warmup {ep} -> {r.status_code if r is not None else 'none'}")
                except Exception:
                    pass
            self.refresh_balance_only()
            if self.session_expired:
                print("[login] warning: server still rejects new session (401/403)")
            return True
        except Exception as e:
            logging.warning(f"verify_otp: {e}")
            return False

    def keep_alive(self):
        if not self.token and not self.tg_token:
            self.session_expired = True
            return False
        try:
            res = self.req("GET", "/featureFlags/authed", timeout=8)
            if res is not None and res.status_code == 200:
                self.session_expired = False
                self.session_alerted = False
                return True
            if res is not None and res.status_code in (401, 403):
                # لا نعتبر الجلسة منتهية من فشل endpoint النبضة وحده.
                # بعض إصدارات API قد ترفض featureFlags/authed رغم أن التوكن
                # ما زال صالحًا لمسارات الحساب الأساسية. نؤكد الحالة من
                # endpoint الرصيد قبل إيقاف الحساب محليًا.
                check = self.req("GET", "/user/loyalty/balance/details", timeout=8)
                if check is not None and check.status_code == 200:
                    try:
                        self.balance = int(check.json().get("balance", self.balance) or 0)
                    except (TypeError, ValueError, AttributeError):
                        pass
                    self.session_expired = False
                    self.session_alerted = False
                    return True
                if check is not None and check.status_code in (401, 403):
                    self.session_expired = True
                return False
        except Exception as e:
            logging.warning(f"keep_alive: {e}")
        return False

    def inspect_session(self):
        now_ts = int(time.time())
        age_str = format_elapsed_arabic(now_ts - self.created_ts) if self.created_ts > 0 else "غير مسجل"
        ka_str = format_elapsed_arabic(now_ts - self.last_keepalive_ts) if self.last_keepalive_ts > 0 else "لم يُختبر بعد"
        has_main = bool(self.token)
        has_tg = bool(self.tg_token)

        if not has_main and not has_tg:
            self.session_expired = True
            return (
                f"╭───〔 🔍 <b>فـحـص الـجـلـسـة</b> 〕───╮\n\n"
                f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
                f"🔴 <b>الـحـالـة:</b> <b>منتهية / غير مكتملة</b>\n"
                f"⏳ <b>الـمـتـبـقـي الـمـؤكـد:</b> <code>0</code> (تحتاج تجديد جلسة)\n<blockquote>"
                f"🔑 <b>التوكن الأساسي:</b> ❌ مفقود\n"
                f"🎟️ <b>توكن الجلسة (TG):</b> ❌ مفقود\n"
                f"🕒 <b>عمر الجلسة المسجل:</b> <code>{age_str}</code></blockquote>\n"
                f"━━━━━━━━━━━━━━━\n"
                f"💡 <i>اضغط (تجديد الجلسة) لإرسال كود OTP فوراً مع الحفاظ على إعداداتك.</i>"
            )

        alive_flag = self.keep_alive()
        bal_ok = False
        bal_code = None
        try:
            res = self.req("GET", "/user/loyalty/balance/details", timeout=8)
            if res is not None:
                bal_code = res.status_code
                if res.status_code == 200:
                    self.balance = int(res.json().get("balance", self.balance) or 0)
                    self.session_expired = False
                    self.session_alerted = False
                    bal_ok = True
                elif res.status_code in (401, 403):
                    self.session_expired = True
        except Exception as e:
            logging.warning(f"inspect_session balance: {e}")

        if alive_flag or bal_ok:
            self.last_keepalive_ts = now_ts
            status_line = "🟢 <b>نشطة وشغالة الآن (صلاحية الاتصال والسحب)</b>"
            rem_note = "<i>لا يوجد وقت انتهاء ثابت من السيرفر؛ وتوافر المهام يُقاس من مسار المهام نفسه.</i>"
        elif self.session_expired or bal_code in (401, 403):
            status_line = "🔴 <b>منتهية الصلاحية</b>"
            rem_note = "<code>0</code> — <i>الجلسة مرفوضة من السيرفر (401/403) ويمكن تجديدها فوراً.</i>"
        else:
            status_line = "🟡 <b>تعذر التحقق الفوري (مشكلة اتصال مؤقتة)</b>"
            rem_note = "<i>لم يرد السيرفر بوضوح الآن؛ قد تكون الجلسة شغالة أو هناك ضغط شبكة/بروكسي.</i>"

        return (
            f"╭───〔 🔍 <b>فـحـص الـجـلـسـة</b> 〕───╮\n\n"
            f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
            f"📡 <b>الـحـالـة:</b> {status_line}\n"
            f"⏳ <b>الـمـتـبـقـي:</b> {rem_note}\n<blockquote>"
            f"🔑 <b>التوكن الأساسي:</b> {'✅ متوفر' if has_main else '❌ غير متوفر'}\n"
            f"🎟️ <b>توكن الجلسة:</b> {'✅ متوفر' if has_tg else '❌ غير متوفر'}\n"
            f"🕒 <b>عمر الجلسة المسجل:</b> <code>{age_str}</code>\n"
            f"💓 <b>آخر فحص/نبض:</b> منذ <code>{ka_str}</code>\n"
            f"💎 <b>الرصيد الحالي:</b> <code>{self.balance:,}</code> نقطة</blockquote>"
        )

    def inspect_tasks(self):
        if not self.token:
            return (
                f"╭───〔 🎯 <b>فـحـص الـمـهـام</b> 〕───╮\n\n"
                f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
                f"⚠️ <b>التوكن غير متوفر — سجل الدخول أولاً.</b>"
            )
        try:
            res = self.req("GET", "/user/loyalty/achievements/v2", timeout=8)
            if res is not None and res.status_code in (401, 403):
                self.session_expired = True
                return (
                    f"╭───〔 🎯 <b>فـحـص الـمـهـام</b> 〕───╮\n\n"
                    f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
                    f"🔑 <b>الجلسة محتاجة تجديد — جدّدها وحاول تاني.</b>"
                )
            if res is None or res.status_code != 200:
                return (
                    f"╭───〔 🎯 <b>فـحـص الـمـهـام</b> 〕───╮\n\n"
                    f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
                    f"⚠️ <b>تعذر جلب المهام دلوقتي. اتأكد من الاتصال وحاول تاني.</b>"
                )
            self.session_expired = False
            self.session_alerted = False
            data = res.json()

            total_badges = 0
            rewarded_cnt = 0
            pending_badges = 0
            pending_coins = 0

            for cat in data.get("badges", []):
                for t in cat.get("badges", []):
                    total_badges += 1
                    if t.get("rewarded"):
                        rewarded_cnt += 1
                    else:
                        pending_badges += 1
                        pending_coins += int(t.get("coins", 0) or 0)

            prog_lines = []
            claimable_milestones = 0
            for pr in data.get("progress", []):
                pid = pr.get("id", "PROG")
                cur = int(pr.get("progress", 0) or 0)
                slots_map = {
                    int(s.get("position")): str(s.get("state", "")).upper()
                    for s in (pr.get("slots") or [])
                    if isinstance(s, dict) and s.get("position") is not None
                }
                ms_map = pr.get("milestoneToCoins") or {}
                unclaimed_ready = 0
                for ms_k in ms_map.keys():
                    ms_num = int(ms_k)
                    if cur >= ms_num and slots_map.get(ms_num, "") != "CLAIMED":
                        unclaimed_ready += 1
                        claimable_milestones += 1
                if pid == "DAILY_CHECKIN":
                    prog_lines.append(f"• 📅 <b>Check-ins:</b> يوم <code>{cur}</code> • مكتسب: <code>{int(pr.get('earnedCoins', 0) or 0):,}</code>")
                elif pid == "STREAM_SONG":
                    next_ms = next((int(k) for k in sorted(ms_map.keys(), key=int) if int(k) > cur), None)
                    nxt_txt = f" (التالي عند <code>{next_ms}</code>)" if next_ms else ""
                    prog_lines.append(f"• 🎧 <b>Streams:</b> <code>{cur}</code> أغنية{nxt_txt}")
                else:
                    prog_lines.append(f"• 📈 <b>{pid}:</b> <code>{cur}</code>")
                if unclaimed_ready:
                    prog_lines.append(f"  └─ ✨ مراحل جاهزة: <code>{unclaimed_ready}</code>")

            prog_block = "\n".join(prog_lines) if prog_lines else "• لا توجد عدادات تقدم"
            return (
                f"╭───〔 🎯 <b>فـحـص الـمـهـام</b> 〕───╮\n\n"
                f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
                f"📌 <b>الـحـالـة:</b> <code>{pending_badges}</code> مهمة نشاط غير منجزة من أصل <code>{total_badges}</code>\n<blockquote>"
                f"✅ <b>مهام مستلمة:</b> <code>{rewarded_cnt}</code>\n"
                f"🎯 <b>مهام نشاط متبقية:</b> <code>{pending_badges}</code> (<code>+{pending_coins:,}</code>)\n"
                f"🏆 <b>مراحل progress جاهزة:</b> <code>{claimable_milestones}</code></blockquote>\n"
                f"<b>📊 عدادات التقدم:</b>\n<blockquote>{prog_block}</blockquote>"
            )
        except Exception as e:
            logging.warning(f"inspect_tasks: {e}")
            return (
                f"╭───〔 🎯 <b>فـحـص الـمـهـام</b> 〕───╮\n\n"
                f"📱 <b>الـرقـم:</b> <code>{self.phone}</code>\n"
                f"⚠️ <b>حصلت مشكلة مؤقتة أثناء فحص المهام. حاول تاني.</b>"
            )

    @staticmethod
    def _extract_redeemed_units(item):
        desc = str(item.get("description", ""))
        m = re.search(r"(\d+)\s*(?:وحدة|وحدات|unit|units|mb|ميجا)", desc, re.IGNORECASE)
        if m:
            val = int(m.group(1))
            if val in STEPS or val <= 2000:
                return val
        amt = int(item.get("amount", 0) or 0)
        if amt > 0:
            return amt // 4
        m2 = re.search(r"(\d+)", desc)
        return int(m2.group(1)) if m2 else 0

    def sync_history_usage(self, min_monthly=0, min_daily=0):
        if not self.token:
            return False
        try:
            ref = egypt_now()
            cym = (ref.year, ref.month)
            cymd = (ref.year, ref.month, ref.day)
            mu = du = 0
            pt = None
            seen = set()
            ok = False

            for _ in range(60):
                ep = (
                    "/user/loyalty/history?paginationToken"
                    if not pt
                    else f"/user/loyalty/history?paginationToken={url_quote(str(pt), safe='')}"
                )
                res = self.req("GET", ep, timeout=10)
                if res is None or res.status_code != 200:
                    break
                ok = True
                body = res.json()
                items = body.get("data", [])
                if not items:
                    break
                if not self.history:
                    self.history = items[:12]

                older = False
                for it in items:
                    ts = int(it.get("date", 0) or 0)
                    if not ts:
                        continue
                    dt = datetime.fromtimestamp(ts / 1000.0, tz=EGYPT_TZ)
                    if (dt.year, dt.month) < cym:
                        older = True
                        break
                    if (dt.year, dt.month) != cym:
                        continue
                    if it.get("type") == "REDEMPTION" and it.get("direction") == "DEBIT":
                        u = self._extract_redeemed_units(it)
                        mu += u
                        if (dt.year, dt.month, dt.day) == cymd:
                            du += u

                pt = body.get("paginationTokens")
                if older or not pt or pt in seen:
                    break
                seen.add(pt)

            if not ok:
                return False

            self.last_month = ref.strftime("%Y-%m")
            self.last_day = ref.strftime("%Y-%m-%d")
            self.monthly_used = min(2000, max(mu, min_monthly))
            self.daily_used = max(du, min_daily)
            return True
        except Exception as e:
            logging.warning(f"sync_history_usage: {e}")
            return False

    def fetch_history(self):
        res = self.req("GET", "/user/loyalty/history?paginationToken", timeout=8)
        if res is not None and res.status_code == 200:
            self.history = res.json().get("data", [])[:12]
        return self.history

    def refresh_balance_only(self):
        if not self.token:
            return False
        try:
            res = self.req("GET", "/user/loyalty/balance/details", timeout=8)
            if res is not None and res.status_code == 200:
                self.balance = int(res.json().get("balance", self.balance) or 0)
                self.session_expired = False
                self.session_alerted = False
                return True
            if res is not None and res.status_code in (401, 403):
                self.session_expired = True
        except Exception:
            pass
        return False

    def update_balance(self, min_monthly=0, min_daily=0, sync_history=True):
        if not self.token:
            return False
        expired = False
        try:
            res = self.req("GET", "/user/loyalty/balance/details", timeout=8)
            if res is not None and res.status_code == 200:
                self.balance = int(res.json().get("balance", 0) or 0)
                self.session_expired = False
                self.session_alerted = False
            elif res is not None and res.status_code in (401, 403):
                expired = True
        except Exception:
            pass
        if expired:
            self.session_expired = True
            return False
        if sync_history:
            self.sync_history_usage(min_monthly=min_monthly, min_daily=min_daily)
        return True

    @staticmethod
    def _retry_after(res, default=0):
        try:
            v = int(float(res.headers.get("Retry-After", "")))
            return max(1, min(v, TwistClient.MAX_RETRY_AFTER_SEC))
        except Exception:
            return default

    def _post_collect_action(self, ep, payload=None):
        r = self.req("POST", ep, payload=payload, timeout=10)
        sc = getattr(r, "status_code", None)
        if sc == 429:
            self._last_retry_after = self._retry_after(r, 0)
            time.sleep(min(max(2.5, self._last_retry_after), 6))
            r2 = self.req("POST", ep, payload=payload, timeout=10)
            sc2 = getattr(r2, "status_code", None)
            return r2, sc2, (sc2 == 429)
        return r, sc, False

    def collect_coins(self):
        if not self.token:
            return False, "سجّل دخولك الأول."

        cd_left = self.collect_cooldown_left()
        if cd_left > 0:
            print(f"[COLLECT][{self.phone}] Cooldown active ({cd_left}s left)")
            return True, self._collect_rate_limit_msg(cd_left)

        try:
            res = self.req("GET", "/user/loyalty/achievements/v2", timeout=10)
            if res is not None and res.status_code in (401, 403):
                self.session_expired = True
                return False, "🔑 <b>انتهت الجلسة!</b>\n<i>اضغط تجديد الجلسة أو أعد الدخول.</i>"
            if res is None or res.status_code != 200:
                print(f"[COLLECT][{self.phone}] Failed to fetch achievements: status={getattr(res, 'status_code', None)}")
                return False, "⚠️ تعذر جلب المهام دلوقتي. اتأكد من الاتصال وحاول تاني."

            self.session_expired = False
            self.session_alerted = False
            self.refresh_balance_only()
            old_bal = self.balance
            data = res.json()

            attempted = 0
            ok_cnt = 0
            fail_cnt = 0
            rate_limited = False
            stop_all = False

            print(f"\n[COLLECT][{self.phone}] --- Start collecting (start_bal={old_bal}) ---")

            for cat in data.get("badges", []):
                if stop_all:
                    break
                for t in cat.get("badges", []):
                    if t.get("rewarded"):
                        continue
                    tid = t.get("id")
                    if tid:
                        attempted += 1
                        r, sc, still_429 = self._post_collect_action(f"/loyalty/action/{tid}")
                        body = (r.text[:160].replace("\n", " ") if r is not None else "No response")
                        if sc in self.COLLECT_SUCCESS_CODES:
                            ok_cnt += 1
                            print(f"[BADGE OK] {tid} | status={sc} | resp={body}")
                        else:
                            fail_cnt += 1
                            print(f"[BADGE FAIL] {tid} | status={sc} | resp={body}")
                            if sc == 429 or still_429:
                                rate_limited = True
                                stop_all = True
                                print(f"[COLLECT][{self.phone}] Rate limit (429) hit -> stopping remaining badge attempts")
                                break
                        time.sleep(random.uniform(0.6, 1.2))

            for pr in data.get("progress", []):
                if stop_all:
                    break
                pid = pr.get("id")
                cur = int(pr.get("progress", 0) or 0)
                slots_map = {
                    int(s.get("position")): str(s.get("state", "")).upper()
                    for s in (pr.get("slots") or [])
                    if isinstance(s, dict) and s.get("position") is not None
                }
                for ms in (pr.get("milestoneToCoins") or {}).keys():
                    ms_num = int(ms)
                    if cur >= ms_num and slots_map.get(ms_num) != "CLAIMED":
                        attempted += 1
                        r, sc, still_429 = self._post_collect_action(f"/loyalty/action/{pid}", {"milestone": ms_num})
                        body = (r.text[:160].replace("\n", " ") if r is not None else "No response")
                        if sc in self.COLLECT_SUCCESS_CODES:
                            ok_cnt += 1
                            print(f"[MILESTONE OK] {pid} ({ms_num}) | status={sc} | resp={body}")
                        else:
                            fail_cnt += 1
                            print(f"[MILESTONE FAIL] {pid} ({ms_num}) | status={sc} | resp={body}")
                            if sc == 429 or still_429:
                                rate_limited = True
                                stop_all = True
                                print(f"[COLLECT][{self.phone}] Rate limit (429) hit -> stopping remaining milestone attempts")
                                break
                        time.sleep(random.uniform(0.6, 1.2))

            if rate_limited:
                wait = max(self.COLLECT_COOLDOWN_SEC, getattr(self, "_last_retry_after", 0) or 0)
                self.collect_cooldown_until = int(time.time()) + wait

            self.refresh_balance_only()
            real_gain = max(0, self.balance - old_bal)

            print(
                f"[COLLECT][{self.phone}] Summary: attempted={attempted}, ok={ok_cnt}, fail={fail_cnt}, "
                f"rate_limited={rate_limited}, old_bal={old_bal}, new_bal={self.balance}, gain={real_gain}\n"
            )

            if real_gain > 0:
                return True, f"🎉 <b>تم تجميع <code>+{real_gain:,}</code> كوينز بنجاح!</b>"

            if rate_limited:
                return True, self._collect_rate_limit_msg(self.collect_cooldown_left())

            return True, "✨ <b>لا توجد مهام جاهزة للتجميع حالياً.</b>"
        except Exception as e:
            logging.warning(f"collect_coins: {e}")
            return False, "⚠️ حصلت مشكلة اتصال مؤقتة. حاول تاني بعد شوية."

    def smart_info(self):
        n = egypt_now()
        dt = calendar.monthrange(n.year, n.month)[1]
        rd = max(1, (dt - n.day) + 1)
        ru = max(0, 2000 - self.monthly_used)
        ideal = ru // rd
        if self.custom_daily_limit > 0:
            cap = self.custom_daily_limit
        elif ru == 0:
            cap = 0
        else:
            cap = min(STEPS, key=lambda x: abs(x - max(50, ideal)))
        rt = max(0, cap - self.daily_used)
        best = None
        for pid in sorted(PACKAGES.keys(), key=lambda x: PACKAGES[x]["units"], reverse=True):
            p = PACKAGES[pid]
            if p["units"] <= ru and p["cost"] <= self.balance and p["units"] <= rt:
                best = pid
                break
        return {
            "remaining_days": rd, "remaining_units": ru, "ideal_daily": ideal,
            "active_daily_limit": cap, "remaining_today": rt, "suggested_pkg": best,
        }

    def redeem_pkg(self, pkg_id, bypass=False):
        if pkg_id not in PACKAGES:
            return False, "⚠️ <b>باقة غير صالحة.</b>"

        rc_left = self.redeem_cooldown_left()
        if rc_left > 0:
            return False, self._redeem_cooldown_msg(rc_left)

        p = PACKAGES[pkg_id]
        u = p["units"]
        c = p["cost"]
        if self.monthly_used + u > 2000:
            return False, f"⚠️ <b>تجاوزت الحد الشهري</b>\n📊 المتبقي: <code>{max(0, 2000 - self.monthly_used)}</code>."
        if self.smart_lock and not bypass:
            st = self.smart_info()
            if self.daily_used + u > st["active_daily_limit"]:
                return False, (
                    f"🛡️ <b>قفل الحماية وقف السحب!</b>\n"
                    f"• حصتك: <code>{st['active_daily_limit']}</code>\n"
                    f"• المتبقي: <code>{st['remaining_today']}</code>"
                )
        if self.balance < c:
            return False, f"⚠️ <b>كوينزك مش مكفية</b>\n• مطلوب: <code>{c}</code> | معاك: <code>{self.balance}</code>"
        try:
            res = self.req("POST", f"/loyalty/redeem/{p['id']}", timeout=12)
            if res is not None and res.status_code in (401, 403):
                self.session_expired = True
                return False, "🔑 <b>انتهت الجلسة!</b>\n<i>اضغط تجديد الجلسة أو أعد الدخول.</i>"
            if res is not None and res.status_code == 429:
                wait = max(self.REDEEM_COOLDOWN_SEC, self._retry_after(res, 0))
                self.redeem_cooldown_until = int(time.time()) + wait
                return False, self._redeem_cooldown_msg(wait)
            if res is not None and res.status_code in (200, 201):
                try:
                    body = res.json()
                    if isinstance(body, dict) and body.get("success") is False:
                        em = body.get("message") or body.get("error") or body.get("msg") or "فشل التحويل"
                        return False, f"⚠️ <b>فشل السحب</b>\n📄 <b>السبب:</b> <code>{em}</code>"
                except Exception:
                    pass
                self.session_expired = False
                self.session_alerted = False
                self.redeem_cooldown_until = int(time.time()) + self.REDEEM_COOLDOWN_SEC
                self.monthly_used = min(2000, self.monthly_used + u)
                self.daily_used += u
                self.total_redeemed += u
                self.month_redeemed += u
                self.week_redeemed += u
                self.today_redeemed += u
                self.balance = max(0, self.balance - c)
                self.refresh_balance_only()
                msg = f"✅ <b>تم تحويل {u} وحدة لخطك!</b>"
                if self.monthly_used >= 1600 and not self.limit_warned:
                    self.limit_warned = True
                    msg += f"\n\n⚠️ <b>تنبيه:</b> وصلت <code>{self.monthly_used}/2000</code>"
                return True, msg
            em = ""
            if res is not None:
                try:
                    b = res.json()
                    em = b.get("message") or b.get("error") or b.get("msg") or ""
                except Exception:
                    pass
            ex = f"\n📄 <b>السبب:</b> <code>{em}</code>" if em else ""
            return False, f"⚠️ <b>فشل السحب</b> (كود: {getattr(res, 'status_code', '?')}){ex}"
        except Exception as e:
            return False, f"⚠️ خطأ: {e}"

    def dump(self):
        return {
            "phone": self.phone, "token": self.token, "access_token": self.access_token,
            "tg_token": self.tg_token, "refresh_token": self.refresh_token, "balance": self.balance,
            "session_expired": self.session_expired, "session_alerted": self.session_alerted,
            "created_ts": self.created_ts, "last_keepalive_ts": self.last_keepalive_ts,
            "collect_cooldown_until": self.collect_cooldown_until,
            "redeem_cooldown_until": self.redeem_cooldown_until,
            "last_month": self.last_month, "monthly_used": self.monthly_used,
            "last_day": self.last_day, "daily_used": self.daily_used,
            "total_redeemed": self.total_redeemed, "last_redeemed_month": self.last_redeemed_month,
            "month_redeemed": self.month_redeemed, "last_redeemed_week": self.last_redeemed_week,
            "week_redeemed": self.week_redeemed, "last_redeemed_day": self.last_redeemed_day,
            "today_redeemed": self.today_redeemed, "limit_warned": self.limit_warned,
            "smart_lock": self.smart_lock, "custom_daily_limit": self.custom_daily_limit,
            "auto_collect": self.auto_collect, "auto_collect_time": self.auto_collect_time,
            "last_auto_collect_day": self.last_auto_collect_day,
            "auto_redeem_on": self.auto_redeem_on, "auto_redeem_pkg": self.auto_redeem_pkg,
            "auto_redeem_time": self.auto_redeem_time, "last_auto_redeem_day": self.last_auto_redeem_day,
            "device_id": self.device_id, "tg_device_id": self.tg_device_id,
            "session_id": self.session_id, "user_agent": self.user_agent,
        }



# ============ إدارة الحسابات (بديل get_active_client / save_client في البوت) ============
def list_phones():
    with db_lock:
        return list(DB["accounts"].keys())


def get_active_phone():
    with db_lock:
        accs = DB["accounts"]
        if not accs:
            return None
        a = DB.get("active_phone")
        if a not in accs:
            a = next(iter(accs.keys()))
            DB["active_phone"] = a
            save_db(DB)
        return a


def set_active_phone(phone):
    with db_lock:
        if phone in DB["accounts"]:
            DB["active_phone"] = phone
            save_db(DB)


def get_active_client():
    ph = get_active_phone()
    return get_account_client(ph) if ph else None


def get_account_client(phone):
    with db_lock:
        acc = DB["accounts"].get(phone)
        if not isinstance(acc, dict):
            return None
        return TwistClient(dict(acc))


def save_client(client, set_active=True):
    if not client.phone:
        return
    with db_lock:
        client.sync_stats()
        DB["accounts"][client.phone] = client.dump()
        if set_active or not DB.get("active_phone"):
            DB["active_phone"] = client.phone
        save_db(DB)


def drop_account(phone):
    with db_lock:
        DB["accounts"].pop(phone, None)
        if DB.get("active_phone") == phone:
            DB["active_phone"] = next(iter(DB["accounts"].keys()), None)
        save_db(DB)


def accounts_snapshot():
    with db_lock:
        return [(ph, dict(a)) for ph, a in DB["accounts"].items()]


def set_proxies(lst):
    with db_lock:
        DB["settings"]["proxies"] = [str(x).strip() for x in lst if str(x).strip()]
        save_db(DB)


def get_setting(k, default=None):
    with db_lock:
        return DB["settings"].get(k, default)


def set_setting(k, v):
    with db_lock:
        DB["settings"][k] = v
        save_db(DB)


def strip_html(s):
    s = re.sub(r"<br\s*/?>", "\n", str(s or ""))
    s = re.sub(r"</blockquote>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return s.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").strip()


def _find_auto_redeem_pkg(c):
    st = c.smart_info()
    for pid in sorted(PACKAGES.keys(), key=lambda x: PACKAGES[x]["units"], reverse=True):
        p = PACKAGES[pid]
        if c.balance >= p["cost"] and (c.monthly_used + p["units"] <= 2000):
            if c.smart_lock and p["units"] > st["remaining_today"]:
                continue
            return pid
    return None


def auto_redeem_block_reason(c):
    st = c.smart_info()
    if c.monthly_used + 50 > 2000:
        return f"وصلت للحد الشهري 2000 وحدة — يتجدد خلال {st['remaining_days']} يوم."
    if c.smart_lock and st["remaining_today"] < 50:
        return "قفل الحماية مانع السحب — حصتك اليومية مش مكفية للباقة."
    if c.balance < 200:
        return "رصيدك مش كفاية — أقل باقة محتاجة 200 كوينز."
    return "مفيش باقة مناسبة لحالتك حاليًا."


# ============ الجدولة (نفس scheduler_loop في البوت) ============
NOTIFY_LISTENERS = []
bulk_lock = threading.Lock()


def notify(title, body):
    print(f"[{title}] {strip_html(body)}")
    for cb in list(NOTIFY_LISTENERS):
        try:
            cb(title, strip_html(body))
        except Exception:
            pass


def handle_expired_session_alert(client):
    if client.session_expired and not client.session_alerted:
        client.session_alerted = True
        save_client(client, set_active=False)
        notify("انتهاء الجلسة", f"الرقم {client.phone}: انتهت الجلسة وتوقفت الجدولة عليه. جدّد الجلسة من شاشة الحسابات.")


def run_due_smart_on_sync(c):
    now = egypt_now()
    ch = now.strftime("%H:%M")
    td = now.strftime("%Y-%m-%d")
    notes = []
    changed = False
    if not c.session_expired and c.auto_collect and c.last_auto_collect_day != td and ch >= c.auto_collect_time:
        ob = c.balance
        ok, _ = c.collect_coins()
        if c.session_expired:
            handle_expired_session_alert(c)
        else:
            c.last_auto_collect_day = td
            changed = True
            gain = max(0, c.balance - ob)
            notes.append(f"🎁 تجميع فائت: +{gain} كوينز" if ok and gain > 0 else "🎁 فحص التجميع الفائت: تم")
    if not c.session_expired and c.auto_redeem_on and c.last_auto_redeem_day != td and ch >= c.auto_redeem_time:
        pkg = PACKAGES.get(c.auto_redeem_pkg, PACKAGES["1"])
        ok, msg = c.redeem_pkg(c.auto_redeem_pkg)
        if c.session_expired:
            handle_expired_session_alert(c)
        else:
            c.last_auto_redeem_day = td
            changed = True
            notes.append(f"⚡ سحب فائت: {pkg['units']}w" if ok else f"⚠️ سحب فائت ({pkg['units']}w): لم يكتمل")
    if changed:
        save_client(c, set_active=False)
    return notes


KEEPALIVE_INTERVAL_SEC = 2400


def scheduler_tick():
    now = egypt_now()
    ch = now.strftime("%H:%M")
    td = now.strftime("%Y-%m-%d")
    now_ts = int(time.time())

    with db_lock:
        auto_clean_px = bool(DB["settings"].get("auto_clean_proxies", True))
        last_px_ts = int(DB["settings"].get("last_proxy_clean_ts", 0) or 0)
        has_px = bool(DB["settings"].get("proxies"))
    if False and auto_clean_px and has_px and (now_ts - last_px_ts >= 21600):
        set_setting("last_proxy_clean_ts", now_ts)
        alive, dead, removed = test_and_clean_proxies(remove_dead=True)
        if removed > 0:
            notify("تنظيف البروكسيات", f"تم حذف {removed} بروكسي ميت، المتبقي {len(alive)}")

    for phone, acc in accounts_snapshot():
        c = TwistClient(acc)
        try:
            if c.session_expired:
                continue
            if now_ts - int(c.last_keepalive_ts or 0) >= KEEPALIVE_INTERVAL_SEC:
                if not c.keep_alive() and c.session_expired:
                    time.sleep(20)
                    c.keep_alive()
                c.last_keepalive_ts = now_ts
                save_client(c, set_active=False)
                if c.session_expired:
                    handle_expired_session_alert(c)
                    continue
                time.sleep(random.uniform(0.8, 1.8))

            if c.auto_collect and c.last_auto_collect_day != td and ch >= c.auto_collect_time:
                ob = c.balance
                ok, _ = c.collect_coins()
                if c.session_expired:
                    handle_expired_session_alert(c)
                    continue
                c.last_auto_collect_day = td
                save_client(c, set_active=False)
                gain = max(0, c.balance - ob)
                if ok and gain > 0:
                    notify("تجميع تلقائي", f"{phone} • +{gain} • الرصيد {c.balance:,}")
                time.sleep(random.uniform(1.0, 2.2))

            if c.auto_redeem_on and c.last_auto_redeem_day != td and ch >= c.auto_redeem_time:
                pkg = PACKAGES.get(c.auto_redeem_pkg, PACKAGES["1"])
                ok, msg = c.redeem_pkg(c.auto_redeem_pkg)
                if c.session_expired:
                    handle_expired_session_alert(c)
                    continue
                c.last_auto_redeem_day = td
                save_client(c, set_active=False)
                notify("سحب تلقائي" if ok else "تنبيه سحب", f"{phone} • {pkg['units']}w • {c.auto_redeem_time}\n{msg}")
                time.sleep(random.uniform(1.0, 2.2))
        except Exception as e:
            logging.warning(f"sched {phone}: {e}")
        finally:
            c.close()


def scheduler_loop():
    time.sleep(5)
    while True:
        try:
            if get_setting("scheduler_on", True) and bulk_lock.acquire(blocking=False):
                try:
                    scheduler_tick()
                finally:
                    bulk_lock.release()
        except Exception as e:
            logging.warning(f"scheduler: {e}")
        time.sleep(30)


_sched_started = False


def start_scheduler():
    global _sched_started
    if _sched_started:
        return
    _sched_started = True
    threading.Thread(target=scheduler_loop, daemon=True).start()
