# 🌌 ANIMEDYA — Telegram anime platformasi (@Animedya_uz_bot)

Aiogram 3 · SQLAlchemy 2 (async) · Alembic · Pydantic Settings · SQLite (lokal) / PostgreSQL (prod)

## 1. O'rnatish (lokal)
```bash
cd animedya
python3.12 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # keyin .env ni to'ldiring
```

## 2. Ma'lumotlar bazasi
Lokal ishga tushirishda jadvallar **avtomatik** yaratiladi (`init_db`) va tariflar (5 000 / 15 000 so'm) qo'shiladi.

Alembic bilan (tavsiya etiladi, ayniqsa PostgreSQL):
```bash
alembic upgrade head                              # boshlang'ich sxema
alembic revision --autogenerate -m "o'zgarish"    # modellar o'zgarganda
alembic upgrade head
```

## 3. Ishga tushirish
```bash
python bot.py
```
Testlar: `pytest`

## 4. Sozlash (.env)
| O'zgaruvchi | Tavsif |
|---|---|
| `BOT_TOKEN` | @BotFather tokeni |
| `ADMIN_IDS` | Adminlar Telegram ID lari, vergul bilan: `11111,22222` (ID ni @userinfobot dan oling) |
| `CHANNEL_1`, `CHANNEL_2` | `@username` yoki yopiq kanal uchun `-100…` ID |
| `CHANNEL_1_URL`, `CHANNEL_2_URL` | Yopiq kanal taklif havolasi (ochiq kanal uchun bo'sh qoldiring) |
| `INSTAGRAM_URL` | Instagram profil havolasi |
| `PAYMENT_CARD`, `PAYMENT_HOLDER`, `PAYMENT_NOTE` | To'lov rekvizitlari (bo'sh bo'lsa, to'lov qabul qilinmaydi) |
| `STORAGE_CHANNEL_ID` | Ixtiyoriy: qismlar zaxira nusxasi uchun yopiq kanal |
| `DATABASE_URL` | Ma'lumotlar bazasi manzili |

### Kanallar va Instagram
- Botni **har ikki kanalga admin** qilib qo'shing — aks holda `getChatMember` ishlamaydi (log'da ogohlantirish chiqadi va u kanal tekshiruvdan o'tkazib yuboriladi).
- `.env` dagi kanallar faqat **birinchi ishga tushirishda** bazaga yoziladi. Keyin: **👑 Admin → 📢 OBUNA KANALLARI** (qo'shish, yoqish/o'chirish, o'chirish, Instagram havolasi).
- Instagram obunasini Telegram API orqali tekshirib bo'lmaydi, shuning uchun u faqat havola sifatida ko'rsatiladi.

### To'lov rekvizitlari
**👑 Admin → ⚙️ SOZLAMALAR** dan karta raqami, egasi va izohni kiriting (yoki `.env` da birinchi ishga tushirishdan oldin). Bot hech qanday karta ma'lumotini o'zi to'qimaydi.

### PostgreSQL ga o'tish
```env
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/animedya
```
so'ng `alembic upgrade head` va `python bot.py`. Kodni o'zgartirish shart emas.

## 5. Imkoniyatlar
- **/start**: xush kelibsiz ekrani → majburiy obuna (2 kanal avtomatik tekshiriladi + Instagram havola) → bosh menyu. Deep link: `t.me/Animedya_uz_bot?start=125` animeni to'g'ridan-to'g'ri ochadi.
- **Qidiruv**: kod yoki nom bo'yicha (istalgan matn yuborilsa ham qidiradi), sahifalangan natijalar.
- **Anime kartasi**: poster, kod, janr, yil, qismlar, tavsif, turi; qismlar 25 tadan sahifalanadi; videoda oldingi/keyingi qism tugmalari.
- **Premium**: premium animelar har bir so'rovda tekshiriladi. Haftalik 5 000 / oylik 15 000 so'm; chek rasm → admin tasdiqlaydi → premium avtomatik faollashadi (mavjud muddat ustiga qo'shiladi). Muddati tugagan premium va 72 soatdan eski so'rovlar har 10 daqiqada avtomatik yopiladi.
- **Sevimlilar**, **profil** (ID, username, ism, sana, ko'rilgan qismlar, sevimlilar, premium holati).
- **Admin panel** (`/admin`): statistika, oddiy/premium anime qo'shish (FSM), tahrirlash (barcha maydonlar, poster, turi, nashr holati), qismlarni yuklash (ketma-ket, izohda `12 | Sarlavha`), qism/anime o'chirish (tasdiqlash bilan), to'lovlar (kutilayotgan, chek, tasdiqlash/rad etish, tarix), foydalanuvchilar (ID/username bo'yicha, premium berish/olish), obuna kanallari, sozlamalar, ommaviy xabar (batch, RetryAfter, bloklaganlarni belgilash).

## 6. Xavfsizlik
Admin filtri router darajasida, barcha callback'lar typed `CallbackData` orqali tekshiriladi, to'lov tasdiqlash atomar (`PENDING → APPROVED` faqat bir marta), anti-spam throttling, token/parollar faqat `.env` da (`.gitignore` ga kiritilgan).

> FSM xotirada saqlanadi (`MemoryStorage`) — bot qayta ishga tushsa, yarim qolgan jarayonlar bekor bo'ladi. Ko'p serverli prod uchun `RedisStorage` ga almashtirish mumkin.
