"""Шаблон модуля: добавляет страницу «Пример» и пункт меню. Скопируйте папку и переименуйте (без «_» в начале)."""
NAME = "example"
ORDER = 100


def setup(ctx):
    ctx.add_nav("example", "example.html", "doc", "Пример")


def build(ctx):
    n = len(ctx.model.persons)
    ctx.write("example.html", ctx.page("Пример", '<div class="pn"><h1 class="h2">Пример модуля</h1><p>В архиве %d человек.</p></div>' % n, 0, "example"))
    ctx.data_js("example", {"people": n})
