"""Публикация готового сайта одной командой: GitHub Pages, Netlify, Cloudflare Pages.

python tools/build.py --deploy github --no-build   (только загрузить уже собранный сайт)
python tools/build.py --gedcom project/family.ged --deploy netlify   (собрать и опубликовать)
Параметры хранятся в project/config.ini: deploy, deploy_repo, deploy_branch, deploy_project, deploy_domain, deploy_noindex.
"""
import os
import re
import shutil
import subprocess
import tempfile

TARGETS = ("github", "netlify", "cloudflare")
NAMES = {"github": "GitHub Pages", "netlify": "Netlify", "cloudflare": "Cloudflare Pages"}
LIMIT_MB = {"github": 100, "netlify": 0, "cloudflare": 25}     # предел размера одного файла, МБ (0: нет предела)
LIMIT_FILES = {"github": 0, "netlify": 0, "cloudflare": 20000}  # предел числа файлов (0: нет предела)
SOFT_MB = {"github": 900, "netlify": 0, "cloudflare": 0}        # рекомендованный размер всего сайта
SKIP = (".git",)


def scan(site):
    """Размер сайта, число файлов и файлы крупнее пределов каждой службы."""
    n, total, big = 0, 0, {t: [] for t in TARGETS}
    for dp, dn, fs in os.walk(site):
        dn[:] = [d for d in dn if d not in SKIP]
        for f in fs:
            p = os.path.join(dp, f)
            try:
                s = os.path.getsize(p)
            except OSError:
                continue
            n += 1
            total += s
            rel = os.path.relpath(p, site).replace(os.sep, "/")
            for t in TARGETS:
                if LIMIT_MB[t] and s > LIMIT_MB[t] * 1048576:
                    big[t].append((rel, round(s / 1048576, 1)))
    return {"files": n, "mb": round(total / 1048576, 1), "big": big}


def _yes(v, default=True):
    v = (v or "").strip().lower()
    return default if not v else v in ("yes", "y", "1", "true", "да")


