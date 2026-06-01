# TAMIS АГРО — FullStack (FastAPI + React + MongoDB)

Український агро-маркетплейс з повноцінною адмінкою, каталогом
з 68 реальними продуктами, блогом, відгуками, FAQ, культурами,
сторінкою «Зсередини», довідниками контактів та політик.

## Стек
- **Backend:** FastAPI · Motor (async MongoDB) · JWT auth · bcrypt
- **Frontend:** React 19 · React Router 7 · CRACO · TipTap · Radix UI
- **DB:** MongoDB (Atlas, локальна або docker — будь-яка)

## Що автоматично заводиться при першому запуску
При старті бекенда (`app.on_event("startup")`) виконується послідовність:

1. **`db_seed/seed_all_from_json`** — імпортує канонічний контентний
   baseline зі статичних JSON-дампів у `backend/db_seed/data/*.json`.
   Спрацьовує **лише на колекціях, які зараз порожні** (idempotent).
   Що сюди входить:
    - 68 продуктів з повними описами, фото, варіантами тари, дозуванням, складом, сумісністю, характеристиками
    - 6 категорій каталогу з лічильниками
    - 14 відгуків, 8 постів блогу, 3 культури, 6 FAQ
    - 7 партнерів, контактна інформація, 3 політики (cookie / privacy / terms)
    - Adjacent-таби сторінки «Зсередини», admin_settings, discount/upsell rules
2. **Legacy `if_empty` mock-seeder’и** — спрацьовують тільки якщо JSON
   baseline відсутній або колекції чомусь все ще порожні (fallback).
3. **Test-acc seeder** — створює адміна `admin@tamis.ua / admin1234`
   і користувача `test@tamis.ua / test1234` для миттєвого входу.
4. **Backfill-міграції** — додають дефолтні значення там, де поля порожні,
   без перезаписування адмінських правок.

Усе — **idempotent**: повторні рестарти ніколи не дублюють і не
перезаписують контент.

## Тестові акаунти (доступні одразу)
| Роль        | Email             | Пароль       |
|-------------|-------------------|--------------|
| Адмін       | `admin@tamis.ua`  | `admin1234`  |
| Користувач  | `test@tamis.ua`   | `test1234`   |

## Локальний запуск
```bash
# 1. Env-конфіги
cp backend/.env.example backend/.env       # → відредагуй MONGO_URL та DB_NAME
cp frontend/.env.example frontend/.env     # → REACT_APP_BACKEND_URL

# 2. Backend
cd backend
pip install -r requirements.txt
uvicorn server:app --host 0.0.0.0 --port 8001 --reload

# 3. Frontend
cd ../frontend
yarn install
yarn start                                  # → http://localhost:3000
```

Каталог одразу доступний за `/catalog`, картка прикладу:
http://localhost:3000/product/biologichnii-fungitsid-trikhodermin

## Структура
```
/app
├── backend/
│   ├── server.py                  # головний FastAPI app
│   ├── products/                  # каталог: routes, models, seed (mock)
│   ├── db_seed/                   # 📌 JSON-baseline (68 продуктів)
│   │   ├── __init__.py            # seed_all_from_json()
│   │   └── data/*.json            # дампи кожної колекції
│   ├── blog/  reviews/  cultures/  faq/  partners/  policies/ inside/
│   ├── auth/  cart/  orders/  callbacks/  checkout/
│   ├── admin/                     # адмін-API
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── App.tsx                # router
│   │   ├── pages/                 # welcome, catalog, desktop1 (product), admin/…
│   │   ├── components/
│   │   │   ├── admin/             # AdminProductEdit, PriceVolumeFields…
│   │   │   ├── figma/             # дизайн-секції welcome
│   │   │   └── ui/                # shadcn radix-обгортки
│   │   └── lib/                   # api клієнти
│   ├── public/                    # 153 webp-фото продуктів, дерево, банери
│   ├── package.json
│   └── .env.example
└── scripts/                       # service-time скрипти
    ├── export_db_seed.py          # експорт поточної БД у db_seed/data/
    ├── import_from_reference.py   # одноразовий імпорт зі старого сайту
    ├── normalize_short_desc.py    # переписує short_desc на 2 повні речення
    ├── restructure_descriptions.py# розбиває моноблок опису по табах
    └── normalize_products.py
```

## Як оновити baseline у репо
Після того як адмін додав/відредагував купу карток у боєвій базі та ви
хочете, щоб ці зміни підтягувались на нових деплоях:

```bash
# 1. На сервері з потрібним станом БД:
python scripts/export_db_seed.py
# → перезаписує backend/db_seed/data/*.json актуальним станом

# 2. Закомітьте та запуште:
git add backend/db_seed/data/
git commit -m "Refresh DB baseline"
git push
```

При наступному cold-deploy свіжа MongoDB підтягне новий контент
автоматично.

## API огляд
- `GET /api/products?limit&offset&category` — каталог
- `GET /api/products/:slug` — деталі продукту
- `GET /api/products/categories` — таксономія
- `GET /api/reviews` / `/api/blog/posts` / `/api/cultures` / `/api/faq`
- `GET /api/trusted-partners` / `/api/contact-info` / `/api/policies/:slug`
- `POST /api/auth/login` / `register` — JWT auth
- `GET/POST /api/cart` / `/api/orders` — checkout flow
- Admin (під JWT з role=admin):
   - `GET/PUT /api/admin/products` · `POST /api/admin/products/upload-image`
   - `GET/PUT /api/admin/categories`, `…/reviews`, `…/blog`, `…/cultures`,
     `…/faq`, `…/partners`, `…/policies`, `…/inside`, `…/settings`

## Production deploy
1. Розгорни MongoDB (Atlas free tier — найшвидше).
2. Скопіюй `.env.example` → `.env` у backend/frontend, заповни ці змінні.
3. Запусти backend: `uvicorn server:app --host 0.0.0.0 --port 8001` (або
   через supervisor / docker).
4. Запусти frontend build: `yarn build` → роздавай `frontend/build/`
   через nginx/CDN. У nginx-конфізі route `/api/*` → backend, решта → SPA.
5. Перший рестарт бекенда автоматично заповнить MongoDB канонічним
   контентом з `db_seed/data/`.

## Стан БД у репо (baseline)
| Колекція             | Документів |
|----------------------|------------|
| `products`           | 68         |
| `product_categories` | 6          |
| `reviews`            | 14         |
| `blog_posts`         | 8          |
| `cultures`           | 3          |
| `faq_items`          | 6          |
| `trusted_partners`   | 7          |
| `contact_info`       | 1          |
| `site_policies`      | 4          |
| `inside_tabs`        | 4          |
| `inside_meta`        | 1          |
| `admin_settings`     | 1          |
| `discount_rules`     | 1          |
| `upsell_rules`       | 2          |

**Загалом: 126 документів** імпортуються одним рухом при чистому деплої.

## Контакти проєкту
GitHub: https://github.com/ank645390-star/fffff
