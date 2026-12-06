"""
ربات حاضر (رابط وب محلی؛ در پنجره Edge باز می‌شود)
- انتخاب روبیکا یا شاد و ورود
- اسکن خودکار گروه‌ها و کانال‌ها و نمایش لیست
- انتخاب چند گروه با هم
- زدن گزینه‌ای که کلمه «حاضر» (یا هر کلمه دلخواه) در آن باشد و کلمه‌های ممنوع را نداشته باشد
"""

import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# وقتی برنامه بدون کنسول (exe) اجرا می‌شود stdout وجود ندارد
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

# ----------------------------------------------------------------------------
# تنظیمات کلی
# ----------------------------------------------------------------------------
APP_TITLE = "HAZER Pro Ultra"
BROWSER = "msedge"  # اگر Chrome داری: "chrome"

APPS = {
    "روبیکا": {"url": "https://web.rubika.ir", "profile": "rubika_profile"},
    "شاد": {"url": "https://web.shad.ir", "profile": "shad_profile"},
}

DEFAULT_INCLUDE = "حاضر"
DEFAULT_EXCLUDE = "غایب, غیبت, غیر, نیستم, نیستیم, تایید معلم, تاییدیه معلم"
DEFAULT_INTERVAL = 5

DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "HazerBot")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")

# ----------------------------------------------------------------------------
# منطق تشخیص گزینه (بدون وابستگی به رابط)
# ----------------------------------------------------------------------------
def norm(s):
    s = str(s).lower()
    for a, b in (
        ("ي", "ی"), ("ك", "ک"), ("ۀ", "ه"), ("ة", "ه"),
        ("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ؤ", "و"), ("ئ", "ی"),
    ):
        s = s.replace(a, b)
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)  # اعراب و کشیده
    s = s.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")
    return re.sub(r"\s+", "", s)


def split_words(text):
    return [w.strip() for w in re.split(r"[,،\n;؛]+", text or "") if w.strip()]


def decide(text, include, exclude):
    """گزینه باید حداقل یکی از کلمه‌های include را داشته باشد و هیچ‌کدام از exclude را نه."""
    t = norm(text)
    if any(norm(w) in t for w in exclude if norm(w)):
        return False
    return any(norm(w) in t for w in include if norm(w))



# ----------------------------------------------------------------------------
# برنامه هفتگی (روز ۰ = شنبه ... ۶ = جمعه)
# ----------------------------------------------------------------------------
TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")


def pmin(t):
    try:
        h, m = str(t).split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return -1


def pers_day(now=None):
    return ((now or datetime.now()).weekday() + 2) % 7


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def empty_sched():
    return {"on": False, "week": [[] for _ in range(7)]}


def clean_sched(raw):
    out = empty_sched()
    if not isinstance(raw, dict):
        return out
    out["on"] = bool(raw.get("on"))
    src = raw.get("week")
    if isinstance(src, list):
        for i in range(min(7, len(src))):
            if not isinstance(src[i], list):
                continue
            for c in src[i][:30]:
                if not isinstance(c, dict):
                    continue
                chat = str(c.get("chat", "")).strip()
                f, t = str(c.get("from", "")), str(c.get("to", ""))
                if chat and TIME_RE.match(f) and TIME_RE.match(t):
                    out["week"][i].append({"chat": chat, "from": f, "to": t})
    return out


def plan_now(plan, now=None):
    """(توضیح وضعیت، لیست گروه‌هایی که الان باید زیر نظر باشند)"""
    now = now or datetime.now()
    if plan["off"] == now.strftime("%Y-%m-%d"):
        return {"kind": "off"}, []
    if not plan["on"]:
        return {"kind": "manual"}, list(plan["selected"])
    m = now.hour * 60 + now.minute
    todays = plan["week"][pers_day(now)]
    cur = [c for c in todays if pmin(c["from"]) <= m < pmin(c["to"])]
    if cur:
        chats = []
        for c in cur:
            if c["chat"] not in chats:
                chats.append(c["chat"])
        end = max(cur, key=lambda c: pmin(c["to"]))["to"]
        return {"kind": "now", "chat": " و ".join(chats), "to": end}, chats
    nxt = sorted([c for c in todays if pmin(c["from"]) > m], key=lambda c: pmin(c["from"]))
    if nxt:
        return {"kind": "next", "chat": nxt[0]["chat"], "from": nxt[0]["from"],
                "mins": pmin(nxt[0]["from"]) - m}, []
    return {"kind": "done" if todays else "empty"}, []


def empty_plan():
    return {"on": False, "week": [[] for _ in range(7)], "selected": [], "off": ""}


# ----------------------------------------------------------------------------
# اسکریپت‌های داخل صفحه
# ----------------------------------------------------------------------------
JS_POLLS = """
() => {
  const nodes = Array.from(document.querySelectorAll('.poll-answer-text'));
  const groups = new Map();
  nodes.forEach((el, i) => {
    const box = el.closest('.poll') || el.closest('[data-mid]') ||
                (el.parentElement && el.parentElement.parentElement) || el.parentElement;
    if (!groups.has(box)) groups.set(box, []);
    groups.get(box).push({el, i});
  });
  const out = [];
  for (const [box, items] of groups) {
    const bubble = box.closest('[data-mid]') || box;
    const mid = (bubble.getAttribute && bubble.getAttribute('data-mid')) || '';
    const sig = mid + '|' + items.map(x => (x.el.innerText || '').trim()).join('/');
    for (const {el, i} of items) {
      const a = el.closest('.poll-answer') || el.parentElement;
      const chosen = !!(a && (a.querySelector('input:checked') ||
                     /chosen|voted|selected|checked/i.test(a.className || '')));
      out.push({i, text: (el.innerText || '').trim(), sig, chosen,
                context: (bubble.innerText || box.innerText || '').trim()});
    }
  }
  return out;
}
"""

JS_COLLECT_CHATS = """
() => {
  const out = [];
  document.querySelectorAll('.chatlist-chat .peer-title, ul.chatlist .peer-title').forEach(e => {
    const t = (e.innerText || '').trim();
    if (t) out.push(t);
  });
  return out;
}
"""

JS_SCROLL_LIST = """
(toTop) => {
  const l = document.querySelector('ul.chatlist') || document.querySelector('.chatlist');
  if (!l) return false;
  let el = l;
  while (el && el !== document.body) {
    if (el.scrollHeight > el.clientHeight + 5 &&
        /(auto|scroll)/.test(getComputedStyle(el).overflowY)) break;
    el = el.parentElement;
  }
  if (!el || el === document.body) return false;
  el.scrollTop = toTop ? 0 : el.scrollHeight;
  return true;
}
"""


def open_chat(page, name):
    search = page.locator("input[type='text']").first
    search.click()
    search.fill("")
    search.fill(name)
    page.wait_for_timeout(1500)
    target = page.locator(".peer-title:visible", has_text=name).first
    target.wait_for(state="visible", timeout=8000)
    try:
        target.click(force=True, timeout=8000)
    except Exception:
        target.evaluate(
            "el => (el.closest('a, li, .chatlist-chat, [data-peer-id]') || el).click()"
        )
    page.wait_for_timeout(1500)


# ----------------------------------------------------------------------------
# ترد کاری (همه کارهای مرورگر اینجا انجام می‌شود)
# ----------------------------------------------------------------------------
class Worker(threading.Thread):
    def __init__(self, ui_q):
        super().__init__(daemon=True)
        self.ui_q = ui_q
        self.cmd_q = queue.Queue()
        self.pw = None
        self.ctx = None
        self.page = None
        self.stop_flag = False
        self.active = False
        self.plan = empty_plan()
        self.last_kind = None
        self.last_set = None
        self.chats = []
        self.include = []
        self.exclude = []
        self.interval = DEFAULT_INTERVAL
        self.voted = set()
        self.skipped = set()
        self.opened = set()
        self.fail_log = {}
        self.current_chat = None
        self.idx = 0
        self.pending = {}
        self.approvals_enabled = True
        self.group_rules = {}

    # ---- ارتباط با رابط ----
    def log(self, msg):
        self.ui_q.put(("log", msg))

    def emit(self, kind, *args):
        self.ui_q.put((kind, *args))

    # ---- حلقه اصلی ----
    def run(self):
        try:
            while not self.stop_flag:
                try:
                    cmd = self.cmd_q.get_nowait() if self.active else self.cmd_q.get(timeout=0.3)
                except queue.Empty:
                    cmd = None
                if cmd:
                    self.handle(cmd)
                elif self.active:
                    self.tick()
        finally:
            self.close_browser()

    def handle(self, cmd):
        name, args = cmd[0], cmd[1:]
        if name == "connect":
            self.connect(args[0])
        elif name == "scan":
            self.scan()
        elif name == "start":
            self.include, self.exclude, self.interval = args
            self.last_kind = None
            self.last_set = None
            self.voted.clear()
            self.skipped.clear()
            self.opened.clear()
            self.current_chat = None
            self.idx = 0
            self.pending.clear()
            self.emit("pending", [])
            self.active = True
            self.emit("active", True)
            self.log("شروع شد (برنامه هفتگی)" if self.plan["on"] else f"شروع شد ({len(self.plan['selected'])} گروه/کانال)")
        elif name == "stop":
            self.set_inactive("متوقف شد")
        elif name == "rules":
            self.group_rules = dict(args[0] or {})
        elif name == "approvals":
            self.approvals_enabled = bool(args[0])
        elif name == "approve":
            # ثبت فقط با فرمان صریح کاربر از رابط انجام می‌شود؛ مستقل از حالت تحلیل.
            self.approve(args[0])
        elif name == "skip":
            self.skip(args[0])
        elif name == "quit":
            self.stop_flag = True

    def set_inactive(self, why=None):
        was = self.active
        self.active = False
        self.emit("active", False)
        if why and was:
            self.log(why)

    def wait(self, sec):
        end = time.time() + sec
        while time.time() < end and not self.stop_flag and self.cmd_q.empty():
            time.sleep(0.2)

    # ---- مرورگر ----
    def close_browser(self):
        for obj, fn in ((self.ctx, "close"), (self.pw, "stop")):
            try:
                if obj:
                    getattr(obj, fn)()
            except Exception:
                pass
        self.ctx = self.pw = self.page = None

    def connect(self, app_key):
        app = APPS[app_key]
        self.set_inactive()
        self.close_browser()
        self.emit("status", "connecting")
        try:
            self.pw = sync_playwright().start()
            profile = os.path.join(DATA_DIR, app["profile"])
            os.makedirs(profile, exist_ok=True)
            self.ctx = self.pw.chromium.launch_persistent_context(
                profile,
                channel=BROWSER,
                headless=False,
                args=[
                    "--disable-background-timer-throttling",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-renderer-backgrounding",
                ],
            )
            self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
            self.page.goto(app["url"], wait_until="domcontentloaded")

            logged, told, t0 = False, False, time.time()
            while not self.stop_flag and time.time() - t0 < 900:
                try:
                    self.page.locator(".peer-title").first.wait_for(state="attached", timeout=1500)
                    logged = True
                    break
                except PWTimeout:
                    pass
                if not told:
                    told = True
                    self.emit("status", "login")
                    self.log(f"وارد {app_key} شو (شماره + کد). بعد از ورود خودش ادامه می‌دهد.")
                try:
                    c = self.cmd_q.get_nowait()
                    if c[0] == "ready":
                        logged = True
                        break
                    if c[0] == "quit":
                        self.stop_flag = True
                        return
                except queue.Empty:
                    pass
            if logged:
                self.page.wait_for_timeout(1500)
                self.emit("status", "connected")
                self.log(f"به {app_key} متصل شد ✅ — حالا «اسکن گروه‌ها» را بزن")
            else:
                self.emit("status", "error")
                self.log("ورود انجام نشد.")
        except Exception as e:
            self.emit("status", "error")
            self.log("خطا در اتصال: " + str(e)[:160])
            self.close_browser()

    def browser_gone(self, e):
        m = str(e).lower()
        return "closed" in m or "has been closed" in m or "target page" in m

    # ---- اسکن گروه‌ها ----
    def scan(self):
        if not self.page:
            self.log("اول وصل شو.")
            self.emit("chats", [])
            return
        was_active = self.active
        self.active = False
        try:
            self.log("در حال خواندن لیست گروه‌ها ...")
            page = self.page
            try:
                s = page.locator("input[type='text']").first
                s.click()
                s.fill("")
                page.keyboard.press("Escape")
            except Exception:
                pass
            page.wait_for_timeout(800)
            names, seen, stable = [], set(), 0
            for _ in range(60):
                before = len(seen)
                for n in page.evaluate(JS_COLLECT_CHATS):
                    if n not in seen:
                        seen.add(n)
                        names.append(n)
                if len(seen) == before:
                    stable += 1
                    if stable >= 3:
                        break
                else:
                    stable = 0
                if not page.evaluate(JS_SCROLL_LIST, False):
                    break
                page.wait_for_timeout(700)
            page.evaluate(JS_SCROLL_LIST, True)
            self.log(f"{len(names)} چت پیدا شد.")
            self.emit("chats", names)
        except Exception as e:
            self.log("اسکن ناموفق: " + str(e)[:140] + " — می‌توانی اسم را دستی اضافه کنی.")
            self.emit("chats", [])
            if self.browser_gone(e):
                self.emit("status", "closed")
        finally:
            self.active = was_active
            self.current_chat = None

    # ---- کار اصلی ----
    def tick(self):
        info, chats = plan_now(self.plan)
        kind = info["kind"]
        if kind != self.last_kind:
            if kind == "off":
                self.log("امروز تعطیل است؛ ربات کاری نمی‌کند")
            elif self.last_kind in ("now", "off") and kind in ("next", "done", "empty"):
                self.log("کلاسی در جریان نیست؛ ربات منتظر می‌ماند")
            self.last_kind = kind
        key = tuple(chats)
        if key != self.last_set:
            self.last_set = key
            if kind == "now":
                self.log(f"کلاس «{info['chat']}» شروع شد")
        if not chats:
            self.current_chat = None
            self.wait(2.0)
            return
        name = chats[self.idx % len(chats)]
        self.idx += 1
        try:
            if self.current_chat != name:
                open_chat(self.page, name)
                self.current_chat = name
                if name not in self.opened:
                    self.opened.add(name)
                    self.log(f"«{name}» باز شد، در حال نظارت")
            self.check_polls(name)
        except Exception as e:
            self.current_chat = None
            if self.browser_gone(e):
                self.emit("status", "closed")
                self.set_inactive("مرورگر بسته شد. دوباره وصل شو.")
                self.close_browser()
                return
            last = self.fail_log.get(name, 0)
            if time.time() - last > 60:
                self.fail_log[name] = time.time()
                self.log(f"«{name}» باز نشد، دوباره تلاش می‌کنم")
        self.wait(self.interval if len(chats) == 1 else 1.0)

    def check_polls(self, chat):
        """گزینه را فقط با قواعد کلیدواژه‌ای کاربر پیدا می‌کند.
        حالت روشن: پیشنهاد در صف می‌رود تا کاربر تأیید کند.
        حالت خاموش: گزینه منطبق به‌صورت خودکار انتخاب می‌شود.
        """
        info = self.page.evaluate(JS_POLLS)
        polls = {}
        for a in info:
            polls.setdefault(a["sig"], []).append(a)
        for sig, answers in polls.items():
            key = chat + "||" + sig
            if key in self.voted or key in self.pending:
                continue
            if any(a["chosen"] for a in answers):
                self.voted.add(key)
                continue

            # قوانین اختصاصی گروه بر قوانین عمومی اولویت دارند؛ هیچ تحلیل AI انجام نمی‌شود.
            rule = self.group_rules.get(chat, {})
            include = split_words(rule.get("include", "")) or self.include
            exclude = split_words(rule.get("exclude", "")) or self.exclude
            pick = next((a for a in answers if decide(a["text"], include, exclude)), None)
            if not pick:
                if key not in self.skipped:
                    self.skipped.add(key)
                    opts = " / ".join(a["text"] for a in answers)[:100]
                    self.log(f"«{chat}»: هیچ گزینه‌ای با کلیدواژه‌های مجاز منطبق نبود ({opts})")
                continue

            if not self.approvals_enabled:
                # پیش از انتخاب، همان نظرسنجی و گزینه را دوباره اعتبارسنجی کن.
                try:
                    current = self.page.evaluate(JS_POLLS)
                    valid = any(a["sig"] == sig and a["i"] == pick["i"] and
                                a["text"] == pick["text"] and not a["chosen"]
                                for a in current)
                    if not valid:
                        self.log(f"«{chat}»: نظرسنجی تغییر کرده؛ انتخاب خودکار انجام نشد.")
                        continue
                    loc = self.page.locator(".poll-answer-text").nth(pick["i"])
                    if loc.count() and loc.inner_text().strip() == pick["text"]:
                        loc.click(force=True, timeout=3000)
                        self.voted.add(key)
                        self.log(f"«{chat}»: گزینه «{pick['text']}» طبق کلیدواژه‌های شما خودکار انتخاب شد.")
                    else:
                        self.log(f"«{chat}»: گزینه برای انتخاب خودکار در دسترس نبود.")
                except Exception as e:
                    self.log(f"«{chat}»: انتخاب خودکار انجام نشد: {str(e)[:100]}")
                continue

            pid = secrets.token_urlsafe(9)
            self.pending[key] = {"id": pid, "chat": chat, "sig": sig,
                                 "index": pick["i"], "text": pick["text"],
                                 "created": datetime.now().strftime("%H:%M:%S")}
            self.emit("pending", list(self.pending.values()))
            self.log(f"«{chat}»: گزینه «{pick['text']}» طبق قواعد شما پیشنهاد شد؛ منتظر تأیید شماست.")

    def approve(self, pid):
        item = next((v for v in self.pending.values() if v["id"] == pid), None)
        if not item or not self.page:
            return
        try:
            # دوباره بررسی می‌کنیم که همان گزینه هنوز در صفحه موجود و انتخاب‌نشده باشد.
            current = self.page.evaluate(JS_POLLS)
            still_valid = any(a["sig"] == item["sig"] and a["text"] == item["text"]
                              for a in current)
            loc = self.page.locator(".poll-answer-text").nth(item["index"])
            if still_valid and loc.count() and loc.inner_text().strip() == item["text"]:
                loc.click(force=True, timeout=3000)
                self.voted.add(item["chat"] + "||" + item["sig"])
                self.log(f"«{item['chat']}»: ثبت گزینه «{item['text']}» با تأیید شما انجام شد.")
            else:
                self.log("پیشنهاد منقضی شد؛ برای بررسی دوباره صفحه را اسکن می‌کنم.")
        except Exception as e:
            self.log("ثبت پیشنهاد انجام نشد: " + str(e)[:100])
        self.pending.pop(item["chat"] + "||" + item["sig"], None)
        self.emit("pending", list(self.pending.values()))

    def skip(self, pid):
        key = next((k for k, v in self.pending.items() if v["id"] == pid), None)
        if key:
            item = self.pending.pop(key)
            self.skipped.add(key)
            self.log(f"پیشنهاد «{item['text']}» رد شد.")
            self.emit("pending", list(self.pending.values()))


