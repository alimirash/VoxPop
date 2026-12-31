# راهنمای VoxPop

تایپ صوتی زنده و محلی برای Ubuntu GNOME (Wayland) و Windows 10/11. با `Ctrl+Q` شروع به صحبت می‌کنی، متن در کادر فعال نوشته می‌شود و با `Ctrl+Q` دوباره تمام می‌شود. در حالت پیش‌فرض TinyASR کاملاً روی همین سیستم اجرا می‌شود و صدای تو به اینترنت فرستاده نمی‌شود. جزئیات نصب و همه‌ی تنظیمات در [README.md](../README.md) است.

## استفاده

1. روی یک کادر متن کلیک کن و `Ctrl+Q` بزن.
2. حرف بزن. کلمات موقت با زیرخط (preedit در IBus) نشان داده می‌شوند و کلمات نهایی ثبت می‌شوند؛ متنِ قبلاً ثبت‌شده دوباره نوشته نمی‌شود.
3. دوباره `Ctrl+Q` بزن تا صدا قطع شود و متن نهایی ثبت شود.

کپسول کوچک پایین صفحه وضعیت را نشان می‌دهد:

- آبی = در حال شنیدن (نوارهای سفید با شدت صدا حرکت می‌کنند)
- خاکستری = در حال پردازش
- سبز = تمام شد
- نارنجی = خطا

کد زبان فعال (مثلاً `FA` یا `EN`) سمت راست کپسول است. کپسول فقط وضعیت را نشان می‌دهد، هیچ‌وقت focus نمی‌گیرد و با تغییر عرض دوباره وسط صفحه قرار می‌گیرد.

اگر برنامه‌ای از IBus پشتیبانی نکند یا focus از دست برود، VoxPop ضبط را ادامه می‌دهد و در پایان متن نهایی را paste می‌کند. در این حالت کپسول پیام «Paste on stop» را نشان می‌دهد.

## معماری

| فایل | نقش |
|---|---|
| `src/voxpop/daemon.py`، `controller.py` | daemon اصلی و مدیریت session |
| `src/voxpop/cli.py` | فرمان `voxpop` (`toggle` / `settings` / `quit` / `start`) |
| `src/voxpop/audio/recorder.py` | ضبط 16kHz mono با sounddevice |
| `src/voxpop/asr/tinyasr.py`، `native/tinyasr_bridge.c` | تشخیص گفتار محلی با TinyASR |
| `src/voxpop/platform/linux/ibus.py`، `ime_engine.py` | تایپ زنده با IBus (preedit و commit) |
| `src/voxpop/platform/linux/inserter.py` | paste جایگزین وقتی IBus کار نمی‌کند |
| `src/voxpop/platform/linux/overlay.py`، `extension/` | ارسال وضعیت از طریق Unix socket و نمایش کپسول در GNOME Shell |
| `src/voxpop/ui/` | پنجره‌ی QML تنظیمات و overlay با هویت تیره/روشن اسلیت و نعنایی و مدیریت زبان/مدل‌ها |
| `src/voxpop/core/models.py` | فهرست مدل‌های `.tzf` و خواندن/نوشتن زبان |
| `src/voxpop/core/packs.py` | فهرست ۳۸ بسته‌ی TinyASR با revision ثابت و بررسی SHA-256 |
| `src/voxpop/platform/windows/` | میان‌بر `RegisterHotKey`، تزریق `SendInput`، overlay غیرفعال‌کننده‌ی focus و IPC محلی |
| `src/voxpop/core/config.py` | تنظیمات `config.json` و مسیرهای XDG/AppData |
| `packaging/linux/` | نصب، حذف و ساخت بسته برای انتقال |
| `packaging/windows/` | ساخت bridge با MSVC، بسته‌ی PyInstaller و installer اینو ستاپ |
| `docs/ARCHITECTURE.md`، `docs/UI.md` | معماری، پروتکل bridge و مستندات رابط کاربری |

## زبان و مدل‌ها

برای باز کردن تنظیمات:

```bash
voxpop settings
```

