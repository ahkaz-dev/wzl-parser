# WZL Parser

Современный Python-проект для парсинга каталога Wildberries по любому запросу с выгрузкой в два Excel-файла:

- полный каталог;
- фильтрованный каталог (рейтинг `>= 4.5`, цена `<= 10000`, страна производства `Россия`).

## Что умеет

- Асинхронный сбор данных (`asyncio` + `httpx`) по страницам поиска WB.
- Догрузка карточек товаров и расширенных данных (описание, характеристики, размеры, остатки).
- Нормализация в единую модель (`pydantic v2`).
- Экспорт в `XLSX` с автошириной колонок и закреплённой шапкой.
- Веб-интерфейс на `Streamlit` с современной стилизацией, метриками, предпросмотром и скачиванием файлов.

## Поля в Excel

- Ссылка на товар
- Артикул
- Название
- Цена
- Описание
- Ссылки на изображения (через запятую)
- Все характеристики (JSON со структурой)
- Название селлера
- Ссылка на селлера
- Размеры товара (через запятую)
- Остатки по товару
- Рейтинг
- Количество отзывов
- Страна производства

## Требования

- Python `3.11+`
- Доступ в интернет (для API Wildberries)
- Для browser fallback: `playwright` + установленный Chromium

## Установка

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

Установка browser fallback:

```bash
pip install playwright
playwright install chromium
```

Для dev-зависимостей:

```bash
pip install -e .[dev]
```

## Запуск: CLI

```bash
python main.py --query "пальто из натуральной шерсти" --max-pages 15 --per-page-limit 100
```

С fallback через Playwright:

```bash
python main.py --query "пальто из натуральной шерсти" --playwright-fallback
```

Результат сохранится в `outputs/`:

- `wildberries_full_catalog.xlsx`
- `wildberries_filtered_catalog.xlsx`

## Запуск: Web UI

```bash
streamlit run app.py
```

В интерфейсе можно:

- задать запрос и глубину парсинга;
- запустить сбор;
- посмотреть таблицы;
- скачать оба XLSX.

## Структура проекта

```text
wzl-parser/
  app.py                 # Streamlit UI
  main.py                # CLI entrypoint
  pyproject.toml
  wb_parser/
    client.py            # API клиент Wildberries
    service.py           # оркестрация парсинга и нормализация
    models.py            # pydantic-модели
    exporters.py         # DataFrame + XLSX export + фильтрация
  tests/
    test_filter.py
  outputs/
```

## Проверка

```bash
pytest -q
```

## Важно

Wildberries может менять внутренние API/структуру ответов. Если часть полей перестала заполняться, обновите маппинг в `wb_parser/service.py`.