def prepare(site, target, cfg):
    """Служебные файлы для выбранной службы: запрет индексации, заголовки, домен."""
    noindex = _yes(cfg.get("deploy_noindex"), True)
    if noindex:
        with open(os.path.join(site, "robots.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("User-agent: *\nDisallow: /\n")
    if target in ("netlify", "cloudflare"):
        h = "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n" + ("  X-Robots-Tag: noindex, nofollow\n" if noindex else "")
        h += "/assets/*\n  Cache-Control: public, max-age=86400\n"
        with open(os.path.join(site, "_headers"), "w", encoding="utf-8", newline="\n") as f:
            f.write(h)
    if target == "github":
        open(os.path.join(site, ".nojekyll"), "w").close()
        dom = (cfg.get("deploy_domain") or "").strip()
        if dom:
            with open(os.path.join(site, "CNAME"), "w", encoding="utf-8", newline="\n") as f:
                f.write(dom + "\n")


def pages_url(repo):
    m = re.search(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", repo or "")
    if not m:
        return ""
    user, name = m.group(1), m.group(2)
    return "https://%s.github.io/" % user if name.lower() == (user + ".github.io").lower() else "https://%s.github.io/%s/" % (user, name)


def guide(target, cfg):
    """Тексты для блока «Публикация» в admin.html: настройки, команда, шаги без командной строки."""
    repo = cfg.get("deploy_repo") or "https://github.com/ИМЯ/РЕПОЗИТОРИЙ.git"
    proj = cfg.get("deploy_project") or "имя-проекта"
    cmd = "python tools/build.py --deploy %s --no-build" % target
    if target == "github":
        conf = "deploy = github\ndeploy_repo = %s\ndeploy_branch = %s" % (repo, cfg.get("deploy_branch") or "gh-pages")
        steps = ["Создайте пустой репозиторий на github.com (можно приватный: Pages для приватных нужны платный тариф).",
                 "Впишите в project/config.ini строки выше и выполните команду: сайт уйдёт в ветку gh-pages.",
                 "Один раз включите: Settings → Pages → Branch: gh-pages, папка / (root).",
                 "Нужен установленный Git и вход в GitHub (Git Credential Manager или токен)."]
        manual = ""
    elif target == "netlify":
        conf = "deploy = netlify\ndeploy_project = %s" % (cfg.get("deploy_project") or "ID-или-имя-сайта")
        steps = ["Нужен Node.js (nodejs.org): netlify-cli скачается сам через npx.",
                 "Первый запуск откроет браузер для входа в Netlify и спросит, к какому сайту привязать папку.",
                 "Публикация идёт сразу в рабочую версию (--prod)."]
        manual = "Без командной строки: откройте app.netlify.com/drop и перетащите папку site."
    else:
        conf = "deploy = cloudflare\ndeploy_project = %s" % proj
        steps = ["Нужен Node.js (nodejs.org): wrangler скачается сам через npx.",
                 "Первый запуск откроет браузер для входа в Cloudflare.",
                 "Проект Pages создаётся автоматически при первой публикации.",
                 "Файл не больше 25 МБ, всего не больше 20 000 файлов."]
        manual = "Без командной строки: Cloudflare → Workers & Pages → Create → Pages → Upload assets, перетащите папку site."
    full = "python tools/build.py --gedcom project/family.ged --deploy %s" % target
    return {"name": NAMES[target], "conf": conf, "cmd": cmd, "full": full, "steps": steps, "manual": manual}


def _tool(name, pkg):
    w = shutil.which(name)
    if w:
        return [w]
    n = shutil.which("npx")
    if n:
        return [n, "--yes", pkg]
    print("Не найден %s и Node.js. Установите Node.js (nodejs.org) и повторите." % name)
    return None


def _run(args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)


def _github(site, cfg):
    repo, branch = (cfg.get("deploy_repo") or "").strip(), (cfg.get("deploy_branch") or "gh-pages").strip()
    if not repo:
        print("Не задан deploy_repo в project/config.ini (адрес репозитория GitHub).")
        return 2
    if not shutil.which("git"):
        print("Не найден Git. Установите его (git-scm.com) и повторите.")
        return 2
    tmp = tempfile.mkdtemp(prefix="gensite-deploy-")
    try:
        dst = os.path.join(tmp, "s")
        shutil.copytree(site, dst, ignore=shutil.ignore_patterns(*SKIP))
        _run(["git", "init", "-q"], dst)
        _run(["git", "checkout", "-q", "-b", branch], dst)
        _run(["git", "add", "-A"], dst)
        _run(["git", "-c", "user.name=gensite", "-c", "user.email=gensite@localhost", "commit", "-q", "-m", "gensite: публикация сайта"], dst)
        _run(["git", "push", "--force", repo, "%s:%s" % (branch, branch)], dst)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    u = pages_url(repo)
    print("Загружено в ветку %s. %s" % (branch, ("Адрес сайта: " + u) if u else ""))
    print("Если сайт не открывается: Settings → Pages → Branch: %s, папка / (root)." % branch)
    return 0


def _netlify(site, cfg):
    t = _tool("netlify", "netlify-cli")
    if not t:
        return 2
    a = t + ["deploy", "--dir", site, "--prod"]
    if (cfg.get("deploy_project") or "").strip():
        a += ["--site", cfg["deploy_project"].strip()]
    _run(a)
    return 0


def _cloudflare(site, cfg):
    proj = (cfg.get("deploy_project") or "").strip()
    if not proj:
        print("Не задан deploy_project в project/config.ini (имя проекта Cloudflare Pages).")
        return 2
    t = _tool("wrangler", "wrangler")
    if not t:
        return 2
    _run(t + ["pages", "deploy", site, "--project-name", proj, "--branch", "main"])
    return 0


def run(site, target, cfg):
    """Проверки, служебные файлы, загрузка. 0 — успех."""
    if target not in TARGETS:
        print("Служба публикации: %s." % ", ".join(TARGETS))
        return 2
    if not os.path.isfile(os.path.join(site, "index.html")):
        print("Сайт не собран: нет %s. Сначала выполните сборку." % os.path.join(site, "index.html"))
        return 2
    info = scan(site)
    print("Публикация в %s: файлов %d, размер %s МБ" % (NAMES[target], info["files"], info["mb"]))
    if info["big"][target]:
        print("Слишком большие файлы для %s (предел %d МБ):" % (NAMES[target], LIMIT_MB[target]))
        for rel, mb in info["big"][target][:20]:
            print("  %s: %s МБ" % (rel, mb))
        print("Уменьшите их или используйте media_mode = link, либо выберите другую службу.")
        return 3
    if LIMIT_FILES[target] and info["files"] > LIMIT_FILES[target]:
        print("Файлов больше предела %d для %s." % (LIMIT_FILES[target], NAMES[target]))
        return 3
    if SOFT_MB[target] and info["mb"] > SOFT_MB[target]:
        print("Предупреждение: сайт больше %d МБ, GitHub рекомендует репозитории до 1 ГБ." % SOFT_MB[target])
    prepare(site, target, cfg)
    try:
        return {"github": _github, "netlify": _netlify, "cloudflare": _cloudflare}[target](site, cfg)
    except subprocess.CalledProcessError as e:
        print("Команда завершилась с ошибкой (код %s): %s" % (e.returncode, " ".join(str(x) for x in e.cmd)))
        return 4
    except OSError as e:
        print("Не удалось запустить программу: %s" % e)
        return 4