یا «VoxPop» را از فهرست برنامه‌ها باز کن.

- **تغییر زبان:** در بخش **Language & Models** یک زبان نصب‌شده را انتخاب کن. مقدار در `VOXPOP_LANGUAGE` داخل `~/.config/voxpop/env` ذخیره می‌شود و از session بعدی اعمال می‌شود. پیش‌فرض `fa` است. هر session فقط یک زبان را تشخیص می‌دهد.
- **مدیریت بسته‌ها:** فهرست کامل ۳۸ بسته‌ی TinyASR (۷۳ زبان) با جست‌وجو نمایش داده می‌شود. بسته‌ی نصب‌نشده را با دکمه‌ی Download دریافت کن؛ پیشرفت دانلود نمایش داده می‌شود و می‌توانی لغو کنی.
- **بررسی صحت:** هر بسته از مخزن رسمی `TelegramMessenger/TinyASR` در revision ثابت دانلود می‌شود و SHA-256 آن پیش از باز کردن و نصب اتمیک بررسی می‌شود. مدل VAD (`silero_vad.onnx`) هم از همین مسیر مدیریت می‌شود.
- **حذف:** بسته‌ی زبانی نصب‌شده را می‌توانی حذف کنی. اگر زبان فعال حذف شود، برنامه به یک زبان نصب‌شده‌ی دیگر برمی‌گردد. مدل VAD حذف نمی‌شود.
- **نکته:** پوشه‌ی مدل‌ها `~/.local/share/voxpop/models` است (یا مسیر `VOXPOP_TINYASR_MODELS`). `uninstall.sh` همه‌ی مدل‌ها را پاک می‌کند.

## انتقال به سیستم دیگر

### Ubuntu GNOME دیگر (x86_64)

روی سیستم فعلی:

```bash
./packaging/linux/pack.sh
```

فایل `voxpop-bundle.tar.gz` ساخته می‌شود و شامل کدها، bridge، extension، مستندات و `setup.sh` است. فایل‌های مدل `.gz` موجود در `TINYASR_MODELS_SRC` (پیش‌فرض `~/tinyasr/models`) هم اگر باشند داخل بسته قرار می‌گیرند، ولی وجودشان لازم نیست: در نبود آن‌ها نصب‌کننده بسته‌های پیش‌فرض را با revision ثابت و بررسی SHA-256 دانلود می‌کند. فایل‌های تنظیمات و کلید API داخل بسته نیستند.

روی سیستم مقصد:

```bash
tar xzf voxpop-bundle.tar.gz
cd voxpop
./setup.sh
```

`setup.sh` همان `install.sh` را با `TINYASR_MODELS_SRC` برابر پوشه‌ی مدل‌های داخل بسته اجرا می‌کند و مدل‌های پیش‌فرض (`fa`، `en-es-it-pt`، `tr-az` و VAD) را از بسته یا از مخزن رسمی نصب می‌کند. بقیه‌ی زبان‌ها را بعداً از **Language & Models** در تنظیمات دانلود کن. سپس یک بار logout/login کن. سیستم مقصد برای نصب بسته‌های apt، دانلود مدل‌ها و در صورت نیاز pip به اینترنت و دسترسی `sudo` نیاز دارد. bridge آماده به glibc وابسته است؛ مقصد بهتر است همان نسخه‌ی Ubuntu یا جدیدتر باشد. اگر نبود، سورس TinyASR را آنجا build کن (`cargo build --release --features c-api`) و `TINYASR_SRC` را هنگام اجرای `install.sh` بده.

### سرور بدون دسکتاپ

این برنامه به میکروفون، کادر متن و GNOME نیاز دارد و روی سرور بدون دسکتاپ کاربرد ندارد. اگر فقط سرویس تبدیل گفتار می‌خواهی، یک API جدا بساز و با `VOXPOP_BACKEND=openai` به آن وصل شو.

### Windows

