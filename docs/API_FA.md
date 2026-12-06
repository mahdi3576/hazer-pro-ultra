# قرارداد API

Base URL پیش‌فرض: `http://localhost:8000/api/v1`

| مسیر | روش | توضیح |
|---|---|---|
| `/auth/register` | POST | ثبت‌نام؛ اولین حساب مدیر اولیه |
| `/auth/login` | POST | ورود و دریافت JWT |
| `/auth/me` | GET | اطلاعات حساب جاری |
| `/auth/forgot-password` | POST | درخواست بازیابی ایمیل |
| `/auth/reset-password` | POST | ثبت گذرواژه جدید با توکن |
| `/groups` | GET/POST | فهرست و ایجاد گروه |
| `/groups/{id}` | PATCH/DELETE | ویرایش و حذف گروه |
| `/polls` | GET/POST | فهرست و ایجاد نظرسنجی |
| `/schedules` | GET/POST | زمان‌بندی |
| `/rules` | GET/POST | قوانین کلیدواژه |
| `/logs` | GET/POST | رویدادها |
| `/analytics/summary` | GET | آمار شخصی یا سیستمی مدیر |
| `/backup/export` | GET | خروجی داده‌های حساب |
| `/backup/import` | POST | ورود نسخه پشتیبان |
| `/notifications/device` | POST | ثبت توکن Expo |
| `/notifications` | GET | فهرست اعلان‌ها |
| `/notifications/test` | POST | ارسال اعلان آزمایشی |

تمام مسیرها به‌جز health و auth نیازمند هدر `Authorization: Bearer <token>` هستند. داده‌های منابع به کاربر واردشده محدود می‌شوند. فقط مسیر `/admin/users` نیازمند نقش مدیر است.
