# قرارداد API

Base URL پیش‌فرض: `http://localhost:8000/api/v1`

تمام مسیرها به‌جز `/health`، ثبت‌نام، ورود، درخواست بازیابی و تغییر گذرواژه به هدر `Authorization: Bearer <token>` نیاز دارند.

| مسیر | روش | توضیح |
|---|---|---|
| `/auth/register` | POST | ثبت‌نام؛ اولین حساب مدیر اولیه |
| `/auth/login` | POST | ورود و دریافت JWT |
| `/auth/me` | GET | اطلاعات حساب جاری |
| `/auth/forgot-password` | POST | ارسال توکن بازیابی در صورت پیکربندی SMTP |
| `/auth/reset-password` | POST | ثبت گذرواژه جدید با توکن یک‌بارمصرف |
| `/groups` | GET/POST | فهرست و ایجاد گروه |
| `/groups/{id}` | PATCH/DELETE | ویرایش و حذف گروه |
| `/polls` | GET/POST | مدیریت اطلاعات نظرسنجی |
| `/schedules` | GET/POST | مدیریت زمان‌بندی |
| `/rules` | GET/POST | مدیریت قوانین کلیدواژه |
| `/rules/evaluate` | POST | آزمایش قانون؛ کلمات ممنوع اولویت دارند و هیچ اقدامی انجام نمی‌شود |
| `/logs` | GET/POST | رویدادها |
| `/analytics/summary` | GET | آمار شخصی یا سیستمی مدیر |
| `/backup/export` | GET | خروجی داده‌های حساب |
| `/backup/import` | POST | ورود نسخه پشتیبان |
| `/notifications/device` | POST | ثبت توکن Expo |
| `/notifications` | GET | فهرست اعلان‌ها |
| `/notifications/{id}/read` | POST | علامت‌گذاری اعلان به‌عنوان خوانده‌شده |
| `/notifications/test` | POST | ارسال اعلان آزمایشی |
| `/admin/users` | GET | فهرست اطلاعات غیرمحرمانه کاربران؛ فقط مدیر |
| `/sync/desktop` | GET/PUT | دریافت یا ثبت Snapshot دسکتاپ و نگاشت گروه‌ها، قوانین و زمان‌بندی‌ها |

شناسه مالک از JWT استخراج می‌شود و کلاینت نمی‌تواند `owner_id` یا نقش خود را تعیین کند. مدیر اولیه فقط با ثبت‌نام اولین حساب ساخته می‌شود. کاربران عادی فقط رکوردهای خود را می‌بینند.
