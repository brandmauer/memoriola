# Модули

Каждый модуль лежит в своей папке `gensite/modules/<имя>/` и содержит `module.py`. Папки, начинающиеся с `_`, пропускаются
(`_example` служит шаблоном: скопируйте и переименуйте).

```python
NAME = "tree"        # необязательно: по умолчанию имя папки
ORDER = 50           # необязательно: меньше значит раньше
def setup(ctx): ...  # до генерации основных страниц: пункты меню, ресурсы
def build(ctx): ...  # после основных страниц: свои страницы и данные
```

`ctx`: `cfg`, `model`, `out`, `project`, `media_dir`, `write(rel, text)`, `copy(src, rel)`, `data_js(name, obj)`,
`add_nav(key, href, icon, label)`, `page(title, body, depth=0, active="")`, `log(text)`, `problem(text)`.

Исключение в модуле не останавливает сборку, а попадает в `admin.html`.
