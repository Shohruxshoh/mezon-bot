# MEZON — Telegram bot va Web App

Ilova kitobni tanishtiradi va buyurtma qabul qiladi. Unda 150 ta aralash variant (1500 savol; har 5 bobga 30 tadan) bor, lekin foydalanuvchiga faqat admin ochgan variantlar ko'rinadi. Natijadan keyin har bir savolning video yechimini ko'rish mumkin. Olimpiadalar belgilangan vaqtda o'tadi va reyting chiqadi.

**Obuna hozircha o'chiq** (`SUBSCRIPTIONS=0`): videolar cheklovsiz bepul, obuna va to'lov hech qayerda ko'rinmaydi. Yoqish uchun `.env` ga `SUBSCRIPTIONS=1` yozib, `docker compose up -d` qiling. Shunda oyiga 3 ta video bepul bo'ladi, qolgani obuna bilan (pastdagi "Obuna" bo'limi).

## Tuzilishi

| Papka | Nima bor |
|---|---|
| `deploy/nginx-mezon.conf` | Serverdagi nginx uchun sayt sozlamasi (ilova `127.0.0.1:8095` da ishlaydi) |
| `app/` | Server (FastAPI) va bot (aiogram). Bitta jarayonda ishlaydi |
| `app/routers/` | API: `users`, `tests`, `videos`, `olympiads`, `sales` (buyurtma, to'lov), `admin` |
| `app/bot/handlers.py` | Bot: `/start`, buyurtma, chek qabul qilish, admin tugmalari |
| `app/services/jobs.py` | Olimpiada e'loni, 1 soat oldin eslatma, boshlanish xabari, natijalar |
| `webapp/` | Web App (HTML, CSS, JS, build kerak emas) |
| `seed/questions.json` | Eski kitob testlari (ilovada ishlatilmaydi) |
| `media/questions/` | Savol rasmlari (kitobdan qirqilgan) |
| `media/promo/` | "Kitob haqida" sahifasidagi reklama videolari |
| `media/videos/` | Admin yuklagan video yechimlar (avtomatik yaratiladi) |
| `data/mezon.db` | Baza (avtomatik yaratiladi) |
| `tools/extract_tests.py` | Kitob PDF'idan savollarni qayta chiqarish |
| `tools/build_variants.py` | `../testlar-A-B-bob` dagi 5 × 300 testdan 150 variant: rasmlar + `seed/variants.json` |

## 1. Tayyorgarlik

1. **Bot:** @BotFather → `/newbot` → token oling.
2. **Server:** Ubuntu VPS (1 GB RAM yetadi), unga Docker o'rnating:
   `curl -fsSL https://get.docker.com | sh`
3. **Domen:** masalan `app.mezon.uz`. DNS'da A-yozuvni VPS IP manziliga qarating.
4. **Admin guruh:** Telegram'da guruh oching va botni unga qo'shing. Buyurtmalar va cheklar shu guruhga keladi.
5. **Kanal (majburiy obuna):** botni Telegram kanalingizga **admin** qilib qo'shing (hech qanday huquq belgilash shart emas). Aks holda bot obunani tekshira olmaydi va hammani o'tkazib yuboradi.

## 2. O'rnatish

`mezon-app` papkasini to'liq (`media/` bilan birga) serverga ko'chiring, masalan `scp -r mezon-app root@SERVER:/opt/`. Keyin:

```bash
cd /opt/mezon-app
cp .env.example .env
nano .env          # WEBAPP_URL, BOT_TOKEN, ADMIN_IDS, SECRET_KEY ni to'ldiring
docker compose up -d --build
docker compose logs -f app    # "Bot: @...", keyin "Application startup complete" chiqishi kerak
```

- **nginx:** ilova `127.0.0.1:8095` da ishlaydi. Domenni serverdagi nginx ulaydi: `deploy/nginx-mezon.conf` ni `/etc/nginx/sites-available/mezon` ga nusxalang, `DOMEN` ni almashtiring, `sites-enabled` ga ulang, so'ng `certbot --nginx -d DOMEN` bilan HTTPS oling.
- `SECRET_KEY` uchun: `openssl rand -hex 32`.
- **Admin ID:** botga `/id` yozing. Chiqqan "Sizning ID" ni `ADMIN_IDS` ga qo'ying.
- **Guruh ID:** guruhda `/id` yozing. Chiqqan "Chat ID" ni (minus belgisi bilan) `ADMIN_CHAT_ID` ga qo'ying.
- `.env` ni o'zgartirgandan keyin: `docker compose up -d`.

Bot ishga tushganda menyu tugmasi (MEZON) o'zi sozlanadi. Ixtiyoriy: BotFather'da `/newapp` orqali Mini App ham yaratish mumkin. Shunda `t.me/BOT?startapp` havolasi ishlaydi.

## 3. Birinchi sozlamalar (admin panel)

Botda `/admin` yozing yoki ilovada **Profil → Admin panel** ga kiring.

1. **Testlar va video:** variantlar katakchada ko'rinadi (🟩 ochiq, ⬜ yopiq). Variantni bosing va **Ochish** tugmasi bilan uning testini foydalanuvchilarga oching. Yopiq variantlar faqat adminga 🔒 belgisi bilan ko'rinadi. Har savolga MP4 video yuklang (1 GB gacha). Kerak bo'lsa, to'g'ri javobni shu yerda tuzating.
2. **Sozlamalar:** kitob narxi va aloqa ma'lumotlari. Obuna yoqilganda bu yerda obuna narxlari va karta raqami ham chiqadi (hozirgi qiymatlar vaqtinchalik: 29 000 / 75 000 / 240 000 so'm, karta `8600 0000 0000 0000`).
3. **Majburiy obuna:** **Sozlamalar** dagi "Telegram kanal" va "Instagram" maydonlariga sahifalaringizni yozing. "Kanal va Instagram obunasi majburiy" — **Ha** (standart) yoki **Yo'q**.
4. **Olimpiadalar:** nomi, vaqti (Toshkent vaqti), davomiyligi, savollar soni va boblarni tanlang. "E'lon qilish" belgilansa, hamma foydalanuvchiga bot orqali xabar boradi.

## Qanday ishlaydi

**Ro'yxatdan o'tish:** ism, familiya, telefon, viloyat. Telefonni "Telegram raqamimni olish" tugmasi bilan bir bosishda olish mumkin.

**Majburiy obuna:** foydalanuvchi Telegram kanalga obuna bo'lib, Instagram tugmasini bosmaguncha bot ham, ilova ham faqat "Obuna bo'ling → ✅ Tekshirish" sahifasini ko'rsatadi. Telegram kanal a'zoligi bot orqali haqiqatda tekshiriladi. Kanaldan chiqib ketgan foydalanuvchi keyingi harakatidayoq to'xtatiladi (Telegram botga xabar qiladi; xabar kelmasa, ko'pi bilan 1 daqiqada). Instagram obunasini tekshirishning imkoni yo'q (Instagram buning uchun API bermaydi). Shuning uchun Instagram tugmasi bosilgani tekshiriladi, server uni eslab qoladi (`users.ig_opened`). Adminlar tekshirilmaydi.

**Test qoidalari:** "Testni boshlash" bosilgach 30 daqiqa ketadi va test tugamaguncha undan chiqib bo'lmaydi. Javob belgilanmaguncha keyingi savolga o'tilmaydi, oldingi savolga qaytib va javobni o'zgartirib bo'lmaydi. Vaqt va javoblar serverda saqlanadi: ilova yopilib qayta ochilsa, o'sha savoldan davom etadi, vaqt to'xtamaydi. Vaqt tugasa test o'zi yakunlanadi, javobsiz savollar xato hisoblanadi. Vaqtni o'zgartirish: `app/routers/tests.py` → `TEST_MINUTES`.

**Variantlar ketma-ketligi:** keyingi ochiq variantni boshlash uchun oldingisida kamida 70% (10 tadan 7 ta) to'g'ri javob kerak. Aks holda "Avval 2-variantni ishlang" degan xabar chiqadi. Variantni qayta yechish mumkin, eng yaxshi natija hisoblanadi. Admin yopib qo'ygan variantlar yo'lni to'smaydi, adminlarga cheklov yo'q. Foizni o'zgartirish: shu fayldagi `PASS_PERCENT` (ro'yxat tepasidagi "70%" yozuvi `webapp/js/pages/tests.js` da).