# ----------------------------------------------------------------------------
# ذخیره تنظیمات
# ----------------------------------------------------------------------------
def load_settings():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(data):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# وضعیت برنامه (بین ترد کاری و رابط وب مشترک است)
# ----------------------------------------------------------------------------
class State:
    def __init__(self):
        self.lock = threading.RLock()
        s = load_settings()
        self.chat_store = s.get("chat_store", {})  # {برنامه: {chats: [...], selected: [...]}}
        self.group_rules = s.get("group_rules", {}) if isinstance(s.get("group_rules", {}), dict) else {}
        self.app = s.get("app", "روبیکا")
        if self.app not in APPS:
            self.app = "روبیکا"
        self.include = s.get("include", DEFAULT_INCLUDE)
        self.exclude = s.get("exclude", DEFAULT_EXCLUDE)
        self.interval = str(s.get("interval", DEFAULT_INTERVAL))
        self.off_day = s.get("off_day", "")
        self.approvals_enabled = bool(s.get("approvals_enabled", True))
        self.status = "idle"
        self.connected = False
        self.active = False
        self.scanning = False
        self.logs = []
        self.log_ver = 0
        self.chats_ver = 0
        self.last_seen = time.time()
        self.seen_once = False
        self.quit = False
        self.pending = []

    def add_log(self, msg):
        with self.lock:
            self.logs.append({"t": datetime.now().strftime("%H:%M:%S"), "m": msg})
            del self.logs[:-300]
            self.log_ver += 1

    def store(self):
        st = self.chat_store.setdefault(self.app, {"chats": [], "selected": []})
        st["sched"] = clean_sched(st.get("sched"))
        return st

    def build_plan(self):
        with self.lock:
            st = self.store()
            return {
                "on": st["sched"]["on"],
                "week": st["sched"]["week"],
                "selected": [n for n in st["chats"] if n in st["selected"]],
                "off": self.off_day,
            }

    def save(self):
        save_settings(
            {
                "app": self.app,
                "include": self.include,
                "exclude": self.exclude,
                "interval": self.interval,
                "off_day": self.off_day,
                "approvals_enabled": self.approvals_enabled,
                "chat_store": self.chat_store,
                "group_rules": self.group_rules,
            }
        )

    def snapshot(self):
        with self.lock:
            st = self.store()
            sel = set(st["selected"])
            return {
                "apps": list(APPS),
                "app": self.app,
                "status": self.status,
                "connected": self.connected,
                "active": self.active,
                "scanning": self.scanning,
                "chats": [{"n": n, "s": n in sel} for n in st["chats"]],
                "chats_ver": self.chats_ver,
                "sched": st["sched"],
                "off": self.off_day == today_str(),
                "now": plan_now(self.build_plan())[0],
                "log": self.logs[-200:],
                "log_ver": self.log_ver,
                "pending": list(self.pending),
                "approvals_enabled": self.approvals_enabled,
                "group_rules": self.group_rules,
                "settings": {"include": self.include, "exclude": self.exclude, "interval": self.interval},
            }


def pump_events(state, ui_q):
    """رویدادهای ترد کاری را به وضعیت برنامه منتقل می‌کند."""
    while True:
        ev = ui_q.get()
        kind, args = ev[0], ev[1:]
        with state.lock:
            if kind == "log":
                state.add_log(args[0])
            elif kind == "status":
                state.status = args[0]
                state.connected = args[0] == "connected"
            elif kind == "chats":
                st = state.store()
                for n in args[0]:
                    if n not in st["chats"]:
                        st["chats"].append(n)
                state.scanning = False
                state.chats_ver += 1
                state.save()
            elif kind == "active":
                state.active = args[0]
            elif kind == "pending":
                state.pending = list(args[0])


# ----------------------------------------------------------------------------
# سرور محلی (فقط روی 127.0.0.1 و با توکن تصادفی)
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    state = None
    worker = None
    token = ""
    port = 0

    def log_message(self, *a):
        pass

    def _host_ok(self):
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    def _authed(self):
        return self._host_ok() and self.headers.get("X-Token", "") == self.token

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        if u.path == "/":
            if parse_qs(u.query).get("t", [""])[0] != self.token:
                return self._send(403, "forbidden", "text/plain")
            return self._send(200, PAGE.replace("__TOKEN__", self.token), "text/html; charset=utf-8")
        if u.path in ("/api/state", "/api/backup"):
            if not self._authed():
                return self._send(403, "forbidden", "text/plain")
            self.state.last_seen = time.time()
            self.state.seen_once = True
            if u.path == "/api/backup":
                payload = load_settings()
                payload["backup_meta"] = {"product": "HAZER Pro Ultra", "format": 1, "created_at": datetime.now().isoformat(timespec="seconds")}
                return self._send(200, json.dumps(payload, ensure_ascii=False))
            return self._send(200, json.dumps(self.state.snapshot(), ensure_ascii=False))
        self._send(404, "not found", "text/plain")

    def do_POST(self):
        if not self._authed():
            return self._send(403, "forbidden", "text/plain")
        try:
            n = int(self.headers.get("Content-Length", "0"))
            d = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            d = {}
        try:
            result = self.route(urlparse(self.path).path, d)
            self._send(200, json.dumps(result or {}, ensure_ascii=False))
        except Exception as e:
            self.state.add_log("خطا: " + str(e)[:180])
            self._send(400, json.dumps({"error": str(e)}, ensure_ascii=False))

    def route(self, path, d):
        S, W = self.state, self.worker
        with S.lock:
            if path == "/api/restore":
                meta = d.get("backup_meta", {}) if isinstance(d, dict) else {}
                if not isinstance(meta, dict) or meta.get("product") != "HAZER Pro Ultra":
                    raise ValueError("فایل پشتیبان معتبر HAZER نیست.")
                chat_store = d.get("chat_store", {})
                group_rules = d.get("group_rules", {})
                if not isinstance(chat_store, dict) or not isinstance(group_rules, dict):
                    raise ValueError("ساختار فایل پشتیبان معتبر نیست.")
                if len(json.dumps(d, ensure_ascii=False)) > 5_000_000:
                    raise ValueError("حجم فایل پشتیبان بیش از حد مجاز است.")
                S.chat_store = chat_store
                S.group_rules = group_rules
                S.app = d.get("app", "روبیکا") if d.get("app", "روبیکا") in APPS else "روبیکا"
                S.include = str(d.get("include", DEFAULT_INCLUDE))[:2000]
                S.exclude = str(d.get("exclude", DEFAULT_EXCLUDE))[:2000]
                S.interval = str(d.get("interval", DEFAULT_INTERVAL))[:4]
                S.off_day = str(d.get("off_day", ""))[:20]
                S.approvals_enabled = bool(d.get("approvals_enabled", True))
                S.save()
                S.chats_ver += 1
                W.plan = S.build_plan()
                W.cmd_q.put(("rules", S.group_rules))
                W.cmd_q.put(("approvals", S.approvals_enabled))
                S.add_log("نسخه پشتیبان با موفقیت بازیابی شد.")
            elif path == "/api/app":
                v = d.get("app")
                if v in APPS and v != S.app:
                    S.app = v
                    S.chats_ver += 1
                    S.save()
                    if S.connected:
                        S.add_log(f"برای کار با {v} دوباره «اتصال و ورود» را بزن.")
            elif path == "/api/connect":
                W.cmd_q.put(("connect", S.app))
            elif path == "/api/ready":
                W.cmd_q.put(("ready",))
            elif path == "/api/scan":
                if S.connected and not S.scanning:
                    S.scanning = True
                    W.cmd_q.put(("scan",))
            elif path == "/api/select":
                st = S.store()
                names = d.get("names") or [d.get("name")]
                for n in names:
                    if n in st["chats"]:
                        if d.get("value") and n not in st["selected"]:
                            st["selected"].append(n)
                        if not d.get("value") and n in st["selected"]:
                            st["selected"].remove(n)
                S.save()
            elif path == "/api/add":
                name = str(d.get("name", "")).strip()
                if name:
                    st = S.store()
                    if name not in st["chats"]:
                        st["chats"].append(name)
                    if name not in st["selected"]:
                        st["selected"].append(name)
                    S.chats_ver += 1
                    S.save()
            elif path == "/api/rules":
                chat = str(d.get("chat", "")).strip()[:180]
                if not chat or chat not in S.store()["chats"]:
                    raise ValueError("ابتدا یک گروه معتبر انتخاب کن.")
                include = str(d.get("include", ""))[:1000]
                exclude = str(d.get("exclude", ""))[:1000]
                if not split_words(include):
                    S.group_rules.pop(chat, None)
                    S.add_log(f"قانون اختصاصی «{chat}» حذف شد؛ قوانین عمومی اعمال می‌شوند.")
                else:
                    S.group_rules[chat] = {"include": include, "exclude": exclude}
                    S.add_log(f"قوانین اختصاصی «{chat}» ذخیره شد.")
                S.save()
                W.cmd_q.put(("rules", S.group_rules))
            elif path == "/api/settings":
                S.include = str(d.get("include", S.include))
                S.exclude = str(d.get("exclude", S.exclude))
                S.interval = str(d.get("interval", S.interval))
                S.save()
            elif path == "/api/start":
                S.include = str(d.get("include", S.include))
                S.exclude = str(d.get("exclude", S.exclude))
                S.interval = str(d.get("interval", S.interval))
                S.save()
                st = S.store()
                chats = [n for n in st["chats"] if n in st["selected"]]
                sc = st["sched"]
                inc, exc = split_words(S.include), split_words(S.exclude)
                try:
                    interval = max(2, min(120, int(S.interval)))
                except ValueError:
                    interval = DEFAULT_INTERVAL
                if not S.connected:
                    S.add_log("اول وصل شو.")
                elif sc["on"] and not any(sc["week"]):
                    S.add_log("برای برنامه هفتگی حداقل یک کلاس اضافه کن.")
                elif not sc["on"] and not chats:
                    S.add_log("حداقل یک گروه را تیک بزن.")
                elif not inc:
                    S.add_log("کلمه‌ای برای زدن وارد نشده.")
                else:
                    W.plan = S.build_plan()
                    W.cmd_q.put(("rules", S.group_rules))
                    W.cmd_q.put(("start", inc, exc, interval))
            elif path == "/api/sched":
                S.store()["sched"] = clean_sched(d.get("sched"))
                S.save()
            elif path == "/api/off":
                S.off_day = "" if S.off_day == today_str() else today_str()
                S.save()
            elif path == "/api/approvals":
                enabled = bool(d.get("enabled", True))
                S.approvals_enabled = enabled
                S.save()
                W.cmd_q.put(("approvals", enabled))
                S.add_log("دریافت پیشنهادهای تأیید روشن شد." if enabled else "حالت انتخاب خودکار روشن شد؛ گزینه‌های منطبق با کلیدواژه‌های شما انتخاب می‌شوند.")
            elif path == "/api/approve":
                W.cmd_q.put(("approve", str(d.get("id", ""))))
            elif path == "/api/skip":
                W.cmd_q.put(("skip", str(d.get("id", ""))))
            elif path == "/api/stop":
                W.cmd_q.put(("stop",))
            elif path == "/api/quit":
                S.quit = True
            W.plan = S.build_plan()


def start_server(state, worker):
    token = secrets.token_urlsafe(16)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    Handler.state, Handler.worker, Handler.token = state, worker, token
    Handler.port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{Handler.port}/?t={token}"


