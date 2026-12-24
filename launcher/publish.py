"""Выкладывает паки и код лаунчера на GitHub. У друга после этого появится «Доступно обновление».

python3 launcher/publish.py                  что изменилось, вопрос и выкладка
python3 launcher/publish.py --yes            то же без вопроса
python3 launcher/publish.py --create ИМЯ     один раз: завести открытый репозиторий и выложить всё

Паки берутся из папок dist, exe собирает сам GitHub (.github/workflows/launcher.yml) после отправки кода."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
import online

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / 'launcher/github/repo.txt'


def build(sources, before):
    """Список файлов для лаунчера. Суммы прошлых сборок остаются, по ним узнаётся устаревший пак."""
    files = {}
    for name, path in sources.items():
        s = online.sha256(path); key, ext = name.split('.', 1); was = before.get('files', {}).get(name, {})
        old = [x for x in [was.get('sha256'), *was.get('old', [])] if x and x != s][:50]
        files[name] = dict(name=f'{key}-{s[:8]}.{ext}', sha256=s, size=os.path.getsize(path), old=old)
    return dict(files=files)


def sources():
    import launcher as L
    r = {}
    for k, v in L.VERSIONS.items():
        for name, p in ((f'{k}.vpk', v.get('vpk')), (f'{k}.idle.zip', f'{L.HERE}/img/{k}.idle.zip'), (f'{k}.mp4', v.get('video'))):
            if p and os.path.isfile(p):
                r[name] = p
            elif p and not name.endswith('.mp4'):
                sys.exit(f'Нет файла {p}')
        if k in L.largo.PACKS and online.sha256(v['vpk']) != Path(v['vpk'] + '.sha256').read_text().split()[0]:
            sys.exit(f'Пак «{v["name"]}» не совпал со своей контрольной суммой, сборка не закончена?')
    return r


def run(*a, ok=False):
    r = subprocess.run(a, cwd=ROOT, capture_output=True, text=True)
    if r.returncode and not ok:
        sys.exit(f'{" ".join(a[:4])}: {(r.stderr or r.stdout).strip()}')
    return r.stdout.strip() if not r.returncode else None


def create(name):
    if REPO.exists():
        sys.exit(f'Репозиторий уже есть: {REPO.read_text().strip()}')
    me = json.loads(run('gh', 'api', 'user'))
    if not (ROOT / '.git').exists():
        run('git', 'init', '-b', 'main')
    # в открытой истории виден адрес автора, поэтому берём служебный адрес GitHub, а не настоящую почту
    run('git', 'config', 'user.name', me['login']); run('git', 'config', 'user.email', f'{me["id"]}+{me["login"]}@users.noreply.github.com')
    run('git', 'config', 'credential.https://github.com.helper', '!gh auth git-credential')
    slug = f'{me["login"]}/{name}'
    run('gh', 'repo', 'create', slug, '--public', '--description', 'Образы Кеза и Ларго для Dota 2 и лаунчер для Windows')
    run('git', 'remote', 'add', 'origin', f'https://github.com/{slug}.git'); REPO.write_text(slug + '\n')


def main():
    a = sys.argv[1:]
    if run('gh', 'auth', 'status', ok=True) is None:
        sys.exit('Сначала войди в GitHub: gh auth login --web -s workflow')
    src = sources()
    if '--create' in a:
        create(a[a.index('--create') + 1])
    if not REPO.exists():
        sys.exit('Репозитория ещё нет, см. --create')
    slug = REPO.read_text().strip()
    with tempfile.TemporaryDirectory(dir=ROOT / 'work') as t:
        assets = run('gh', 'release', 'view', 'packs', '-R', slug, '--json', 'assets', '-q', '.assets[].name', ok=True)
        there = set((assets or '').split('\n')) - {''}; before = {}
        if 'catalog.json' in there:
            run('gh', 'release', 'download', 'packs', '-R', slug, '-p', 'catalog.json', '-D', t); before = json.loads(Path(t, 'catalog.json').read_text('utf-8'))
        new = build(src, before); todo = [n for n, r in new['files'].items() if r['name'] not in there]
        run('git', 'add', '-A'); code = run('git', 'status', '--porcelain')
        for n in todo:
            print(f'  {n}: {new["files"][n]["size"] / 1e6:.0f} МБ')
        if code:
            print('Код лаунчера изменился:\n' + code)
        ahead = run('git', 'rev-parse', '-q', '--verify', 'origin/main', ok=True) is None or run('git', 'log', '--oneline', 'origin/main..HEAD')
        if not (todo or code or ahead or new != before):
            return print('На GitHub уже всё свежее.')
        if '--yes' not in a and '--create' not in a and input(f'Выложить в {slug}? [д/н] ').strip().lower() not in ('д', 'да', 'y'):
            return
        if code:
            run('git', 'commit', '-m', 'Обновление лаунчера')
        if assets is None:                   # релизу нужна хотя бы одна запись в истории; сборка exe паков не ждёт
            run('git', 'push', '-u', 'origin', 'main')
            run('gh', 'release', 'create', 'packs', '-R', slug, '--title', 'Паки', '--latest=false', '--notes', 'Файлы для лаунчера. Сам лаунчер лежит в соседнем релизе.')
        for n in todo:
            link = Path(t, new['files'][n]['name']); link.symlink_to(Path(src[n]).resolve()); print('Выкладываю', link.name, flush=True)
            run('gh', 'release', 'upload', 'packs', str(link), '-R', slug, '--clobber')
        c = Path(t, 'catalog.json'); c.write_text(json.dumps(new, ensure_ascii=False, indent=1), 'utf-8')
        run('gh', 'release', 'upload', 'packs', str(c), '-R', slug, '--clobber')
        for n in there - {r['name'] for r in new['files'].values()} - {'catalog.json'}:
            run('gh', 'release', 'delete-asset', 'packs', n, '-R', slug, '-y')
        run('git', 'push', '-u', 'origin', 'main')   # код после паков: новому лаунчеру нужны новые файлы
    print(f'Готово. Лаунчер для друга: https://github.com/{slug}/releases/download/launcher/KezLauncher.exe')


if __name__ == '__main__':
    main()