**Testlar:** savol kitobdagi rasm ko'rinishida chiqadi, javob a/b/c/d tugmalari bilan tanlanadi. Natija sahifasida xatolar va to'g'ri javoblar ajratib ko'rsatiladi, har birining yonida "Yechimni videoda ko'rish" tugmasi bor.

**Video limiti:** oyiga 3 ta bepul video (sozlamalarda o'zgartiriladi). Bir videoni qayta ko'rish limitni kamaytirmaydi. Video havolasi 15 daqiqa amal qiladi va faqat shu foydalanuvchiga beriladi. Hozir olimpiadada turgan savolning videosi olimpiada tugaguncha yopiq.

**Yopiq boblar va olimpiada:** olimpiada savollari istalgan bobdan (yopiqdan ham) olinadi. Olimpiada tugagach, qatnashchi o'z savollarining video yechimini ko'ra oladi.

**Obuna (qo'lda tasdiqlash, `SUBSCRIPTIONS=1` bo'lganda):**
1. Foydalanuvchi rejani tanlaydi, ilova karta raqami va summani ko'rsatadi.
2. "Chekni yuborish" bosiladi, bot ochiladi, foydalanuvchi chek rasmini yuboradi.
3. Chek admin guruhga **✅ Tasdiqlash / ❌ Rad etish** tugmalari bilan keladi. Tasdiqlansa, obuna darhol faollashadi va foydalanuvchiga xabar boradi. Amaldagi obuna bo'lsa, yangisi uning oxiridan qo'shiladi.

Admin paneldagi **Foydalanuvchilar** bo'limidan istalgan kishiga qo'lda obuna berish mumkin (sovg'a, naqd to'lov).

**Kitob buyurtmasi:** Web App'dan yoki botdagi "📚 Kitob buyurtma qilish" tugmasidan beriladi. Buyurtma admin guruhga keladi, holati tugmalar bilan o'zgartiriladi: 📞 Bog'lanildi → ✅ Yetkazildi.

**Olimpiada:** vaqt server soati bo'yicha hisoblanadi. Javoblar avtomatik saqlanadi. Vaqt tugaganda, topshirilmagan javoblar ham hisobga olinadi. Har kim faqat bir marta qatnashadi. Reytingda ko'p to'g'ri javob yuqorida turadi; teng bo'lsa, tezroq yechgan oldinda. Reytingni butun respublika yoki viloyat bo'yicha ko'rish mumkin. Tugagach, har bir qatnashchiga natijasi va o'rni bot orqali yuboriladi.

## Kompyuterda sinash (Telegram'siz)

PowerShell'da:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
$env:DEV_MODE=1; $env:RUN_BOT=0; $env:ADMIN_IDS=1; $env:BOT_TOKEN=""
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Brauzerda `http://localhost:8000/?dev=1` ni oching: 1-foydalanuvchi va admin sifatida kirasiz. Boshqa foydalanuvchi uchun `?dev=2` ni oching. Sinov rejimi **faqat `BOT_TOKEN` bo'sh bo'lganda** ishlaydi, shuning uchun serverda yoqilmaydi.

Avtomatik testlar: `.venv\Scripts\python -m pytest`.

**Haqiqiy Telegram bilan sinash:** `cloudflared tunnel --url http://localhost:8000` chiqargan `https://...trycloudflare.com` manzilini `WEBAPP_URL` ga qo'ying, sinov bot tokenini bering va `DEV_MODE=0` qiling.

## Savollarni kitobdan qayta chiqarish

Kitob PDF'i o'zgarsa:

```bash
.venv\Scripts\python tools/extract_tests.py --sheet
```

Skript `media/questions/*.png` va `seed/questions.json` ni yangilaydi. `seed/sheets/` dagi varaqlarda har bobni ko'z bilan tekshirib chiqing. Bu eski testlar endi ilovaga yuklanmaydi: ilova `seed/variants.json` dan foydalanadi. Ishlayotgan bazadagi javoblarni admin panel orqali tuzating.

## Zaxira nusxa

Hamma ma'lumot ikki papkada: `data/` (baza) va `media/` (rasm, video). Ularni vaqti-vaqti bilan nusxalang:

```bash
tar czf mezon-backup-$(date +%F).tgz data media
```
