# OTT Roleplay

- `panel/` پنل کاربر و پنل مدیریت (Python، بدون هیچ پکیج اضافه)
- `launcher/` تغییرات OTT روی Zalith Launcher 2
- `.github/workflows/build.yml` ساخت APK روی GitHub

## ۱) راه‌اندازی پنل (Termux یا VPS)

```bash
pkg install python
cd panel
cp config.example.json config.json
chmod 600 config.json
python -m unittest test_panel        # باید OK بدهد
python ott_panel.py create-admin ottadmin
python ott_panel.py                  # OTT panel on http://127.0.0.1:8080
```

- `create-admin` یک رمز ۱۲ کاراکتری به بالا می‌خواهد و یک کلید می‌دهد. کلید را در Google Authenticator وارد کن.
- پنل باید پشت HTTPS باشد (Cloudflare Tunnel یا nginx/Caddy). برای لانچر آدرس **ثابت** لازم است، یعنی دامنهٔ خودت؛ آدرس تونل موقت با هر اجرا عوض می‌شود.
- `trust_proxy: true` فقط وقتی امن است که `bind` روی `127.0.0.1` بماند.
- برای تست محلی بدون HTTPS: `"insecure_http": true` (روی اینترنت هرگز).

### دکمهٔ روشن/خاموش
در `config.json` بخش `providers` را پر کن.

برای **Falix** (هاست فعلی):

1. در سایت Falix یک API Key با دسترسی `servers:power` و `servers:command` (و خواندن لیست سرورها) بساز.
2. آن را در `config.json` به‌جای `PUT-FALIX-API-KEY-HERE` بگذار.
3. با `python ott_panel.py falix-servers falix` شناسهٔ سرور را ببین.
4. در پنل، سرور را با آدرس `dode110.falixsrv.me:20220`، نوع `falix` و همان شناسه اضافه کن.

در پلن رایگان، Falix گاهی برای روشن کردن تأیید دستی می‌خواهد.

هاست‌های دیگر:

- `pterodactyl`: آدرس پنل هاست و Client API Key. در پنل OTT، «شناسه سرور» همان ID کوتاه سرور در هاست است.
- `webhook`: اگر هاست تو Pterodactyl ندارد، `type` را `webhook` بگذار؛ پنل `{"server","type","value"}` را با توکن به آدرس تو POST می‌کند.

اگر هاستت هیچ API ندارد، دکمهٔ روشن کار نمی‌کند. توکن‌ها فقط در `config.json` هستند و به مرورگر فرستاده نمی‌شوند.

### فروشگاه
- سکه را مدیر دستی به حساب پلیر اضافه می‌کند. درگاه پرداخت وصل نشده است.
- «دستور تحویل» مثل `give {player} diamond 5` از API هاست فرستاده می‌شود. بدون آن، سفارش در انتظار تحویل دستی می‌ماند.
- حساب فروشگاه هنوز به هویت داخل بازی وصل نیست؛ قبل از فروش چیز گران، مالک نام را تأیید کن.

### ویس
فیلدهای IP و پورت ویس در تنظیمات مدیر خالی‌اند و هنوز جایی استفاده نمی‌شوند.

### بخش‌های بازی
در تب «بخش‌ها» SMP، Prison، BedWars و غیره را اضافه کن. بدون ساخت دوبارهٔ APK در لانچر دیده می‌شوند (به شرط تنظیم `OTT_PANEL_URL`).

### مایکت (ناقص)
فقط تأیید خرید سمت سرور ساخته شده و با مایکت واقعی تست نشده است. دکمهٔ خرید داخل لانچر (SDK مایکت) هنوز اضافه نشده؛ برایش برنامه باید در پنل توسعه‌دهندهٔ مایکت ثبت شود.
بخش `myket` در `config.json` را فقط وقتی لازم داری نگه دار.

## ۲) ساخت APK

1. یک مخزن **Public** در GitHub بساز (مجوز GPL می‌خواهد سورس در دسترس پلیرها باشد) و این پوشه را push کن:

```bash
pkg install git gh
gh auth login
git init && git add . && git commit -m "OTT Roleplay"
gh repo create ott-roleplay --public --source=. --push
```

2. متغیرها و کلیدها (فایل `OTT-signing.txt` را هرگز داخل مخزن نگذار):

```bash
gh variable set OTT_SERVER_ADDRESS --body "dode110.falixsrv.me:20220"   # اختیاری؛ همین آدرس پیش‌فرض است
gh variable set OTT_PANEL_URL --body "https://panel.your-domain.ir"
gh secret set KEYSTORE_B64 < ott.jks.b64
gh secret set STORE_PASSWORD --body "رمز داخل OTT-signing.txt"
```

3. اجرا:

```bash
gh workflow run build.yml
gh run watch
gh run download -n OTT-Roleplay-APK
```

بدون `KEYSTORE_B64` نسخهٔ Debug ساخته می‌شود (فقط برای تست).

### اختیاری
- `OAUTH_CLIENT_ID`: برای ورود با حساب Microsoft لازم است. باید Client ID خودت باشد و Mojang آن را تأیید کند.
- `CURSEFORGE_API_KEY`: برای دانلود از CurseForge. Modrinth بدون کلید کار می‌کند.

## مجوز
لانچر بر پایهٔ Zalith Launcher 2 (© MovTery و مشارکت‌کنندگان) با GPL-3.0 است.
متن کپی‌رایت در صفحهٔ «درباره» و عبارت «نسخهٔ غیررسمی» را حذف نکن.