نسخه‌ی Windows از installer آماده‌ی `VoxPop-Setup-x64.exe` در [GitHub Releases](https://github.com/alimirash/VoxPop/releases/latest) نصب می‌شود (نصب per-user، بدون نیاز به admin). تفاوت‌های اصلی:

| بخش | پیاده‌سازی در Windows |
|---|---|
| تایپ متن | فقط کلمات نهایی در پایان با `SendInput` یونیکد تایپ می‌شوند؛ clipboard تغییر نمی‌کند |
| نمایش وضعیت | پنجره‌ی QML با `Qt.WindowDoesNotAcceptFocus` و `WS_EX_NOACTIVATE` که focus نمی‌گیرد |
| ارتباط محلی | TCP روی `127.0.0.1` با توکن تصادفی در `%LOCALAPPDATA%\VoxPop\control.json` |
| میان‌بر سراسری | `RegisterHotKey` در یک thread جدا |
| ظاهر | پنجره‌ی QML با تم روشن/تیره‌ی اسلیت و نعنایی؛ پنجره‌ی تنظیمات در Windows 11 گوشه‌های گرد و پس‌زمینه‌ی Acrylic/Mica را در صورت پشتیبانی سیستم درخواست می‌کند |
| bridge | `tinyasr_bridge.exe` ساخته‌شده با MSVC و `tinyasr.lib` |
| بسته‌بندی | PyInstaller + Inno Setup؛ artifact در همان Release منتشر می‌شود |

تنظیمات در `%APPDATA%\VoxPop\` و cache/لاگ در `%LOCALAPPDATA%\VoxPop\cache\` قرار می‌گیرند.

## عیب‌یابی

- **خروجی خالی:** مطمئن شو میکروفون mute نیست (آیکون میکروفون در Quick Settings خط ندارد) یا اجرا کن: `wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 0`.
- **کپسول دیده نمی‌شود:** اجرا کن `gnome-extensions enable voxpop-position@local` و یک بار logout/login کن. تغییر کد یا CSS extension هم فقط بعد از logout/login دیده می‌شود.
- **کپسول پایین‌تر از پنل یا داک است:** VoxPop ارتفاع کپسول را بر اساس ناحیه‌ی کاری مانیتور فعال و فضای رزروشده‌ی پنل/داک محاسبه می‌کند. اگر هنوز بالاتر می‌خواهی، در تنظیمات → General مقدار **Recording overlay position** را زیاد کن (تا ۲۴۰ پیکسل بالاتر). تغییرات هم‌زمان روی کپسولِ نمایان اعمال می‌شوند و خودکار ذخیره می‌شوند.
- **تغییر لوگوی VoxPop:** یک تصویر با نام `logo.png` (یا `logo.jpg`، `logo.jpeg`، `logo.webp` یا `logo.svg`) در `~/.config/voxpop/` قرار بده. لوگو در سایدبار و صفحه‌ی About نمایش داده می‌شود و اگر فایل نباشد، نشان پیش‌فرض حباب گفتار **V** نمایش داده می‌شود.
- **تایپ زنده کار نمی‌کند:** برنامه‌های بدون IBus از paste در پایان استفاده می‌کنند. اگر paste هم کار نکرد، سرویس `ydotoold` و دسترسی `/dev/uinput` را بررسی کن: `systemctl --user status voxpop-ydotoold`.
- **زبان یا مدل اشتباه:** در `voxpop settings` زبان و مدل نصب‌شده را بررسی کن. مدل‌ها در `~/.local/share/voxpop/models` هستند.
- **لاگ‌ها:** `~/.cache/voxpop/voxpop.log` و `~/.cache/voxpop/ime.log`. آخرین ضبط در `~/.cache/voxpop/last.wav` ذخیره می‌شود.
- **میان‌بر با برنامه‌ها تداخل دارد:** `Ctrl+Q` در بعضی برنامه‌ها «Quit» است؛ از `voxpop settings` میان‌بر دیگری انتخاب کن.
- **کد زبان روی کپسول به‌روز نیست:** مقدار `VOXPOP_LANGUAGE` در `~/.config/voxpop/env` خوانده می‌شود؛ کپسول آن را در شروع هر session دوباره می‌خواند.