# ----------------------------------------------------------------------------
# باز کردن پنجره برنامه (Edge/Chrome در حالت --app، بدون نوار آدرس)
# ----------------------------------------------------------------------------
def find_browser():
    names = (
        os.path.join("Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join("Google", "Chrome", "Application", "chrome.exe"),
    )
    for rel in names:
        for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                p = os.path.join(base, rel)
                if os.path.exists(p):
                    return p
    return None


def launch_window(url):
    exe = find_browser()
    if not exe:
        webbrowser.open(url)
        return None
    profile = os.path.join(DATA_DIR, "ui_profile")
    os.makedirs(profile, exist_ok=True)
    try:
        return subprocess.Popen(
            [exe, f"--app={url}", "--window-size=1648,928", f"--user-data-dir={profile}",
             "--no-first-run", "--no-default-browser-check"]
        )
    except Exception:
        webbrowser.open(url)
        return None


# ----------------------------------------------------------------------------
# صفحه رابط کاربری
# ----------------------------------------------------------------------------
PAGE = r"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<title>HAZER Pro Ultra 6.0</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;600;700;800;900&display=swap');
:root{color-scheme:dark;--bg:#050914;--bg2:#081326;--panel:#0b1830;--panel2:#0e1e3b;--panel3:#14284b;--ink:#edf4ff;--muted:#91a4c4;--line:rgba(125,165,230,.16);--blue:#258cff;--cyan:#38d9ff;--violet:#8960ff;--green:#30d6a0;--amber:#ffbd59;--red:#ff647d;--radius:20px}
*{box-sizing:border-box}html{min-height:100%;scroll-behavior:smooth}body{margin:0;min-height:100vh;color:var(--ink);font:14px/1.65 'Vazirmatn','Segoe UI',Tahoma,sans-serif;background:radial-gradient(ellipse at 82% -12%,rgba(24,112,220,.19),transparent 42%),radial-gradient(ellipse at 4% 88%,rgba(112,64,220,.12),transparent 36%),linear-gradient(145deg,#070d1c,#030711 68%);background-attachment:fixed}
button,input,select,textarea{font:inherit}button{cursor:pointer}.wrap{width:min(1600px,100%);min-height:100vh;margin:auto;padding:22px;display:grid;gap:16px;grid-template-columns:244px minmax(0,1fr);grid-template-rows:auto auto auto auto auto auto minmax(430px,1fr) auto auto;grid-template-areas:'header header' 'banner banner' 'sidebar hero' 'sidebar clockpanel' 'sidebar dashboard' 'sidebar insights' 'sidebar connect' 'sidebar pending' 'sidebar log';align-content:start}
.wrap>header{grid-area:header;position:relative;display:flex;align-items:center;gap:16px;min-height:86px;padding:15px 22px;border:1px solid rgba(79,155,255,.22);border-radius:24px;background:linear-gradient(110deg,rgba(12,27,54,.96),rgba(7,15,31,.96));box-shadow:0 18px 50px rgba(0,0,0,.28),inset 0 1px rgba(255,255,255,.06);overflow:hidden}
.wrap>header:after{content:'';position:absolute;inset:auto 5% 0;height:1px;background:linear-gradient(90deg,transparent,var(--cyan),var(--violet),transparent);opacity:.7}.logo{width:54px;height:54px;flex:none;display:grid;place-items:center;border-radius:17px;background:linear-gradient(145deg,#35c8ff,#2378ff 56%,#8054ed);font:900 31px/1 Arial,sans-serif;color:white;box-shadow:0 8px 24px rgba(25,126,255,.32),inset 0 1px rgba(255,255,255,.5)}.brand-copy h1{margin:0;font-size:22px;letter-spacing:.2px;font-weight:900}.sub{color:var(--muted);font-size:12px}.brand-copy .sub{margin-top:3px}.sp{flex:1}.header-meta{display:flex;flex-direction:column;align-items:flex-end;gap:3px;color:var(--muted);font-size:11px}.live-indicator{display:flex;align-items:center;gap:8px;color:#a5f4dc}.live-indicator i{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 13px var(--green)}.clock{font-variant-numeric:tabular-nums}
.sidebar{grid-area:sidebar;align-self:stretch;position:sticky;top:16px;height:calc(100vh - 32px);min-height:620px;padding:17px 13px;display:flex;flex-direction:column;gap:7px;border:1px solid var(--line);border-radius:23px;background:linear-gradient(180deg,rgba(11,25,49,.97),rgba(6,13,28,.97));box-shadow:0 18px 44px rgba(0,0,0,.3),inset 0 1px rgba(255,255,255,.045)}.side-brand{padding:7px 10px 18px;margin-bottom:7px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:2px}.side-brand b{font-size:16px;letter-spacing:.2px}.side-brand small{font:700 9px/1.6 Arial,sans-serif;letter-spacing:1.5px;color:#6884b3}.sidebar button{width:100%;height:46px;display:flex;align-items:center;gap:12px;padding:0 13px;border:1px solid transparent;border-radius:13px;background:transparent;color:#a9bad9;text-align:right;font-weight:600;transition:background .18s,border .18s,transform .18s}.sidebar button span{width:23px;text-align:center;color:#83a7df;font-size:20px}.sidebar button:hover{background:rgba(39,137,255,.09);border-color:rgba(57,153,255,.17);transform:translateX(-2px)}.sidebar button.active{color:white;background:linear-gradient(100deg,rgba(36,137,255,.19),rgba(129,86,255,.13));border-color:rgba(74,151,255,.28);box-shadow:inset -3px 0 var(--blue),0 8px 22px rgba(0,80,190,.12)}.sidebar button.active span{color:var(--cyan)}.side-foot{margin-top:auto;padding:14px 10px 4px;border-top:1px solid var(--line);color:#6f85aa;font-size:11px;line-height:2}
.banner{grid-area:banner;display:none;padding:11px 15px;border-radius:13px;background:rgba(130,28,48,.25);border:1px solid rgba(255,100,125,.35);color:#ffc5ce;text-align:center}
.kpi-strip{grid-area:dashboard;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px}.kpi{position:relative;min-width:0;min-height:105px;padding:17px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;overflow:hidden;border:1px solid var(--line);border-radius:19px;background:linear-gradient(145deg,rgba(17,37,70,.94),rgba(8,19,39,.96));box-shadow:0 12px 28px rgba(0,0,0,.2),inset 0 1px rgba(255,255,255,.055)}.kpi:after{content:'';position:absolute;inset:auto 16px 0;height:2px;background:linear-gradient(90deg,transparent,var(--blue),transparent);opacity:.7}.kpi:nth-child(2):after{background:linear-gradient(90deg,transparent,var(--green),transparent)}.kpi:nth-child(3):after{background:linear-gradient(90deg,transparent,var(--violet),transparent)}.kpi:nth-child(4):after{background:linear-gradient(90deg,transparent,var(--amber),transparent)}.kpi small{display:block;color:var(--muted);font-size:11px}.kpi strong{display:block;margin-top:5px;font-size:23px;line-height:1.35;font-weight:800}.kpi>i{width:42px;height:42px;display:grid;place-items:center;border-radius:14px;background:rgba(38,139,255,.12);border:1px solid rgba(63,157,255,.18);color:var(--cyan);font-size:20px;font-style:normal}
#connect-card{grid-area:connect;display:grid;grid-template-columns:minmax(270px,.76fr) minmax(0,1.45fr);gap:15px;min-height:430px}.col{display:flex;flex-direction:column;gap:14px;min-width:0}.card{min-width:0;padding:19px;border:1px solid var(--line);border-radius:var(--radius);background:linear-gradient(145deg,rgba(15,31,59,.91),rgba(7,17,36,.96));box-shadow:0 14px 34px rgba(0,0,0,.22),inset 0 1px rgba(255,255,255,.045);backdrop-filter:blur(16px)}.card h2{display:flex;align-items:center;gap:9px;margin:0 0 15px;font-size:15px;font-weight:800;color:#edf4ff}.card h2 .n{width:27px;height:27px;display:grid;place-items:center;border-radius:9px;background:linear-gradient(145deg,var(--blue),var(--violet));color:white;font-size:12px;box-shadow:0 5px 14px rgba(35,120,255,.23)}
.btn{min-height:42px;padding:10px 15px;border:1px solid rgba(86,170,255,.25);border-radius:12px;background:linear-gradient(120deg,#217ff4,#7355e9);color:white;font-weight:750;box-shadow:0 8px 18px rgba(35,112,230,.16);transition:filter .16s,transform .16s,box-shadow .16s}.btn:hover:not(:disabled){filter:brightness(1.12);box-shadow:0 10px 22px rgba(35,112,230,.24);transform:translateY(-1px)}.btn:active:not(:disabled){transform:translateY(1px)}.btn:disabled{opacity:.42;cursor:not-allowed;box-shadow:none}.btn.ghost{background:linear-gradient(145deg,#17294a,#101d38);border-color:rgba(113,151,210,.2);color:#dce8ff;box-shadow:inset 0 1px rgba(255,255,255,.035)}.btn.small{min-height:35px;padding:7px 12px;font-size:12px;width:auto;white-space:nowrap}.btn.start{width:100%;min-height:53px;font-size:16px;font-weight:850;background:linear-gradient(110deg,#0ca9e9,#286cf4 55%,#7852e8);box-shadow:0 12px 25px rgba(28,117,255,.22)}.btn.stop{background:linear-gradient(110deg,#ff8292,#d94369);color:white}
.seg,.tabs{display:flex;gap:5px;padding:5px;border:1px solid rgba(125,165,230,.12);border-radius:13px;background:rgba(2,8,20,.52)}.seg button,.tabs button{flex:1;min-height:37px;padding:7px 10px;border:0;border-radius:9px;background:transparent;color:var(--muted);font-weight:700}.seg button.on,.tabs button.on{background:linear-gradient(120deg,#207ff3,#7954e9);color:white;box-shadow:0 5px 13px rgba(35,112,230,.2)}.gap{height:8px}.pill{display:flex;align-items:center;gap:9px;margin-top:14px;color:var(--muted);font-size:12px}.dot{width:9px;height:9px;border-radius:50%;background:#526581}.pill.ok{color:#a9f5dc}.pill.ok .dot{background:var(--green);box-shadow:0 0 12px var(--green)}.pill.busy{color:#ffd58c}.pill.busy .dot{background:var(--amber);animation:pulse 1s infinite}.pill.bad{color:#ffabb8}.pill.bad .dot{background:var(--red)}@keyframes pulse{50%{opacity:.3}}
label.f{display:block;margin:12px 0 6px;color:var(--muted);font-size:12px}input[type=text],input[type=number],input[type=time],input[type=password],select,textarea{max-width:100%;padding:10px 12px;border:1px solid rgba(119,158,220,.2);border-radius:11px;outline:0;background:rgba(3,10,24,.76);color:var(--ink);box-shadow:inset 0 2px 7px rgba(0,0,0,.2);transition:border .16s,box-shadow .16s}input[type=text],input[type=number],input[type=time],select{width:100%}input:focus,select:focus,textarea:focus{border-color:rgba(56,217,255,.7);box-shadow:0 0 0 3px rgba(56,168,255,.11)}input::placeholder,textarea::placeholder{color:#647b9f}select option{background:#0b1830;color:white}input[type=time]{direction:ltr;text-align:center}
.groups{display:flex;flex-direction:column;min-height:0}.tabs{margin-bottom:15px}.pgw{display:flex;flex:1;min-height:0;flex-direction:column;overflow:auto}.gtop{display:flex;align-items:center;gap:10px;margin-bottom:12px}.gtop h2{margin:0;flex:1}.count{color:var(--muted);font-size:12px}.tools{display:flex;gap:9px;margin-bottom:12px}.tools input{flex:1;min-width:0}.list{flex:1;min-height:170px;max-height:42vh;overflow:auto;padding:6px;border:1px solid rgba(125,165,230,.1);border-radius:14px;background:rgba(2,8,20,.38)}.row{display:flex;align-items:center;gap:11px;padding:10px 11px;border-radius:10px;cursor:pointer;user-select:none;transition:background .15s}.row:hover{background:rgba(39,137,255,.09)}.row.on{background:rgba(48,214,160,.075);box-shadow:inset -3px 0 var(--green)}.row input{display:none}.box{width:19px;height:19px;flex:none;border:1px solid rgba(128,168,230,.35);border-radius:6px;background:#061126}.row input:checked+.box{position:relative;background:linear-gradient(135deg,#30d6a0,#0c9f82);border-color:transparent}.row input:checked+.box:after{content:'';position:absolute;left:6px;top:2px;width:5px;height:10px;border:solid #052b24;border-width:0 2px 2px 0;transform:rotate(45deg)}.name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.sw{position:relative;width:42px;height:23px;flex:none;border-radius:20px;background:#263752}.sw:after{content:'';position:absolute;top:3px;right:3px;width:17px;height:17px;border-radius:50%;background:#b9c8df;transition:.18s}.row.on .sw{background:#138c79}.row.on .sw:after{right:22px;background:white}.empty{padding:35px 16px;text-align:center;color:var(--muted);line-height:2}.gbot{display:flex;align-items:center;gap:8px;margin-top:12px}.gbot input{flex:1;min-width:80px}.chips{display:flex;gap:7px;margin-bottom:13px}.chip{flex:1;padding:9px 2px;border:1px solid rgba(125,165,230,.16);border-radius:10px;background:#112343;color:var(--muted);text-align:center;font-weight:750;cursor:pointer}.chip.on{border-color:transparent;background:linear-gradient(120deg,#217ff3,#7854e9);color:white}.chip.has:after{content:'';display:block;width:5px;height:5px;margin:3px auto -3px;border-radius:50%;background:var(--green)}.cls{margin-bottom:10px;padding:12px;border:1px solid var(--line);border-radius:13px;background:rgba(11,25,49,.8)}.cls .top{display:flex;gap:8px;margin-bottom:8px}.cls .del{width:40px;border:0;border-radius:9px;background:rgba(255,100,125,.16);color:#ff9eae}.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}.two label{color:var(--muted);font-size:12px}.two label input{display:block;margin-top:5px}.sstate,.log{padding:12px;border:1px solid rgba(125,165,230,.12);border-radius:13px;background:rgba(2,8,20,.4)}.hint{margin:11px 3px 0;color:var(--muted);font-size:11px;line-height:1.9}.log{height:175px;overflow:auto;font-size:12px;line-height:1.9}.log div{display:flex;gap:10px}.log .t{flex:none;color:#7186aa;direction:ltr}.log .ok{color:var(--green)}.log .warn{color:var(--amber)}
#pending-card{grid-area:pending}#log-card{grid-area:log}.pending-card,.log-card-wrap{min-height:110px}.pending-card-wrap h2,.log-card-wrap h2{margin-bottom:10px}#quit{width:auto;min-width:70px}
::-webkit-scrollbar{width:8px;height:8px}::-webkit-scrollbar-thumb{border:2px solid transparent;border-radius:10px;background:rgba(105,145,205,.35);background-clip:padding-box}::-webkit-scrollbar-thumb:hover{background-color:rgba(105,165,245,.55)}
@media(max-width:1050px){.wrap{grid-template-columns:205px minmax(0,1fr);padding:14px;gap:12px}#connect-card{grid-template-columns:minmax(230px,.8fr) minmax(0,1.2fr)}.kpi{padding:13px}.kpi strong{font-size:20px}}

/* HAZER 5.2.0 — premium dashboard modules */
.clock-panel{grid-area:clockpanel;display:grid;grid-template-columns:minmax(0,1.3fr) minmax(220px,.7fr);align-items:center;gap:22px;padding:22px 26px;border:1px solid var(--line);border-radius:24px;background:linear-gradient(115deg,rgba(13,31,57,.97),rgba(8,17,34,.97));box-shadow:0 18px 42px rgba(0,0,0,.2),inset 0 1px rgba(255,255,255,.05);position:relative;overflow:hidden}
.clock-panel:after{content:'';position:absolute;inset:0 auto 0 0;width:3px;background:linear-gradient(var(--cyan),var(--violet));opacity:.8}
.clock-label{color:var(--muted);font-size:11px;letter-spacing:1.6px;font-weight:800}.big-clock{font:800 clamp(38px,5vw,66px)/1.2 'Segoe UI',Tahoma,sans-serif;direction:ltr;text-align:right;letter-spacing:1px;font-variant-numeric:tabular-nums;margin:4px 0;color:var(--ink)}.clock-date{display:flex;flex-wrap:wrap;gap:9px 18px;color:var(--muted);font-size:13px}.clock-date b{color:var(--ink);font-weight:700}.clock-side{border-right:1px solid var(--line);padding-right:22px;display:grid;gap:10px}.clock-side small{color:var(--muted);font-size:11px}.clock-side strong{font-size:17px}.clock-side .timezone{font:700 10px Arial,sans-serif;color:var(--cyan);letter-spacing:1px}
.insights{grid-area:insights;display:grid;grid-template-columns:1.15fr 1fr 1fr;gap:13px;min-width:0}.insight-card{min-width:0;padding:17px;border:1px solid var(--line);border-radius:19px;background:linear-gradient(145deg,rgba(15,31,59,.91),rgba(7,17,36,.96));box-shadow:0 12px 28px rgba(0,0,0,.17)}.insight-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px}.insight-head h3{margin:0;font-size:13px}.muted{color:var(--muted);font-size:11px}.quick-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.quick-grid button{min-height:42px;padding:8px;border:1px solid var(--line);border-radius:11px;background:rgba(70,120,190,.09);color:var(--ink);font-weight:700;font-size:11px}.quick-grid button:hover{border-color:var(--theme-accent,var(--cyan));background:rgba(70,140,220,.16)}.timeline{display:grid;gap:9px;max-height:176px;overflow:auto}.timeline-item{display:flex;gap:9px;align-items:flex-start;font-size:11px;line-height:1.7}.timeline-item i{flex:none;width:7px;height:7px;margin-top:7px;border-radius:50%;background:var(--cyan);box-shadow:0 0 9px rgba(56,217,255,.45)}.timeline-item time{direction:ltr;color:var(--muted);font:10px Arial,sans-serif;white-space:nowrap}.notice-list{display:grid;gap:8px}.notice{padding:8px 10px;border:1px solid var(--line);border-radius:10px;background:rgba(2,8,20,.25);font-size:11px;line-height:1.7}.notice.ok{border-color:rgba(48,214,160,.2)}.notice.warn{border-color:rgba(255,189,89,.25)}.notice.bad{border-color:rgba(255,100,125,.3)}.analytics-bars{display:grid;gap:9px}.bar-row{display:grid;grid-template-columns:74px 1fr 25px;align-items:center;gap:7px;font-size:10px;color:var(--muted)}.bar-track{height:7px;border-radius:9px;background:rgba(125,165,230,.12);overflow:hidden}.bar-fill{height:100%;border-radius:9px;background:linear-gradient(90deg,var(--blue),var(--cyan));width:0;transition:width .3s}.dash-tools{display:flex;gap:6px;flex-wrap:wrap}.dash-tools button{border:1px solid var(--line);border-radius:9px;padding:6px 9px;background:transparent;color:var(--muted);font-size:10px}
.command-overlay{position:fixed;inset:0;z-index:1000;background:rgba(1,5,14,.72);backdrop-filter:blur(9px);display:none;align-items:flex-start;justify-content:center;padding:12vh 18px 20px}.command-overlay.open{display:flex}.command-box{width:min(620px,100%);border:1px solid var(--line);border-radius:20px;background:var(--panel);box-shadow:0 30px 90px rgba(0,0,0,.5);padding:14px}.command-box input{width:100%;font-size:15px;padding:15px}.command-results{display:grid;gap:5px;margin-top:10px;max-height:45vh;overflow:auto}.command-results button{text-align:right;border:0;border-radius:10px;padding:11px 12px;background:transparent;color:var(--ink)}.command-results button:hover{background:rgba(60,140,230,.15)}.command-hint{padding:9px;color:var(--muted);font-size:10px}
.dash-hidden{display:none!important}
:root[data-theme="aurora"] .clock-panel,:root[data-theme="aurora"] .insight-card{background:linear-gradient(145deg,rgba(17,34,39,.97),rgba(10,19,27,.98));border-color:rgba(53,214,208,.20)}
:root[data-theme="graphite"] .clock-panel,:root[data-theme="graphite"] .insight-card{background:linear-gradient(145deg,rgba(34,38,46,.98),rgba(17,20,26,.99));border-color:rgba(190,202,220,.19)}
:root[data-theme="platinum"] .clock-panel,:root[data-theme="platinum"] .insight-card{background:linear-gradient(145deg,#fff,#f1f6fd);border-color:rgba(93,122,165,.2);color:#182235}
:root[data-theme="platinum"] .big-clock,:root[data-theme="platinum"] .clock-side strong,:root[data-theme="platinum"] .insight-head h3{color:#182235}
:root[data-theme="platinum"] .quick-grid button,:root[data-theme="platinum"] .notice{background:#edf2fa;color:#263750;border-color:#d8e1ef}
@media(max-width:780px){.clock-panel{grid-template-columns:1fr;gap:12px;padding:18px}.clock-side{border-right:0;border-top:1px solid var(--line);padding:12px 0 0;grid-template-columns:1fr 1fr}.insights{grid-template-columns:1fr 1fr}.insight-card:first-child{grid-column:1/-1}}
@media(max-width:480px){.insights{grid-template-columns:1fr}.insight-card:first-child{grid-column:auto}.big-clock{font-size:42px}.clock-date{font-size:11px}.clock-panel{border-radius:18px}}

@media(max-width:780px){.wrap{display:flex;flex-direction:column;padding:10px}.sidebar{position:static;height:auto;min-height:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));padding:10px}.side-brand,.side-foot{display:none}.sidebar button{justify-content:center;padding:0 5px;font-size:11px}.sidebar button span{width:auto}.kpi-strip{grid-template-columns:repeat(2,minmax(0,1fr))}#connect-card{grid-template-columns:1fr}.col{display:grid;grid-template-columns:1fr 1fr}.col>.btn.start{grid-column:1/-1}.groups{min-height:420px}.header-meta{display:none}}
@media(max-width:480px){.wrap>header{padding:12px}.brand-copy h1{font-size:17px}.brand-copy .sub{font-size:10px}.logo{width:44px;height:44px}.sidebar{grid-template-columns:repeat(2,minmax(0,1fr))}.col{display:flex}.kpi{min-height:86px;padding:11px}.kpi>i{width:34px;height:34px}.kpi strong{font-size:18px}.tools,.gbot{flex-wrap:wrap}.tools input,.gbot input{flex-basis:100%}.chips{gap:4px}.chip{font-size:11px}.card{padding:14px}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{scroll-behavior:auto!important;transition:none!important;animation:none!important}}

/* HAZER 4.0 — Ultra Luxury visual system */
:root{--bg:#050812;--bg2:#091326;--panel:#0b1730;--panel2:#101f3d;--ink:#f3f7ff;--muted:#91a2c1;--line:rgba(145,174,225,.13);--blue:#4b9cff;--cyan:#58e2f5;--violet:#9b83ff;--radius:22px}
body{background:radial-gradient(ellipse at 78% 0%,rgba(43,112,226,.18),transparent 34%),radial-gradient(ellipse at 2% 60%,rgba(116,75,226,.12),transparent 32%),radial-gradient(ellipse at 85% 100%,rgba(25,186,200,.07),transparent 28%),#050812;letter-spacing:.02px}
.wrap{width:min(1660px,100%);padding:26px;gap:17px;grid-template-columns:258px minmax(0,1fr);grid-template-rows:auto auto auto auto auto auto minmax(430px,1fr) auto auto;grid-template-areas:'header header' 'banner banner' 'sidebar hero' 'sidebar clockpanel' 'sidebar dashboard' 'sidebar insights' 'sidebar connect' 'sidebar pending' 'sidebar log'}
.wrap>header{min-height:82px;padding:14px 20px;border-radius:22px;border-color:rgba(112,158,237,.18);background:linear-gradient(112deg,rgba(14,27,53,.97),rgba(7,13,27,.97) 72%);box-shadow:0 18px 55px rgba(0,0,0,.28),inset 0 1px rgba(255,255,255,.07)}
.logo{width:50px;height:50px;border-radius:16px;background:linear-gradient(145deg,#7cecff 0%,#348dff 48%,#8061ef 100%);box-shadow:0 8px 30px rgba(44,139,255,.3),inset 0 1px rgba(255,255,255,.65);font-size:29px}
.brand-copy h1{font-size:21px;letter-spacing:.25px}.brand-copy .sub{font-size:11px;color:#9aaccb}
.sidebar{top:20px;height:calc(100vh - 40px);min-height:640px;padding:18px 14px;border-radius:25px;background:linear-gradient(165deg,rgba(13,27,53,.98),rgba(6,12,25,.98));border-color:rgba(139,169,225,.15);box-shadow:0 24px 60px rgba(0,0,0,.32),inset 0 1px rgba(255,255,255,.055)}
.side-brand{padding:10px 12px 20px}.side-brand b{font-size:17px}.side-brand small{font-size:9px;letter-spacing:1.7px;color:#7896c5}
.sidebar button{height:47px;border-radius:14px;padding:0 14px;color:#aebcda;font-size:13px;transition:all .22s ease}.sidebar button span{font-size:19px;color:#91aee0}.sidebar button:hover{background:rgba(67,143,255,.1);border-color:rgba(92,163,255,.2);transform:translateX(-3px)}.sidebar button.active{background:linear-gradient(100deg,rgba(47,135,255,.22),rgba(139,105,255,.12));border-color:rgba(93,159,255,.28);box-shadow:inset -3px 0 #58baff,0 9px 22px rgba(25,95,210,.13)}
.side-foot{color:#7388ae;font-size:10px;line-height:2.15}
.hero{grid-area:hero;position:relative;min-height:190px;display:flex;align-items:center;overflow:hidden;padding:25px 30px;border:1px solid rgba(118,159,232,.17);border-radius:25px;background:linear-gradient(112deg,rgba(13,29,59,.98),rgba(10,22,46,.95) 55%,rgba(18,22,57,.94));box-shadow:0 20px 52px rgba(0,0,0,.25),inset 0 1px rgba(255,255,255,.07)}
.hero:before{content:'';position:absolute;inset:0;background:linear-gradient(100deg,transparent 20%,rgba(78,142,255,.07) 55%,transparent 80%);pointer-events:none}.hero:after{content:'';position:absolute;inset:auto 5% 0;height:1px;background:linear-gradient(90deg,transparent,rgba(83,215,255,.65),rgba(146,116,255,.55),transparent)}
.hero-copy{position:relative;z-index:2;max-width:68%}.eyebrow{display:flex;align-items:center;gap:9px;color:#9cb6df;font:800 9px/1.5 Arial,sans-serif;letter-spacing:2px}.eyebrow-line{width:24px;height:1px;background:#61d8f1}.eyebrow-dot{width:5px;height:5px;border-radius:50%;background:#8b80ff;box-shadow:0 0 12px #8b80ff}.hero h2{margin:10px 0 5px;font-size:clamp(23px,2.2vw,31px);font-weight:900;letter-spacing:-.5px}.hero h2 span{background:linear-gradient(90deg,#75dfff,#6e9eff 55%,#b09aff);background-clip:text;-webkit-background-clip:text;color:transparent}.hero p{margin:0;color:#a0b1cf;font-size:12px}.hero-foot{display:flex;align-items:center;gap:13px;margin-top:17px}.hero-chip{display:inline-flex;align-items:center;gap:7px;padding:6px 11px;border:1px solid rgba(81,203,218,.2);border-radius:20px;background:rgba(25,174,190,.07);color:#a9e9e9;font-size:10px}.hero-chip i{width:6px;height:6px;border-radius:50%;background:#54dfba;box-shadow:0 0 10px #54dfba}.hero-note{color:#7186ac;font-size:10px}.hero-art{position:absolute;left:8%;top:50%;width:170px;height:170px;transform:translateY(-50%);display:grid;place-items:center;opacity:.95}.orbit{position:absolute;border:1px solid rgba(100,169,255,.2);border-radius:50%;transform:rotate(-25deg)}.orbit-one{width:160px;height:68px}.orbit-two{width:160px;height:68px;transform:rotate(55deg);border-color:rgba(153,123,255,.22)}.orbit-three{width:125px;height:125px;border-style:dashed;border-color:rgba(81,219,238,.16)}.hero-core{position:relative;width:72px;height:72px;display:grid;place-items:center;border:1px solid rgba(132,199,255,.42);border-radius:24px;background:linear-gradient(145deg,rgba(77,166,255,.35),rgba(110,83,216,.28));box-shadow:0 0 42px rgba(67,142,255,.2),inset 0 1px rgba(255,255,255,.35);backdrop-filter:blur(10px)}.hero-core b{font:900 42px/1 Arial,sans-serif;color:#effaff;text-shadow:0 0 20px rgba(81,196,255,.45)}.hero-core i{position:absolute;top:-8px;right:-8px;color:#80edff;font-style:normal;font-size:17px}.hero-spark{position:absolute;color:#8eeaff}.spark-one{top:16px;left:24px;font-size:22px}.spark-two{bottom:20px;right:14px;font-size:30px}.hero-index{position:absolute;left:28px;bottom:18px;display:flex;align-items:center;gap:7px;color:#647da8}.hero-index span{font:700 12px Arial,sans-serif;color:#91aee1}.hero-index small{font:700 8px Arial,sans-serif;letter-spacing:1.5px}
.kpi-strip{gap:14px}.kpi{min-height:112px;padding:18px 19px;border-radius:20px;background:linear-gradient(145deg,rgba(17,35,68,.96),rgba(8,17,36,.97));border-color:rgba(139,171,227,.15);box-shadow:0 14px 35px rgba(0,0,0,.2),inset 0 1px rgba(255,255,255,.065);transition:transform .22s,border-color .22s,box-shadow .22s}.kpi:hover{transform:translateY(-3px);border-color:rgba(91,166,255,.3);box-shadow:0 20px 38px rgba(0,0,0,.24)}.kpi small{font-size:10px;color:#9aaccb}.kpi strong{font-size:25px;letter-spacing:.2px}.kpi>i{width:44px;height:44px;border-radius:15px;background:linear-gradient(145deg,rgba(56,148,255,.18),rgba(120,91,244,.12));border-color:rgba(89,166,255,.22);color:#8ee6ff}
.card{padding:21px;border-radius:22px;border-color:rgba(139,171,227,.14);background:linear-gradient(145deg,rgba(14,29,56,.95),rgba(7,15,31,.97));box-shadow:0 16px 38px rgba(0,0,0,.22),inset 0 1px rgba(255,255,255,.055);backdrop-filter:blur(18px)}.card h2{font-size:14px;letter-spacing:.05px}.card h2 .n{width:29px;height:29px;border-radius:10px;background:linear-gradient(145deg,#409dff,#7864ef);box-shadow:0 6px 16px rgba(46,119,237,.25)}
.btn{border-radius:13px;background:linear-gradient(115deg,#318ff8,#7160ec);box-shadow:0 9px 21px rgba(42,117,231,.2)}.btn.ghost{background:linear-gradient(145deg,#182b4c,#101d36);border-color:rgba(139,171,227,.17)}.btn.start{background:linear-gradient(105deg,#22b9e8,#347ff4 58%,#8060ed);box-shadow:0 13px 27px rgba(35,126,238,.23)}.seg,.tabs{border-radius:14px;background:rgba(3,9,22,.62);border-color:rgba(135,166,220,.14)}.seg button,.tabs button{border-radius:10px}.pill{font-size:11px}
input[type=text],input[type=number],input[type=time],input[type=password],select,textarea{border-radius:12px;border-color:rgba(135,166,220,.19);background:rgba(3,9,21,.72)}input:focus,select:focus,textarea:focus{border-color:rgba(88,226,245,.7);box-shadow:0 0 0 3px rgba(63,174,239,.12)}.list{border-radius:15px;background:rgba(2,7,18,.43);border-color:rgba(135,166,220,.11)}.row{border-radius:11px}.row:hover{background:rgba(58,135,236,.08)}
#pending-card,#log-card{scroll-margin-top:18px}#pending-card>h2:before,#log-card>h2:before{content:'';width:4px;height:18px;border-radius:4px;background:linear-gradient(#5bdcf4,#8a75f4);margin-left:2px}.log{border-radius:14px;background:rgba(2,7,18,.46);border:1px solid rgba(135,166,220,.1)}
.pending-head{display:flex;align-items:center;justify-content:space-between;gap:14px;margin-bottom:13px}.pending-head h2{margin:0!important}.pending-hint{color:#8298bd;font-size:11px;line-height:1.8}.approval-toggle{display:inline-flex;align-items:center;gap:9px;flex:none;padding:7px 11px;border:1px solid rgba(48,214,160,.28);border-radius:13px;background:rgba(48,214,160,.09);color:#a9f5dc;font-weight:800;transition:all .2s}.toggle-track{width:38px;height:22px;padding:3px;display:flex;align-items:center;border-radius:20px;background:linear-gradient(90deg,#1bbf91,#43e0b2);box-shadow:0 0 15px rgba(48,214,160,.16);transition:all .2s}.toggle-track i{width:16px;height:16px;border-radius:50%;background:white;box-shadow:0 2px 5px #0005;transition:transform .2s}.approval-toggle.off{color:#ffbdc8;border-color:rgba(255,100,125,.28);background:rgba(255,100,125,.08)}.approval-toggle.off .toggle-track{background:#43516c;box-shadow:none}.approval-toggle.off .toggle-track i{transform:translateX(-16px)}.approval-toggle:focus-visible{outline:2px solid #70dff4;outline-offset:3px}@media(max-width:480px){.pending-head{align-items:flex-start;flex-direction:column}.approval-toggle{align-self:flex-start}}
button:focus-visible{outline:2px solid #70dff4;outline-offset:3px}::selection{background:rgba(68,150,255,.35);color:white}
@media(max-width:1000px){.wrap{padding:17px;grid-template-columns:220px minmax(0,1fr)}.hero-art{left:3%;opacity:.55}.hero-copy{max-width:78%}}
@media(max-width:780px){.wrap{display:flex;flex-direction:column;padding:12px;gap:12px}.sidebar{position:static;height:auto;min-height:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));padding:10px}.side-brand,.side-foot{display:none}.sidebar button{justify-content:center;padding:0 5px;font-size:11px}.sidebar button span{width:auto}.hero{width:100%;min-height:165px;padding:21px}.hero-copy{max-width:80%}.hero-art{left:0;transform:translate(-12%,-50%) scale(.78);opacity:.36}.hero-index{display:none}.kpi-strip{grid-template-columns:repeat(2,minmax(0,1fr))}#connect-card{grid-template-columns:1fr}.col{display:grid;grid-template-columns:1fr 1fr}.col>.btn.start{grid-column:1/-1}.groups{min-height:420px}.header-meta{display:none}}
@media(max-width:480px){.wrap>header{padding:11px 13px;border-radius:18px}.brand-copy h1{font-size:16px}.brand-copy .sub{font-size:9px}.logo{width:42px;height:42px;border-radius:13px}.hero{min-height:154px;padding:18px;border-radius:19px}.hero h2{font-size:22px}.hero p{max-width:90%;font-size:10px}.hero-copy{max-width:100%}.hero-art{left:-35px;opacity:.18}.hero-foot{margin-top:12px}.hero-note{display:none}.sidebar{grid-template-columns:repeat(2,minmax(0,1fr));border-radius:18px}.col{display:flex}.kpi{min-height:88px;padding:11px;border-radius:16px}.kpi>i{width:34px;height:34px}.kpi strong{font-size:19px}.tools,.gbot{flex-wrap:wrap}.tools input,.gbot input{flex-basis:100%}.chips{gap:4px}.chip{font-size:11px}.card{padding:14px;border-radius:18px}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{scroll-behavior:auto!important;animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}}


/* HAZER 5.0 — TITANIUM AURORA design system */
:root{--bg:#080d16;--panel:#111a29;--panel2:#0d1522;--line:rgba(151,180,220,.16);--text:#eef4ff;--muted:#91a2bd;--blue:#5b9cff;--cyan:#55dfd0;--violet:#a78bfa;--gold:#e8c98a;--green:#4bd5a5;--red:#ff8298}
body{background:radial-gradient(ellipse at 8% 4%,rgba(62,123,181,.16),transparent 33%),radial-gradient(ellipse at 88% 20%,rgba(122,91,194,.13),transparent 30%),linear-gradient(145deg,#080d16,#0a1220 54%,#0b101b)!important;color:var(--text)}
body:before{background-image:linear-gradient(rgba(132,170,218,.025) 1px,transparent 1px),linear-gradient(90deg,rgba(132,170,218,.025) 1px,transparent 1px)!important;background-size:42px 42px!important;mask-image:linear-gradient(to bottom,black,transparent 80%)}
header,.sidebar,.hero,.card,.kpi{border-color:rgba(145,179,222,.16)!important;background:linear-gradient(145deg,rgba(18,29,46,.96),rgba(10,17,29,.98))!important;box-shadow:0 22px 58px rgba(0,0,0,.30),inset 0 1px rgba(255,255,255,.055)!important}
.logo{background:linear-gradient(145deg,#62e4d3,#548fff 55%,#a78bfa)!important;box-shadow:0 10px 32px rgba(85,223,208,.20)!important}
.hero{background:radial-gradient(ellipse at 78% 15%,rgba(85,223,208,.10),transparent 35%),linear-gradient(115deg,#121f31,#10182b 60%,#17172d)!important}
.hero h2 span{background:linear-gradient(90deg,#6de6d4,#70a9ff 54%,#c0a5ff)!important;background-clip:text!important;-webkit-background-clip:text!important}
.eyebrow-line,.hero:after{background:linear-gradient(90deg,var(--cyan),var(--blue),var(--violet))!important}
.kpi>i,.card h2 .n{background:linear-gradient(145deg,rgba(85,223,208,.22),rgba(91,156,255,.2),rgba(167,139,250,.2))!important;border-color:rgba(105,207,218,.24)!important;color:#a9f3ed!important}
.btn{background:linear-gradient(115deg,#287f9c,#397fd4 55%,#7565c9)!important;box-shadow:0 10px 24px rgba(50,124,183,.18)!important}
.btn.start{background:linear-gradient(105deg,#2bbd9f,#398edc 58%,#806ed4)!important}
.btn.ghost,.chip,.tabs,.seg{background:rgba(21,34,53,.82)!important;border-color:rgba(145,179,222,.16)!important}
.tabs button.on,.chip.on,.seg button.on{background:linear-gradient(110deg,rgba(49,160,158,.95),rgba(62,119,197,.95),rgba(123,99,193,.95))!important;color:white!important}
.sidebar button.active{background:linear-gradient(100deg,rgba(48,165,157,.18),rgba(64,127,204,.17),rgba(138,109,204,.13))!important;box-shadow:inset -3px 0 var(--cyan),0 9px 22px rgba(25,95,130,.13)!important}
input[type=text],input[type=number],input[type=time],input[type=password],select,textarea{background:rgba(5,12,22,.78)!important;border-color:rgba(145,179,222,.18)!important;color:#eef4ff!important}
input:focus,select:focus,textarea:focus{border-color:rgba(85,223,208,.72)!important;box-shadow:0 0 0 3px rgba(85,223,208,.10)!important}
.rules-page{gap:13px}.rules-intro{display:flex;align-items:center;gap:14px;padding:17px;border:1px solid rgba(85,223,208,.17);border-radius:17px;background:linear-gradient(110deg,rgba(45,154,150,.10),rgba(75,112,188,.10),rgba(145,111,200,.10))}.rules-intro h2{margin:0 0 5px;font-size:16px}.rules-intro p{margin:0;color:#9eafc8;font-size:11px;line-height:1.9}.rules-orb{width:48px;height:48px;flex:none;display:grid;place-items:center;border-radius:15px;background:linear-gradient(145deg,#42cbb7,#538fe0 60%,#9c80df);color:white;font-size:24px;box-shadow:0 9px 24px rgba(69,167,174,.2)}.rule-select{width:100%;padding:11px}.rule-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.rule-grid .f{margin:0}.rule-grid small{display:block;color:#8298b6;font-size:10px;font-weight:400;margin:3px 0 7px}.rule-grid input{display:block;width:100%;margin-top:7px}.rule-actions{display:flex;align-items:center;gap:9px;flex-wrap:wrap}.rule-summary{padding:12px 14px;border-radius:13px;border:1px solid rgba(85,223,208,.13);background:rgba(40,130,130,.07);color:#a8d9d7;font-size:11px;line-height:1.8}
@media(max-width:560px){.rule-grid{grid-template-columns:1fr}.rule-actions .pending-hint{flex-basis:100%}}

/* HAZER 5.0.1 — live theme switcher */
:root[data-theme="aurora"]{color-scheme:dark;--theme-accent:#35d6c5;--theme-accent2:#9b7bff}
:root[data-theme="graphite"]{color-scheme:dark;--theme-accent:#c3ccd9;--theme-accent2:#78bfff}
:root[data-theme="platinum"]{color-scheme:light;--theme-accent:#3478f6;--theme-accent2:#39bfcB}
#theme-toggle{min-width:132px;display:inline-flex;align-items:center;justify-content:center;gap:7px}
:root[data-theme="aurora"] body{background:radial-gradient(ellipse at 8% 5%,rgba(24,199,154,.18),transparent 35%),radial-gradient(ellipse at 90% 18%,rgba(155,123,255,.17),transparent 34%),linear-gradient(145deg,#070d11,#0b141b 55%,#0c1019)!important}
:root[data-theme="aurora"] header,:root[data-theme="aurora"] .sidebar,:root[data-theme="aurora"] .hero,:root[data-theme="aurora"] .card,:root[data-theme="aurora"] .kpi{background:linear-gradient(145deg,rgba(17,34,39,.97),rgba(10,19,27,.98))!important;border-color:rgba(53,214,208,.20)!important}
:root[data-theme="aurora"] .logo{background:linear-gradient(145deg,#35d6c5,#3478f6 58%,#9b7bff)!important}
:root[data-theme="aurora"] .btn,:root[data-theme="aurora"] .tabs button.on,:root[data-theme="aurora"] .seg button.on{background:linear-gradient(115deg,#16a985,#3478d9 58%,#805fe0)!important}
:root[data-theme="aurora"] .sidebar button.active{background:linear-gradient(100deg,rgba(22,201,157,.22),rgba(57,150,202,.15),rgba(155,123,255,.15))!important;box-shadow:inset -3px 0 #35d6c5!important}
:root[data-theme="graphite"] body{background:radial-gradient(ellipse at 15% 0%,rgba(174,190,210,.13),transparent 36%),linear-gradient(145deg,#090b0f,#141820 58%,#090b0f)!important}
:root[data-theme="graphite"] header,:root[data-theme="graphite"] .sidebar,:root[data-theme="graphite"] .hero,:root[data-theme="graphite"] .card,:root[data-theme="graphite"] .kpi{background:linear-gradient(145deg,rgba(34,38,46,.98),rgba(17,20,26,.99))!important;border-color:rgba(190,202,220,.19)!important}
:root[data-theme="graphite"] .logo{background:linear-gradient(145deg,#e0e5ed,#8493a8 55%,#4c83bd)!important;color:#111820!important}
:root[data-theme="graphite"] .btn,:root[data-theme="graphite"] .tabs button.on,:root[data-theme="graphite"] .seg button.on{background:linear-gradient(115deg,#64748b,#526b86 58%,#3879b7)!important}
:root[data-theme="graphite"] .sidebar button.active{background:linear-gradient(100deg,rgba(190,202,220,.16),rgba(120,191,255,.12))!important;box-shadow:inset -3px 0 #c3ccd9!important}
:root[data-theme="platinum"] body{background:radial-gradient(ellipse at 12% 0%,rgba(76,145,255,.13),transparent 38%),linear-gradient(145deg,#edf2f9,#f7f9fc 58%,#e8eef7)!important;color:#182235!important}
:root[data-theme="platinum"] header,:root[data-theme="platinum"] .sidebar,:root[data-theme="platinum"] .hero,:root[data-theme="platinum"] .card,:root[data-theme="platinum"] .kpi{background:linear-gradient(145deg,rgba(255,255,255,.98),rgba(241,246,253,.99))!important;border-color:rgba(93,122,165,.20)!important;box-shadow:0 18px 42px rgba(38,64,100,.10),inset 0 1px #fff!important;color:#182235!important}
:root[data-theme="platinum"] .brand-copy h1,:root[data-theme="platinum"] .card h2,:root[data-theme="platinum"] .hero h2,:root[data-theme="platinum"] .kpi strong{color:#182235!important}
:root[data-theme="platinum"] .sub,:root[data-theme="platinum"] .card small,:root[data-theme="platinum"] .kpi small,:root[data-theme="platinum"] .header-meta,:root[data-theme="platinum"] .sidebar button{color:#60718b!important}
:root[data-theme="platinum"] .sidebar button span{color:#3478f6!important}
:root[data-theme="platinum"] .logo{background:linear-gradient(145deg,#3478f6,#39bfcB)!important;color:white!important}
:root[data-theme="platinum"] .hero{background:radial-gradient(ellipse at 78% 15%,rgba(57,191,203,.13),transparent 35%),linear-gradient(115deg,#fff,#eaf2ff 65%,#f3f0ff)!important}
:root[data-theme="platinum"] .hero h2 span{background:linear-gradient(90deg,#3478f6,#39aebc 54%,#8065d8)!important;background-clip:text!important;-webkit-background-clip:text!important}
:root[data-theme="platinum"] .btn,:root[data-theme="platinum"] .tabs button.on,:root[data-theme="platinum"] .seg button.on{background:linear-gradient(115deg,#3478f6,#39aebc)!important;color:white!important}
:root[data-theme="platinum"] .btn.ghost,:root[data-theme="platinum"] .chip,:root[data-theme="platinum"] .tabs,:root[data-theme="platinum"] .seg{background:#edf2fa!important;border-color:#d8e1ef!important;color:#33445d!important}
:root[data-theme="platinum"] input[type=text],:root[data-theme="platinum"] input[type=number],:root[data-theme="platinum"] input[type=time],:root[data-theme="platinum"] input[type=password],:root[data-theme="platinum"] select,:root[data-theme="platinum"] textarea{background:#fff!important;border-color:#cbd7e8!important;color:#182235!important;box-shadow:inset 0 1px 3px rgba(30,55,90,.06)!important}
:root[data-theme="platinum"] select option{background:#fff;color:#182235}
:root[data-theme="platinum"] .sidebar button.active{background:linear-gradient(100deg,rgba(52,120,246,.13),rgba(57,191,203,.12))!important;color:#1d4d91!important;box-shadow:inset -3px 0 #3478f6!important}
:root[data-theme="platinum"] .side-brand small,:root[data-theme="platinum"] .side-foot{color:#71839e!important}
:root[data-theme="platinum"] .list,:root[data-theme="platinum"] .log-list{background:rgba(229,237,248,.72)!important;border-color:#d8e1ef!important}
:root[data-theme="platinum"] .row{color:#263750!important}
:root[data-theme="platinum"] .rule-summary{color:#286b79!important;background:#e8f7f7!important}


/* HAZER 5.3.2 — Persian-only premium design system */
:root{--surface-a:rgba(17,37,70,.94);--surface-b:rgba(8,19,39,.96);--theme-primary:#2563EB;--theme-accent:#38BDF8;--theme-text:#F8FAFC;--theme-border:rgba(125,165,230,.18)}
body{color:var(--theme-text);background:radial-gradient(ellipse at 12% 0%,color-mix(in srgb,var(--theme-accent) 15%,transparent),transparent 40%),radial-gradient(ellipse at 92% 88%,color-mix(in srgb,var(--theme-primary) 13%,transparent),transparent 38%),var(--theme-bg,#0B1120);background-attachment:fixed;transition:background .35s ease,color .25s ease}
body:before{content:"";position:fixed;inset:-25%;z-index:-1;pointer-events:none;background:radial-gradient(circle at 30% 35%,color-mix(in srgb,var(--theme-accent) 9%,transparent),transparent 27%),radial-gradient(circle at 70% 65%,color-mix(in srgb,var(--theme-primary) 8%,transparent),transparent 30%);filter:blur(35px);animation:ambientDrift 24s ease-in-out infinite alternate}
@keyframes ambientDrift{from{transform:translate3d(-1.5%,0,0) scale(1)}to{transform:translate3d(1.5%,-1%,0) scale(1.04)}}
.wrap>header,.sidebar,.hero,.card,.kpi,.clock-panel,.insight-card{border-color:var(--theme-border)!important;border-radius:22px;transition:background .3s ease,border-color .3s ease,box-shadow .3s ease}
.kpi,.card,.insight-card,.clock-panel{background:linear-gradient(145deg,var(--surface-a),var(--surface-b))!important}
.kpi,.card,.insight-card{border-radius:20px}.btn,.quick-grid button,.sidebar button,.chip,.notice,.cls,.list{transition:all .2s ease}
.sidebar button{text-align:start}.sidebar button.active{box-shadow:inset 3px 0 var(--theme-primary),0 8px 22px color-mix(in srgb,var(--theme-primary) 15%,transparent)}
.clock-panel:after{background:linear-gradient(var(--theme-accent),var(--theme-primary))}.big-clock{color:var(--theme-text)}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation-duration:.01ms!important;animation-iteration-count:1!important;scroll-behavior:auto!important;transition-duration:.01ms!important}}
:root[data-theme="midnight_luxury"]{--theme-bg:#0B1120;--surface-a:#172554;--surface-b:#101b3b;--theme-primary:#2563EB;--theme-accent:#38BDF8;--theme-text:#F8FAFC;--theme-border:rgba(56,189,248,.22);color-scheme:dark}
:root[data-theme="emerald_finance"]{--theme-bg:#071F1A;--surface-a:#123C32;--surface-b:#0b2b24;--theme-primary:#087F5B;--theme-accent:#20C997;--theme-text:#E9FFF5;--theme-border:rgba(32,201,151,.22);color-scheme:dark}
:root[data-theme="purple_nebula"]{--theme-bg:#130C25;--surface-a:#251447;--surface-b:#1a1033;--theme-primary:#6D28D9;--theme-accent:#A78BFA;--theme-text:#F5F0FF;--theme-border:rgba(167,139,250,.23);color-scheme:dark}
:root[data-theme="arctic_minimal"]{--theme-bg:#F8FAFC;--surface-a:#FFFFFF;--surface-b:#E2E8F0;--theme-primary:#64748B;--theme-accent:#2563EB;--theme-text:#0F172A;--theme-border:#CBD5E1;color-scheme:light;--muted:#64748B;--ink:#0F172A;--line:#CBD5E1}
:root[data-theme="sunset_fusion"]{--theme-bg:#1C1026;--surface-a:#48205E;--surface-b:#291538;--theme-primary:#9B4DCA;--theme-accent:#F08A5D;--theme-text:#FFF4EA;--theme-border:rgba(240,138,93,.25);color-scheme:dark}
:root[data-theme="obsidian_red"]{--theme-bg:#09090B;--surface-a:#18181B;--surface-b:#111114;--theme-primary:#DC2626;--theme-accent:#F87171;--theme-text:#FEE2E2;--theme-border:rgba(220,38,38,.24);color-scheme:dark}
:root[data-theme="ocean_breeze"]{--theme-bg:#082F49;--surface-a:#075985;--surface-b:#063c5b;--theme-primary:#0284C7;--theme-accent:#67E8F9;--theme-text:#ECFEFF;--theme-border:rgba(103,232,249,.22);color-scheme:dark}
:root[data-theme="aurora"]{--theme-bg:#07151a;--surface-a:#112227;--surface-b:#0a131b;--theme-primary:#16a985;--theme-accent:#35d6c5;--theme-text:#edfffc;--theme-border:rgba(53,214,208,.2)}
:root[data-theme="graphite"]{--theme-bg:#090b0f;--surface-a:#22262e;--surface-b:#11141a;--theme-primary:#64748b;--theme-accent:#c3ccd9;--theme-text:#eef2f7;--theme-border:rgba(190,202,220,.19)}
:root[data-theme="platinum"]{--theme-bg:#edf2f9;--surface-a:#fff;--surface-b:#f1f6fd;--theme-primary:#3478f6;--theme-accent:#39bfcB;--theme-text:#182235;--theme-border:rgba(93,122,165,.2);--ink:#182235;--muted:#60718b;--line:#d8e1ef;color-scheme:light}
:root[data-theme="arctic_minimal"] .wrap>header,:root[data-theme="arctic_minimal"] .sidebar,:root[data-theme="arctic_minimal"] .hero,:root[data-theme="arctic_minimal"] .card,:root[data-theme="arctic_minimal"] .kpi,:root[data-theme="arctic_minimal"] .insight-card,:root[data-theme="arctic_minimal"] .clock-panel,:root[data-theme="arctic_minimal"] .cls{color:#0f172a!important}
:root[data-theme="arctic_minimal"] .sub,:root[data-theme="arctic_minimal"] .muted,:root[data-theme="arctic_minimal"] .sidebar button,:root[data-theme="arctic_minimal"] .kpi small,:root[data-theme="arctic_minimal"] .clock-side small{color:#64748b!important}
:root[data-theme="arctic_minimal"] .btn.ghost,:root[data-theme="arctic_minimal"] .quick-grid button,:root[data-theme="arctic_minimal"] .notice,:root[data-theme="arctic_minimal"] .list,:root[data-theme="arctic_minimal"] .sstate,:root[data-theme="arctic_minimal"] .log{background:#f1f5f9!important;color:#1e293b!important;border-color:#cbd5e1!important}
:root[data-theme="arctic_minimal"] input,:root[data-theme="arctic_minimal"] select,:root[data-theme="arctic_minimal"] textarea{background:#fff!important;color:#0f172a!important;border-color:#cbd5e1!important}

/* HAZER 6.0 — control studio surfaces */
.studio-overlay{position:fixed;inset:0;z-index:1100;display:none;align-items:center;justify-content:center;padding:20px;background:rgba(1,5,14,.78);backdrop-filter:blur(12px)}
.studio-overlay.open{display:flex}.studio-box{width:min(820px,100%);max-height:88vh;overflow:auto;padding:22px;border:1px solid var(--theme-border,var(--line));border-radius:24px;background:linear-gradient(145deg,var(--surface-a,var(--panel)),var(--surface-b,var(--bg2)));box-shadow:0 30px 100px rgba(0,0,0,.5)}
.studio-head{display:flex;align-items:center;gap:12px;margin-bottom:18px}.studio-head h2{margin:0;font-size:19px}.studio-head .sp{flex:1}.studio-close{width:38px;height:38px;border:1px solid var(--line);border-radius:12px;background:transparent;color:var(--ink);font-size:20px}
.studio-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.studio-tile{padding:15px;border:1px solid var(--line);border-radius:16px;background:rgba(100,140,200,.055)}.studio-tile h3{margin:0 0 7px;font-size:14px}.studio-tile p{margin:0 0 12px;color:var(--muted);font-size:11px;line-height:1.9}.studio-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}.studio-color{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 0;color:var(--muted);font-size:12px}.studio-color input{width:48px;height:34px;padding:2px;border:1px solid var(--line);border-radius:9px;background:transparent}.studio-status{min-height:22px;margin-top:10px;color:var(--green);font-size:11px}.monitor-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.monitor-stat{padding:14px;border:1px solid var(--line);border-radius:14px;background:rgba(100,140,200,.06)}.monitor-stat small{display:block;color:var(--muted);font-size:10px}.monitor-stat strong{display:block;margin-top:5px;font-size:18px}.studio-box input[type=text],.studio-box input[type=number],.studio-box select{width:100%;padding:10px;border:1px solid var(--line);border-radius:10px;background:var(--surface-b,var(--panel2));color:var(--ink)}
@media(max-width:620px){.studio-grid,.monitor-grid{grid-template-columns:1fr}.studio-overlay{padding:9px}.studio-box{padding:15px}}

</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="logo" aria-label="HAZER">H</div>
    <div class="brand-copy"><h1>HAZER Pro Ultra</h1><div class="sub">مدیریت کلاس‌ها و پیام‌رسان‌ها</div></div>
    <div class="sp"></div>
    <div class="header-meta"><span class="live-indicator"><i></i> رابط محلی فعال</span><span id="clock" class="clock">—</span></div>
    <button class="btn ghost small" id="global-search" type="button">⌕ جست‌وجوی سریع</button>
    <button class="btn ghost small" id="open-theme-studio" type="button">🎨 استودیو تم</button>
    <button class="btn ghost small" id="open-automation" type="button">⚙ اتوماسیون</button>
    <button class="btn ghost small" id="open-monitor" type="button">◉ مانیتور زنده</button>
    <button class="btn ghost small" id="theme-toggle" type="button" aria-label="تغییر پوسته">🎨 تم: Aurora</button>
    <button class="btn ghost small" id="quit">خروج</button>
  </header>
  <div class="banner" id="banner">ارتباط با برنامه قطع شد. برنامه احتمالاً بسته شده است.</div>
  <section class="hero" id="overview" aria-label="معرفی داشبورد">
    <div class="hero-copy">
      <div class="eyebrow"><span class="eyebrow-line"></span> مدیریت هوشمند کلاس‌ها <span class="eyebrow-dot"></span> نسخه ۶.۰</div>
      <h2>مرکز فرماندهی <span>HAZER</span></h2>
      <p>همه‌چیز برای مدیریت کلاس‌ها، گروه‌ها و زمان‌بندی در یک نگاه.</p>
      <div class="hero-foot"><span class="hero-chip"><i></i> محیط مدیریت محلی</span><span class="hero-note">کنترل ساده‌تر، تمرکز بیشتر</span></div>
    </div>
    <div class="hero-art" aria-hidden="true"><div class="orbit orbit-one"></div><div class="orbit orbit-two"></div><div class="orbit orbit-three"></div><div class="hero-core"><b>H</b><i>✦</i></div><div class="hero-spark spark-one">✧</div><div class="hero-spark spark-two">·</div></div>
    <div class="hero-index"><span>01</span><small>OVERVIEW</small></div>
  </section>
  <section class="clock-panel" id="clock-panel" aria-label="ساعت و تاریخ">
    <div><div class="clock-label">LOCAL TIME · HAZER COMMAND CENTER</div><div class="big-clock" id="big-clock">--:--:--</div><div class="clock-date"><span id="jalali-date">تاریخ شمسی —</span><span id="gregorian-date">تاریخ میلادی —</span></div></div>
    <div class="clock-side"><div><small>امروز</small><strong id="weekday-name">—</strong></div><div><small>منطقه زمانی دستگاه</small><strong id="timezone-name">—</strong><div class="timezone">LIVE CLOCK · 1 SEC</div></div></div>
  </section>
  <aside class="sidebar" aria-label="ناوبری اصلی">
    <div class="side-brand"><b>HAZER Pro Ultra</b><small>LOCAL CONTROL PLATFORM</small></div>
    <button class="active" data-target="dashboard"><span>⌂</span>داشبورد</button>
    <button data-target="connect-card"><span>⌁</span>اتصال پیام‌رسان‌ها</button>
    <button data-target="groups-card"><span>♧</span>گروه‌ها و زمان‌بندی</button>
    <button data-target="groups-card" onclick="showTab('rules')"><span>✧</span>مرکز قوانین</button>
    <button data-target="pending-card"><span>✓</span>تأییدهای در انتظار</button>
    <button data-target="log-card"><span>▥</span>گزارش فعالیت</button>
    <div class="side-foot">نسخه ۶.۰<br>۱۰ پوسته · فارسی</div>
  </aside>
  <section class="kpi-strip" id="dashboard" aria-label="خلاصه وضعیت">
    <div class="kpi"><div><small>وضعیت اتصال</small><strong id="kpi_connection">—</strong></div><i>●</i></div>
    <div class="kpi"><div><small>گروه‌های شناسایی‌شده</small><strong id="kpi_groups">۰</strong></div><i>♧</i></div>
    <div class="kpi"><div><small>پیشنهادهای نیازمند تأیید</small><strong id="kpi_pending">۰</strong></div><i>✓</i></div>
    <div class="kpi"><div><small>رویدادهای ثبت‌شده</small><strong id="kpi_events">۰</strong></div><i>◷</i></div>
  </section>
  <section class="insights" id="insights-panel" aria-label="ابزارها و تحلیل داشبورد">
    <div class="insight-card"><div class="insight-head"><h3>دسترسی سریع</h3><div class="dash-tools"><button type="button" id="customize-dashboard">شخصی‌سازی</button><button type="button" id="export-logs">خروجی گزارش</button></div></div><div class="quick-grid"><button type="button" data-jump="connect-card">⌁ اتصال پیام‌رسان</button><button type="button" data-jump="groups-card">♧ مدیریت گروه‌ها</button><button type="button" data-jump="pending-card">✓ بررسی تأییدها</button><button type="button" data-jump="log-card">▤ گزارش فعالیت</button><button type="button" id="backup-export">⬇ پشتیبان‌گیری</button><button type="button" id="backup-import">⬆ بازیابی نسخه</button></div><div class="muted" style="margin-top:10px">میانبر جست‌وجو: Ctrl + K</div></div>
    <div class="insight-card"><div class="insight-head"><h3>آخرین فعالیت‌ها</h3><span class="muted">LIVE FEED</span></div><div class="timeline" id="timeline"><div class="muted">هنوز رویدادی ثبت نشده است.</div></div></div>
    <div class="insight-card"><div class="insight-head"><h3>وضعیت و اعلان‌ها</h3><span class="muted">SYSTEM STATUS</span></div><div class="notice-list" id="notice-list"><div class="notice">در حال دریافت وضعیت برنامه…</div></div><div class="insight-head" style="margin:14px 0 8px"><h3>تحلیل رویدادها</h3><span class="muted">BASED ON LOGS</span></div><div class="analytics-bars" id="analytics-bars"><div class="muted">در انتظار داده‌ها…</div></div></div>
  </section>
  <div class="grid" id="connect-card">
    <div class="col">
      <div class="card">
        <h2><span class="n">۱</span> اتصال</h2>
        <div class="seg" id="seg"></div>
        <div class="gap"></div><div class="gap"></div>
        <button class="btn" id="connect">اتصال و ورود</button>
        <div class="gap"></div>
        <button class="btn ghost" id="ready" disabled>وارد شدم، ادامه</button>
        <div class="pill" id="pill"><i class="dot"></i><span id="st">متصل نیست</span></div>
      </div>

      <div class="card">
        <h2><span class="n">۲</span> تنظیمات گزینه</h2>
        <label class="f" style="margin-top:0">بزن اگر گزینه این کلمه را داشت</label>
        <input type="text" id="inc" placeholder="حاضر">
        <label class="f">نزن اگر این کلمه‌ها را داشت (با کاما جدا کن)</label>
        <input type="text" id="exc">
        <div class="pending-hint">در حالت خودکار، اولین گزینه منطبق با کلمات مثبت انتخاب می‌شود؛ کلمات ممنوع همیشه اولویت دارند. اگر هیچ گزینه‌ای منطبق نباشد، رأیی ثبت نمی‌شود.</div>
        <label class="f">فاصله بررسی (ثانیه)</label>
        <input type="number" id="int" min="2" max="120" style="width:110px">
      </div>

      <button class="btn start" id="start" disabled>▶ شروع</button>
    </div>

    <div class="card groups" id="groups-card">
      <div class="tabs"><button id="tab-groups" class="on">گروه‌ها</button><button id="tab-sched">زمان‌بندی</button><button id="tab-rules">مرکز قوانین</button></div>

      <div class="pgw" id="pg-groups">
        <div class="gtop"><h2><span class="n">۳</span> گروه‌ها</h2><span class="count" id="count"></span></div>
        <div class="tools">
          <button class="btn small" id="scan" disabled>⟳ اسکن گروه‌ها</button>
          <input type="text" id="search" placeholder="جستجو در لیست...">
        </div>
        <div class="list" id="list"></div>
        <div class="gbot">
          <button class="btn ghost small" id="all">همه</button>
          <button class="btn ghost small" id="none">هیچ‌کدام</button>
          <input type="text" id="add" placeholder="افزودن دستی اسم گروه...">
          <button class="btn ghost small" id="addbtn">افزودن</button>
        </div>
      </div>

      <div class="pgw" id="pg-sched" style="display:none">
        <div class="list" style="flex:none;min-height:0;max-height:none;margin-bottom:14px"><div class="row" id="sch_on"><span class="name">برنامه هفتگی (کلاس‌های هر روز)</span><i class="sw"></i></div></div>
        <div class="chips" id="days"></div>
        <div id="classes"></div>
        <div class="gbot" style="margin-top:2px">
          <button class="btn small" id="addc">+ افزودن کلاس</button>
          <button class="btn ghost small" id="off">😴 امروز تعطیل</button>
        </div>
        <div class="sstate" id="sstate"></div>
        <div class="hint">وقتی برنامه روشن است، ربات فقط در ساعت هر کلاس سراغ همان گروه می‌رود و بیرون از آن منتظر می‌ماند. اگر برنامه خاموش باشد، گروه‌های تیک‌خورده در تب «گروه‌ها» همیشه زیر نظرند. گروه‌ها را اول با «اسکن گروه‌ها» پیدا کن.</div>
      </div>

      <div class="pgw rules-page" id="pg-rules" style="display:none">
        <div class="rules-intro"><div class="rules-orb">✦</div><div><h2>Smart Rules Engine</h2><p>برای هر گروه قانون مستقل بساز؛ در صورت نبود قانون اختصاصی، تنظیمات عمومی استفاده می‌شود.</p></div></div>
        <label class="f" for="rule_chat">گروه موردنظر</label><select id="rule_chat" class="rule-select"><option value="">ابتدا گروه‌ها را اسکن کن</option></select>
        <div class="rule-grid"><label class="f">کلمات مجاز <small>با کاما جدا کن</small><input id="rule_inc" type="text" placeholder="مثلاً: حاضر، شرکت کردم"></label><label class="f">کلمات ممنوع <small>اولویت با این فهرست است</small><input id="rule_exc" type="text" placeholder="مثلاً: غایب، نیستم"></label></div>
        <div class="rule-actions"><button class="btn" id="rule_save">ذخیره قانون گروه</button><button class="btn ghost" id="rule_reset">استفاده از قوانین عمومی</button><span id="rule_status" class="pending-hint">قوانین هر گروه جداگانه ذخیره می‌شوند.</span></div>
        <div class="rule-summary" id="rule_summary">یک گروه انتخاب کن تا قوانین فعلی آن نمایش داده شوند.</div>
      </div>
    </div>
  </div>

  <div class="card pending-card-wrap" id="pending-card">
    <div class="pending-head"><div><h2 style="margin-bottom:3px">تأییدهای در انتظار</h2><div class="pending-hint" id="approval_hint">روشن: تأیید دستی | خاموش: انتخاب خودکار بر اساس کلیدواژه‌ها</div></div><button class="approval-toggle" id="approval_toggle" type="button" aria-pressed="true"><span class="toggle-track"><i></i></span><span id="approval_toggle_text">روشن</span></button></div>
    <div id="pending"><div class="empty">فعلاً پیشنهادی برای بررسی وجود ندارد.</div></div>
  </div>

  <div class="card log-card-wrap" id="log-card">
    <h2 style="margin-bottom:10px">گزارش فعالیت</h2>
    <div class="log" id="log"></div>
  </div>
</div>

<div class="command-overlay" id="command-overlay" role="dialog" aria-modal="true" aria-label="جست‌وجو و فرمان سریع"><div class="command-box"><input id="command-input" type="text" placeholder="جست‌وجوی بخش، گروه یا عملیات…" autocomplete="off"><div class="command-results" id="command-results"></div><div class="command-hint">برای بستن Esc را بزن · برای حرکت از کلیدهای جهت‌دار استفاده کن</div></div></div>
<div class="studio-overlay" id="theme-studio" role="dialog" aria-modal="true"><div class="studio-box"><div class="studio-head"><h2>🎨 استودیو پوسته HAZER</h2><span class="sp"></span><button class="studio-close" data-close="theme-studio">×</button></div><div class="studio-grid"><div class="studio-tile"><h3>رنگ‌های اختصاصی</h3><p>رنگ پس‌زمینه، سطح کارت‌ها و رنگ تأکیدی را انتخاب کن. تنظیمات فقط روی همین دستگاه ذخیره می‌شود.</p><label class="studio-color">پس‌زمینه<input type="color" id="custom-bg" value="#0b1120"></label><label class="studio-color">سطح کارت<input type="color" id="custom-surface" value="#172554"></label><label class="studio-color">رنگ اصلی<input type="color" id="custom-primary" value="#2563eb"></label><label class="studio-color">رنگ تأکیدی<input type="color" id="custom-accent" value="#38bdf8"></label><label class="studio-color">رنگ متن<input type="color" id="custom-text" value="#f8fafc"></label><div class="studio-actions"><button class="btn" id="apply-custom-theme">اعمال پوسته اختصاصی</button><button class="btn ghost" id="reset-custom-theme">بازنشانی</button></div></div><div class="studio-tile"><h3>پوسته‌های آماده</h3><p>یکی از ده پوسته اصلی را سریع انتخاب کن. انتخاب پوسته‌های آماده مستقل از تنظیمات اختصاصی است.</p><div class="studio-actions" id="theme-presets"></div><div class="studio-status" id="theme-status"></div></div></div></div></div>
<div class="studio-overlay" id="automation-studio" role="dialog" aria-modal="true"><div class="studio-box"><div class="studio-head"><h2>⚙ استودیو اتوماسیون</h2><span class="sp"></span><button class="studio-close" data-close="automation-studio">×</button></div><div class="studio-grid"><div class="studio-tile"><h3>پیکربندی اجرای قوانین</h3><p>این بخش تنظیمات واقعی موتور فعلی را تغییر می‌دهد؛ هیچ قانون جدیدی بدون ذخیره و تأیید شما اجرا نمی‌شود.</p><label class="studio-color">کلیدواژه‌های مجاز<input id="auto-include" type="text" placeholder="مثلاً حاضر، موافق"></label><label class="studio-color">کلیدواژه‌های ممنوع<input id="auto-exclude" type="text" placeholder="مثلاً غایب، مخالف"></label><label class="studio-color">فاصله بررسی (ثانیه)<input id="auto-interval" type="number" min="2" max="120" value="5"></label><div class="studio-actions"><button class="btn" id="auto-save">ذخیره تنظیمات</button><button class="btn ghost" id="auto-open-rules">مدیریت قوانین گروهی</button></div><div class="studio-status" id="auto-status"></div></div><div class="studio-tile"><h3>وضعیت زمان‌بندی</h3><p>زمان‌بندی از همان برنامه هفتگی اصلی HAZER استفاده می‌کند. اینجا فقط وضعیت آن را سریع کنترل کن.</p><div class="monitor-stat"><small>وضعیت برنامه هفتگی</small><strong id="auto-schedule-state">—</strong></div><div class="studio-actions"><button class="btn" id="auto-schedule-toggle">تغییر وضعیت زمان‌بندی</button><button class="btn ghost" id="auto-open-schedule">رفتن به برنامه هفتگی</button></div><p style="margin-top:12px">قانون مهم: کلیدواژه‌های ممنوع همیشه بر کلیدواژه‌های مجاز اولویت دارند.</p></div></div></div></div>
<div class="studio-overlay" id="live-monitor" role="dialog" aria-modal="true"><div class="studio-box"><div class="studio-head"><h2>◉ مانیتور زنده</h2><span class="sp"></span><button class="studio-close" data-close="live-monitor">×</button></div><div class="monitor-grid"><div class="monitor-stat"><small>اتصال</small><strong id="mon-connection">—</strong></div><div class="monitor-stat"><small>پردازش</small><strong id="mon-worker">—</strong></div><div class="monitor-stat"><small>گروه‌ها</small><strong id="mon-groups">—</strong></div><div class="monitor-stat"><small>در انتظار بررسی</small><strong id="mon-pending">—</strong></div><div class="monitor-stat"><small>رویدادهای ثبت‌شده</small><strong id="mon-events">—</strong></div><div class="monitor-stat"><small>وضعیت اسکن</small><strong id="mon-scan">—</strong></div></div><div class="studio-tile" style="margin-top:12px"><h3>آخرین رویداد</h3><div id="mon-last-event" class="muted">در انتظار داده…</div></div><div class="studio-status" id="mon-updated">به‌روزرسانی با چرخه وضعیت برنامه انجام می‌شود.</div></div></div>
<input id="backup-file" type="file" accept="application/json,.json" hidden>
<script>
const TOKEN="__TOKEN__";
const $=id=>document.getElementById(id);
const fa=n=>Number(n).toLocaleString('fa-IR');
const faS=s=>String(s).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[d]);
const norm=s=>(s||'').toLowerCase().replace(/ي/g,'ی').replace(/ك/g,'ک').replace(/[\u200c\s]/g,'');
async function api(path,body){
  const r=await fetch(path,{method:body===undefined?'GET':'POST',
    headers:{'X-Token':TOKEN,'Content-Type':'application/json'},
    body:body===undefined?undefined:JSON.stringify(body)});
  if(!r.ok) throw new Error(r.status);
  return r.json();
}
let S=null,chats=[],chatsVer=-1,logVer=-1,inited=false,fails=0;
let sched={on:false,week:[[],[],[],[],[],[],[]]},schedApp=null;
let groupRules={};
const DAYS=['ش','ی','د','س','چ','پ','ج'];
let editDay=(new Date().getDay()+1)%7;

const STATUS={idle:['متصل نیست',''],connecting:['در حال اتصال...','busy'],login:['وارد حساب شو (شماره + کد)','busy'],
  connected:['متصل ✓','ok'],error:['خطا در اتصال','bad'],closed:['مرورگر بسته شد','bad']};

function settingsBody(){return {include:$('inc').value,exclude:$('exc').value,interval:$('int').value}}

function renderSeg(){
  const seg=$('seg'); seg.innerHTML='';
  S.apps.forEach(a=>{
    const b=document.createElement('button'); b.textContent=a; if(a===S.app) b.className='on';
    b.onclick=()=>api('/api/app',{app:a}); seg.append(b);
  });
}
function updCount(){
  const sel=chats.filter(c=>c.s).length;
  $('count').textContent='انتخاب شده: '+fa(sel)+' از '+fa(chats.length);
}
function renderList(){
  const box=$('list'); box.innerHTML='';
  const q=norm($('search').value); let shown=0;
  chats.forEach(c=>{
    if(q && !norm(c.n).includes(q)) return; shown++;
    const lab=document.createElement('label'); lab.className='row'+(c.s?' on':'');
    const cb=document.createElement('input'); cb.type='checkbox'; cb.checked=c.s;
    cb.onchange=()=>{c.s=cb.checked; lab.classList.toggle('on',c.s); api('/api/select',{name:c.n,value:c.s}); updCount();};
    const bx=document.createElement('span'); bx.className='box';
    const nm=document.createElement('span'); nm.className='name'; nm.textContent=c.n;
    lab.append(cb,bx,nm); box.append(lab);
  });
  if(!shown){
    const e=document.createElement('div'); e.className='empty';
    e.innerHTML=chats.length?'<b>🔍</b>موردی پیدا نشد':'<b>👥</b>هنوز گروهی نیست.<br>وصل شو و «اسکن گروه‌ها» را بزن<br>یا اسم را دستی اضافه کن.';
    box.append(e);
  }
  updCount();
}
function renderApprovalToggle(){
  const enabled=!!S.approvals_enabled, b=$('approval_toggle');
  b.classList.toggle('off',!enabled); b.setAttribute('aria-pressed',String(enabled));
  $('approval_toggle_text').textContent=enabled?'روشن · انتخاب دستی':'خاموش · انتخاب خودکار';
  $('approval_hint').textContent=enabled
    ?'حالت دستی: گزینه منطبق با کلیدواژه‌ها پیشنهاد می‌شود و فقط پس از تأیید تو انتخاب خواهد شد.'
    :'حالت خودکار: اولین گزینه منطبق با کلیدواژه‌های مثبت و بدون کلمات ممنوع، خودکار انتخاب می‌شود. اگر گزینه منطبق نباشد، رأیی ثبت نمی‌شود.';
}
$('approval_toggle').onclick=async()=>{
  const next=!S.approvals_enabled; $('approval_toggle').disabled=true;
  try{await api('/api/approvals',{enabled:next});S.approvals_enabled=next;renderApprovalToggle();}
  catch(e){$('approval_hint').textContent='تغییر وضعیت انجام نشد: '+e.message;}
  finally{$('approval_toggle').disabled=false;}
};
function renderPending(){
  const box=$('pending'); box.innerHTML='';
  const items=S.pending||[];
  if(!items.length){box.innerHTML='<div class="empty">فعلاً پیشنهادی برای بررسی وجود ندارد.</div>';return;}
  items.forEach(item=>{
    const row=document.createElement('div');row.className='pending-card';
    const txt=document.createElement('div');txt.className='ptext';
    const strong=document.createElement('strong');strong.textContent=item.text;
    const meta=document.createElement('small');meta.textContent='گروه: '+item.chat+' • '+item.created;
    txt.append(strong,document.createElement('br'),meta);
    const yes=document.createElement('button');yes.className='btn';yes.textContent='تأیید و ثبت';yes.disabled=false;yes.onclick=()=>api('/api/approve',{id:item.id});
    const no=document.createElement('button');no.className='btn ghost';no.textContent='رد پیشنهاد';no.onclick=()=>api('/api/skip',{id:item.id});
    row.append(txt,yes,no);box.append(row);
  });
}

function renderLog(){
  const box=$('log'), atEnd=box.scrollTop+box.clientHeight>=box.scrollHeight-30;
  box.innerHTML='';
  S.log.forEach(l=>{
    const d=document.createElement('div');
    const t=document.createElement('span'); t.className='t'; t.textContent=l.t;
    const m=document.createElement('span'); m.textContent=l.m;
    if(l.m.includes('✅')) m.className='ok'; else if(/خطا|نشد|بسته/.test(l.m)) m.className='warn';
    d.append(t,m); box.append(d);
  });
  if(atEnd) box.scrollTop=box.scrollHeight;
}

/* ---------------- برنامه هفتگی ---------------- */
function saveSched(){api('/api/sched',{sched:sched});}
function renderSched(){
  $('sch_on').classList.toggle('on',!!sched.on);
  const d=$('days'); d.innerHTML='';
  DAYS.forEach((n,i)=>{
    const c=document.createElement('div');
    c.className='chip'+(i===editDay?' on':'')+(sched.week[i].length?' has':'');
    c.textContent=n; c.onclick=()=>{editDay=i;renderSched();}; d.append(c);
  });
  const box=$('classes'); box.innerHTML='';
  const arr=sched.week[editDay];
  if(!arr.length){
    const e=document.createElement('div'); e.className='empty'; e.style.padding='26px 10px';
    e.innerHTML='<b>🗓️</b>برای این روز کلاسی نیست.<br>«افزودن کلاس» را بزن.'; box.append(e);
  }
  arr.forEach((c,idx)=>{
    const w=document.createElement('div'); w.className='cls';
    const top=document.createElement('div'); top.className='top';
    const sel=document.createElement('select');
    const names=chats.map(x=>x.n); if(c.chat && !names.includes(c.chat)) names.push(c.chat);
    names.forEach(n=>{const o=document.createElement('option'); o.value=n; o.textContent=n; if(n===c.chat) o.selected=true; sel.append(o);});
    sel.onchange=()=>{c.chat=sel.value; saveSched();};
    const del=document.createElement('button'); del.className='del'; del.textContent='✕';
    del.onclick=()=>{arr.splice(idx,1); saveSched(); renderSched();};
    top.append(sel,del);
    const two=document.createElement('div'); two.className='two';
    const mk=(lab,key)=>{
      const l=document.createElement('label'); l.textContent=lab;
      const i=document.createElement('input'); i.type='time'; i.value=c[key];
      i.onchange=()=>{if(i.value){c[key]=i.value; saveSched();}};
      l.append(i); return l;
    };
    two.append(mk('شروع','from'),mk('پایان','to'));
    w.append(top,two); box.append(w);
  });
}
function renderState(){
  const s=S.now||{}; let t='';
  if(s.kind==='off') t='😴 امروز تعطیل است؛ ربات تا فردا کاری نمی‌کند.';
  else if(s.kind==='manual') t='برنامه هفتگی خاموش است؛ گروه‌های تیک‌خورده همیشه زیر نظرند.';
  else if(s.kind==='now') t='🟢 الان کلاس «'+s.chat+'» است (تا '+faS(s.to)+').';
  else if(s.kind==='next'){
    const m=s.mins, mm=m>=60?fa(Math.floor(m/60))+' ساعت و '+fa(m%60)+' دقیقه':fa(m)+' دقیقه';
    t='⏭ کلاس بعدی: «'+s.chat+'» ساعت '+faS(s.from)+' ('+mm+' دیگر)';
  }
  else if(s.kind==='done') t='امروز کلاس دیگری نمانده.';
  else t='امروز کلاسی نیست.';
  $('sstate').textContent=t;
  $('off').textContent=S.off?'↩ لغو تعطیلی امروز':'😴 امروز تعطیل';
}
$('sch_on').onclick=()=>{sched.on=!sched.on; saveSched(); renderSched();};
$('addc').onclick=()=>{
  sched.week[editDay].push({chat:chats.length?chats[0].n:'',from:'08:00',to:'09:30'});
  if(!chats.length){sched.week[editDay].pop(); alert('اول گروه‌ها را اسکن کن یا اسم گروه را دستی اضافه کن.'); return;}
  if(!sched.on) sched.on=true;
  saveSched(); renderSched();
};
$('off').onclick=()=>api('/api/off',{});
function renderRuleGroups(){
  const sel=$('rule_chat'), old=sel.value; sel.innerHTML='';
  const list=chats.map(x=>x.n);
  if(!list.length){const o=document.createElement('option');o.value='';o.textContent='ابتدا گروه‌ها را اسکن کن';sel.append(o);return;}
  list.forEach(n=>{const o=document.createElement('option');o.value=n;o.textContent=n;sel.append(o);});
  if(list.includes(old))sel.value=old; loadRuleEditor();
}
function loadRuleEditor(){
  const name=$('rule_chat').value, r=groupRules[name]||{};
  $('rule_inc').value=r.include||''; $('rule_exc').value=r.exclude||'';
  $('rule_summary').textContent=r.include?'برای «'+name+'» قانون اختصاصی فعال است.':'برای «'+name+'» قانون اختصاصی ثبت نشده؛ تنظیمات عمومی اعمال می‌شوند.';
}
function showTab(t){
  $('pg-groups').style.display=t==='groups'?'flex':'none';
  $('pg-sched').style.display=t==='sched'?'flex':'none';
  $('pg-rules').style.display=t==='rules'?'flex':'none';
  $('tab-groups').className=t==='groups'?'on':''; $('tab-sched').className=t==='sched'?'on':''; $('tab-rules').className=t==='rules'?'on':'';
  if(t==='rules')renderRuleGroups();
}
$('tab-groups').onclick=()=>showTab('groups');
$('tab-sched').onclick=()=>showTab('sched');
$('tab-rules').onclick=()=>showTab('rules');
$('rule_chat').onchange=loadRuleEditor;
$('rule_save').onclick=async()=>{const chat=$('rule_chat').value;if(!chat){$('rule_status').textContent='ابتدا گروه را انتخاب کن.';return;}try{await api('/api/rules',{chat,include:$('rule_inc').value,exclude:$('rule_exc').value});groupRules[chat]={include:$('rule_inc').value,exclude:$('rule_exc').value};if(!groupRules[chat].include.trim())delete groupRules[chat];loadRuleEditor();$('rule_status').textContent='قانون ذخیره شد.';}catch(e){$('rule_status').textContent='خطا: '+e.message;}};
$('rule_reset').onclick=async()=>{const chat=$('rule_chat').value;if(!chat)return;try{await api('/api/rules',{chat,include:'',exclude:''});delete groupRules[chat];loadRuleEditor();$('rule_status').textContent='قانون اختصاصی حذف شد؛ قوانین عمومی فعال‌اند.';}catch(e){$('rule_status').textContent='خطا: '+e.message;}};

function render(){
  $('kpi_connection').textContent=S.connected?'متصل':'قطع';
  $('kpi_groups').textContent=fa((S.chats||[]).length);
  $('kpi_pending').textContent=fa((S.pending||[]).length);
  $('kpi_events').textContent=fa((S.log||[]).length);
  groupRules=S.group_rules||{};
  if(!inited){inited=true;$('inc').value=S.settings.include;$('exc').value=S.settings.exclude;$('int').value=S.settings.interval;}
  renderSeg();
  const [txt,cls]=STATUS[S.status]||STATUS.idle;
  $('st').textContent=txt; $('pill').className='pill '+cls;
  const busy=S.status==='connecting'||S.status==='login';
  $('connect').disabled=busy; $('connect').textContent=S.connected?'اتصال مجدد':'اتصال و ورود';
  $('ready').disabled=S.status!=='login';
  $('scan').disabled=!S.connected||S.scanning; $('scan').textContent=S.scanning?'در حال اسکن...':'⟳ اسکن گروه‌ها';
  const st=$('start'); st.disabled=!S.connected; st.className='btn '+(S.active?'stop':'start'); st.textContent=S.active?'■ توقف':'▶ شروع';
  const appChanged=S.app!==schedApp;
  if(appChanged){schedApp=S.app; sched=JSON.parse(JSON.stringify(S.sched));}
  if(S.chats_ver!==chatsVer){chatsVer=S.chats_ver; chats=S.chats; renderList(); renderSched(); renderRuleGroups();}
  else if(appChanged) renderSched();
  if(S.log_ver!==logVer){logVer=S.log_ver; renderLog();}
  renderState();
  renderPending();
  renderApprovalToggle();
  renderDashboardExtras();
  renderMonitor();
  $('auto-schedule-state').textContent=S.sched?.on?'فعال':'غیرفعال';
}

function updatePremiumClock(){
 const now=new Date(), pad=n=>String(n).padStart(2,'0');
 $('big-clock').textContent=pad(now.getHours())+':'+pad(now.getMinutes())+':'+pad(now.getSeconds());
 try{
  $('jalali-date').textContent=new Intl.DateTimeFormat('fa-IR-u-ca-persian',{year:'numeric',month:'long',day:'numeric'}).format(now);
  $('gregorian-date').textContent=new Intl.DateTimeFormat('fa-IR-u-ca-gregory',{year:'numeric',month:'short',day:'2-digit'}).format(now);
  $('weekday-name').textContent=new Intl.DateTimeFormat('fa-IR',{weekday:'long'}).format(now);
  $('timezone-name').textContent=Intl.DateTimeFormat().resolvedOptions().timeZone||'محلی';
 }catch(e){$('jalali-date').textContent=now.toLocaleDateString();$('weekday-name').textContent='—';}
}
function renderDashboardExtras(){
 if(!S)return;
 const logs=(S.log||[]).slice().reverse();
 const timeline=$('timeline');
 if(timeline){timeline.innerHTML='';if(!logs.length)timeline.innerHTML='<div class="muted">هنوز رویدادی ثبت نشده است.</div>';logs.slice(0,6).forEach(item=>{const row=document.createElement('div');row.className='timeline-item';const dot=document.createElement('i');const tm=document.createElement('time');tm.textContent=item.t||'--:--';const msg=document.createElement('span');msg.textContent=item.m||'';row.append(dot,tm,msg);timeline.appendChild(row);});}
 const notices=[];
 notices.push({cls:S.connected?'ok':'warn',text:S.connected?'اتصال پیام‌رسان فعال است.':'پیام‌رسان متصل نیست.'});
 if((S.pending||[]).length)notices.push({cls:'warn',text:fa(S.pending.length)+' پیشنهاد در انتظار بررسی شماست.'});
 if(S.active)notices.push({cls:'ok',text:'نظارت و پردازش طبق تنظیمات فعال است.'});
 if(S.status==='error'||S.status==='closed')notices.push({cls:'bad',text:'وضعیت اتصال نیازمند بررسی است.'});
 if(!S.active&&!S.pending?.length)notices.push({cls:'',text:'در حال حاضر عملیات معوقی گزارش نشده است.'});
 $('notice-list').innerHTML='';notices.slice(0,4).forEach(n=>{const d=document.createElement('div');d.className='notice '+n.cls;d.textContent=n.text;$('notice-list').appendChild(d);});
 const buckets=[['اتصال',/اتصال|متصل|ورود/i],['گروه‌ها',/گروه|چت|اسکن/i],['قوانین و نظرسنجی',/قانون|گزینه|نظرسنجی|کلیدواژه/i],['تأییدها',/تأیید|پیشنهاد|رد شد/i]];
 const counts=buckets.map(([name,re])=>[name,(S.log||[]).filter(x=>re.test(x.m||'')).length]);const max=Math.max(1,...counts.map(x=>x[1]));
 $('analytics-bars').innerHTML='';counts.forEach(([name,count])=>{const row=document.createElement('div');row.className='bar-row';const label=document.createElement('span');label.textContent=name;const track=document.createElement('div');track.className='bar-track';const fill=document.createElement('div');fill.className='bar-fill';fill.style.width=(count/max*100)+'%';track.appendChild(fill);const val=document.createElement('b');val.textContent=fa(count);row.append(label,track,val);$('analytics-bars').appendChild(row);});
}
const commandItems=[
 {label:'رفتن به داشبورد',target:'dashboard',keys:'خانه داشبورد'},
 {label:'اتصال پیام‌رسان‌ها',target:'connect-card',keys:'اتصال روبیکا شاد'},
 {label:'مدیریت گروه‌ها و زمان‌بندی',target:'groups-card',keys:'گروه کلاس زمان بندی'},
 {label:'مرکز قوانین',target:'groups-card',keys:'قوانین کلیدواژه'},
 {label:'تأییدهای در انتظار',target:'pending-card',keys:'تایید پیشنهاد'},
 {label:'گزارش فعالیت',target:'log-card',keys:'گزارش لاگ فعالیت'}
];
function openCommand(){ $('command-overlay').classList.add('open');$('command-input').value='';renderCommandResults('');setTimeout(()=>$('command-input').focus(),20); }
function closeCommand(){ $('command-overlay').classList.remove('open');$('global-search').focus(); }
function renderCommandResults(query){const q=norm(query);const box=$('command-results');box.innerHTML='';let rows=commandItems.filter(x=>!q||norm(x.label+' '+x.keys).includes(q));if(q){chats.filter(c=>norm(c.n).includes(q)).slice(0,8).forEach(c=>rows.push({label:'گروه: '+c.n,target:'groups-card',keys:'group'}));}rows.forEach(x=>{const b=document.createElement('button');b.type='button';b.textContent=x.label;b.onclick=()=>{closeCommand();const el=$(x.target);if(el)el.scrollIntoView({behavior:'smooth',block:'start'});if(x.keys==='قوانین کلیدواژه')showTab('rules');};box.appendChild(b);});if(!rows.length)box.innerHTML='<div class="command-hint">موردی پیدا نشد.</div>';}
$('global-search').addEventListener('click',openCommand);$('command-input').addEventListener('input',e=>renderCommandResults(e.target.value));
$('command-overlay').addEventListener('click',e=>{if(e.target===$('command-overlay'))closeCommand();});
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openCommand();}if(e.key==='Escape'&&$('command-overlay').classList.contains('open'))closeCommand();});
document.querySelectorAll('[data-jump]').forEach(b=>b.addEventListener('click',()=>{const el=$(b.dataset.jump);if(el)el.scrollIntoView({behavior:'smooth',block:'start'});}));
$('export-logs').addEventListener('click',()=>{const payload={product:'HAZER Pro Ultra',version:'6.0',exported_at:new Date().toISOString(),events:S?.log||[]};const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json;charset=utf-8'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='hazer-activity-'+new Date().toISOString().slice(0,10)+'.json';a.click();URL.revokeObjectURL(url);});
$('customize-dashboard').addEventListener('click',()=>{const ids=['clock-panel','insights-panel'];const hidden=ids.some(id=>!$(id).classList.contains('dash-hidden'));ids.forEach(id=>$(id).classList.toggle('dash-hidden',hidden));$('customize-dashboard').textContent=hidden?'نمایش ویجت‌ها':'شخصی‌سازی';try{localStorage.setItem('hazer_dash_compact',hidden?'1':'0');}catch(e){}});
try{if(localStorage.getItem('hazer_dash_compact')==='1'){['clock-panel','insights-panel'].forEach(id=>$(id).classList.add('dash-hidden'));$('customize-dashboard').textContent='نمایش ویجت‌ها';}}catch(e){}

async function tick(){
  try{S=await api('/api/state'); fails=0; $('banner').style.display='none'; render();}
  catch(e){ if(++fails>=3) $('banner').style.display='block'; }
  setTimeout(tick,1000);
}
$('connect').onclick=()=>api('/api/connect',{});
$('ready').onclick=()=>api('/api/ready',{});
$('scan').onclick=()=>{$('scan').disabled=true;api('/api/scan',{});};
$('start').onclick=()=>api(S.active?'/api/stop':'/api/start',settingsBody());
['inc','exc','int'].forEach(i=>$(i).onchange=()=>api('/api/settings',settingsBody()));
$('search').oninput=renderList;
function setVisible(v){
  const q=norm($('search').value), names=chats.filter(c=>!q||norm(c.n).includes(q)).map(c=>c.n);
  chats.forEach(c=>{if(names.includes(c.n)) c.s=v;}); renderList(); api('/api/select',{names:names,value:v});
}
$('all').onclick=()=>setVisible(true);
$('none').onclick=()=>setVisible(false);
function addChat(){const v=$('add').value.trim(); if(!v) return; api('/api/add',{name:v}); $('add').value='';}
$('addbtn').onclick=addChat;
$('add').onkeydown=e=>{if(e.key==='Enter') addChat();};
document.querySelectorAll('.sidebar button[data-target]').forEach(btn=>btn.addEventListener('click',()=>{
  document.querySelectorAll('.sidebar button').forEach(x=>x.classList.remove('active'));
  btn.classList.add('active');const target=$(btn.dataset.target);if(target)target.scrollIntoView({behavior:'smooth',block:'start'});
}));
$('quit').onclick=async()=>{try{await api('/api/quit',{});}catch(e){} document.body.innerHTML='<div style="display:grid;place-items:center;height:100vh;color:#9cbab4">برنامه بسته شد. می‌توانی این پنجره را ببندی.</div>';};
// HAZER 5.3.2 — ten themes, Persian-only interface
const themeOptions=[
 {id:'aurora',fa:'آرورا'},
 {id:'graphite',fa:'گرافیتی'},
 {id:'platinum',fa:'پلاتینیوم'},
 {id:'midnight_luxury',fa:'میدنایت لاکچری'},
 {id:'emerald_finance',fa:'زمردی'},
 {id:'purple_nebula',fa:'سحابی بنفش'},
 {id:'arctic_minimal',fa:'قطبی مینیمال'},
 {id:'sunset_fusion',fa:'غروب'},
 {id:'obsidian_red',fa:'ابسیدین قرمز'},
 {id:'ocean_breeze',fa:'نسیم اقیانوس'}
];
let themeIndex=0;
function applyTheme(id){const selected=themeOptions.find(t=>t.id===id)||themeOptions[0];const root=document.documentElement;['--theme-bg','--surface-a','--surface-b','--theme-primary','--theme-accent','--theme-text','--theme-border'].forEach(k=>root.style.removeProperty(k));root.dataset.theme=selected.id;themeIndex=themeOptions.findIndex(t=>t.id===selected.id);const button=$('theme-toggle');if(button){button.textContent='🎨 تم: '+selected.fa;button.setAttribute('aria-label','پوسته فعلی: '+selected.fa);}try{localStorage.setItem('hazer_theme',selected.id);}catch(e){}}
let savedThemeId='aurora';
try{savedThemeId=localStorage.getItem('hazer_theme')||'aurora';const found=themeOptions.findIndex(t=>t.id===savedThemeId);if(found>=0)themeIndex=found;}catch(e){}
if(savedThemeId!=='custom')applyTheme(themeOptions[themeIndex].id);
$('theme-toggle').addEventListener('click',()=>{themeIndex=(themeIndex+1)%themeOptions.length;applyTheme(themeOptions[themeIndex].id);});
// 6.0: Studio overlays and custom theme persistence
function openStudio(id){$(id).classList.add('open');}
function closeStudio(id){$(id).classList.remove('open');}
document.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>closeStudio(b.dataset.close)));
document.querySelectorAll('.studio-overlay').forEach(o=>o.addEventListener('click',e=>{if(e.target===o)closeStudio(o.id);}));
$('open-theme-studio').onclick=()=>openStudio('theme-studio');
$('open-automation').onclick=()=>{if(S){$('auto-include').value=S.settings.include;$('auto-exclude').value=S.settings.exclude;$('auto-interval').value=S.settings.interval;$('auto-schedule-state').textContent=S.sched.on?'فعال':'غیرفعال';}openStudio('automation-studio');};
$('open-monitor').onclick=()=>openStudio('live-monitor');
function applyCustomTheme(c){const root=document.documentElement;root.dataset.theme='custom';root.style.setProperty('--theme-bg',c.bg);root.style.setProperty('--surface-a',c.surface);root.style.setProperty('--surface-b',c.surface);root.style.setProperty('--theme-primary',c.primary);root.style.setProperty('--theme-accent',c.accent);root.style.setProperty('--theme-text',c.text);root.style.setProperty('--theme-border',c.accent+'55');document.body.style.color=c.text;try{localStorage.setItem('hazer_custom_theme',JSON.stringify(c));localStorage.setItem('hazer_theme','custom');}catch(e){}$('theme-status').textContent='پوسته اختصاصی اعمال و ذخیره شد.';}
function readCustomTheme(){return {bg:$('custom-bg').value,surface:$('custom-surface').value,primary:$('custom-primary').value,accent:$('custom-accent').value,text:$('custom-text').value};}
function fillCustomTheme(c){$('custom-bg').value=c.bg;$('custom-surface').value=c.surface;$('custom-primary').value=c.primary;$('custom-accent').value=c.accent;$('custom-text').value=c.text;}
const defaultCustom={bg:'#0b1120',surface:'#172554',primary:'#2563eb',accent:'#38bdf8',text:'#f8fafc'};
try{const savedCustom=JSON.parse(localStorage.getItem('hazer_custom_theme')||'null');if(savedCustom&&localStorage.getItem('hazer_theme')==='custom'){fillCustomTheme(savedCustom);applyCustomTheme(savedCustom);}else fillCustomTheme(defaultCustom);}catch(e){fillCustomTheme(defaultCustom);}
$('apply-custom-theme').onclick=()=>applyCustomTheme(readCustomTheme());
$('reset-custom-theme').onclick=()=>{fillCustomTheme(defaultCustom);applyTheme('aurora');$('theme-status').textContent='پوسته به حالت پیش‌فرض بازگشت.';};
themeOptions.forEach(t=>{const b=document.createElement('button');b.className='btn ghost small';b.textContent=t.fa;b.onclick=()=>{applyTheme(t.id);$('theme-status').textContent='پوسته «'+t.fa+'» فعال شد.';};$('theme-presets').append(b);});
$('auto-save').onclick=async()=>{const interval=Math.max(2,Math.min(120,Number($('auto-interval').value)||5));$('auto-interval').value=interval;try{await api('/api/settings',{include:$('auto-include').value,exclude:$('auto-exclude').value,interval:String(interval)});$('inc').value=$('auto-include').value;$('exc').value=$('auto-exclude').value;$('int').value=String(interval);$('auto-status').textContent='تنظیمات موتور قوانین ذخیره شد.';}catch(e){$('auto-status').textContent='ذخیره ناموفق بود: '+e.message;}};
$('auto-open-rules').onclick=()=>{closeStudio('automation-studio');showTab('rules');$('groups-card').scrollIntoView({behavior:'smooth',block:'start'});};
$('auto-open-schedule').onclick=()=>{closeStudio('automation-studio');showTab('sched');$('groups-card').scrollIntoView({behavior:'smooth',block:'start'});};
$('auto-schedule-toggle').onclick=async()=>{if(!S)return;sched.on=!sched.on;await api('/api/sched',{sched});renderSched();$('auto-schedule-state').textContent=sched.on?'فعال':'غیرفعال';$('auto-status').textContent='وضعیت زمان‌بندی ذخیره شد.';};
function renderMonitor(){if(!S)return;$('mon-connection').textContent=S.connected?'متصل':'قطع';$('mon-worker').textContent=S.active?'در حال اجرا':'متوقف';$('mon-groups').textContent=fa((S.chats||[]).length);$('mon-pending').textContent=fa((S.pending||[]).length);$('mon-events').textContent=fa((S.log||[]).length);$('mon-scan').textContent=S.scanning?'در حال اسکن':'آماده';const last=(S.log||[]).slice(-1)[0];$('mon-last-event').textContent=last?(last.t+' — '+last.m):'هنوز رویدادی ثبت نشده است.';$('mon-updated').textContent='آخرین به‌روزرسانی: '+new Date().toLocaleTimeString('fa-IR');}
$('backup-export').onclick=async()=>{try{const data=await api('/api/backup');const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json;charset=utf-8'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='hazer-backup-'+new Date().toISOString().slice(0,10)+'.json';a.click();URL.revokeObjectURL(url);}catch(e){alert('تهیه نسخه پشتیبان ناموفق بود: '+e.message);}};
$('backup-import').onclick=()=>$('backup-file').click();
$('backup-file').onchange=async e=>{const file=e.target.files?.[0];if(!file)return;if(!confirm('بازیابی نسخه پشتیبان، تنظیمات و فهرست گروه‌های فعلی را جایگزین می‌کند. ادامه می‌دهی؟')){e.target.value='';return;}try{const data=JSON.parse(await file.text());await api('/api/restore',data);alert('بازیابی انجام شد. برنامه را یک‌بار ببند و دوباره اجرا کن تا همه بخش‌ها از نو بارگذاری شوند.');}catch(err){alert('بازیابی انجام نشد: '+err.message);}e.target.value='';};
function updateClock(){const el=$('clock');if(el)el.textContent=new Intl.DateTimeFormat('fa-IR',{hour:'2-digit',minute:'2-digit'}).format(new Date());updatePremiumClock();}
updateClock();setInterval(updateClock,1000);
tick();
</script>
</body>
</html>
"""


# ----------------------------------------------------------------------------
# اجرا
# ----------------------------------------------------------------------------
def main():
    ui_q = queue.Queue()
    worker = Worker(ui_q)
    state = State()
    worker.approvals_enabled = state.approvals_enabled
    worker.start()
    threading.Thread(target=pump_events, args=(state, ui_q), daemon=True).start()
    server, url = start_server(state, worker)

    proc = launch_window(url)
    t0 = time.time()
    try:
        while not state.quit:
            time.sleep(1)
            if proc is not None and proc.poll() is not None and time.time() - t0 > 6:
                break  # پنجره برنامه بسته شد
            if (proc is None or proc.poll() is not None) and state.seen_once \
                    and time.time() - state.last_seen > 180:
                break  # پنجره‌ای جواب نمی‌دهد
    except KeyboardInterrupt:
        pass
    try:
        state.save()
    except Exception:
        pass
    worker.stop_flag = True
    worker.cmd_q.put(("quit",))
    worker.join(timeout=4)
    os._exit(0)


if __name__ == "__main__":
    main()
