"""Паки и обновления с GitHub для версии лаунчера, которую скачивают готовым exe.

В репозитории два постоянных релиза:
  packs     catalog.json и сами файлы: <ключ>.vpk, <ключ>.idle.zip, <ключ>.mp4. Выкладывает launcher/publish.py
  launcher  KezLauncher.exe и launcher.json с номером сборки. Выкладывает GitHub Actions
Скачанное лежит в %LOCALAPPDATA%/KezLauncher, рядом с каждым файлом его контрольная сумма."""
import hashlib, http.client, json, os, select, shutil, ssl, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

KEEP = 65536 * 4


class NetError(Exception):
    """Текст ошибки сразу годится для окна."""


class Gone(NetError):
    """Файла по ссылке уже нет: паки успели обновиться."""


class Stopped(NetError):
    """Загрузку остановил человек."""


class Halt:
    """Кнопка «Остановить» для одной загрузки. drop: заодно удалить скачанную часть."""
    def __init__(self):
        self.on = self.drop = False

    def stop(self, drop=False):
        self.drop, self.on = drop, True


def arrive(reply, look, limit=30):
    """Ждёт следующий кусок, часто вызывая look: само чтение на зависшей связи в Windows не прервать."""
    sock = getattr(getattr(reply.fp, 'raw', None), '_sock', None); end = time.monotonic() + limit
    while sock and not (hasattr(sock, 'pending') and sock.pending()) and not select.select([sock], [], [], .2)[0]:
        look()
        if time.monotonic() > end:
            raise TimeoutError


def tls():
    """Сертификаты системы и certifi: на свежей Windows системных может не хватать."""
    c = ssl.create_default_context()
    try:
        import certifi
        c.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return c


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class Net:
    def __init__(self, base, version, data):
        self.base, self.version, self.data = base.rstrip('/'), version, Path(data)
        self.closed = False; self.reached = False; self.launcher = {}; self.idle_lock = threading.Lock(); self.tls = tls()
        try:
            self.files = self.rows(json.loads((self.data / 'catalog.json').read_text('utf-8')))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.files = {}

    @staticmethod
    def rows(catalog):
        return {n: dict(name=str(r['name']), sha256=str(r['sha256']), size=int(r['size']), old=[str(x) for x in r.get('old', [])])
                for n, r in catalog['files'].items()}

    def open(self, url, start=0):
        h = {'User-Agent': 'KezLauncher', 'Cache-Control': 'no-cache'}
        if start:
            h['Range'] = f'bytes={start}-'
        return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30, context=self.tls)

    def check(self):
        """Свежий список паков и номер последней сборки лаунчера. Без интернета остаётся прошлый список."""
        self.reached = False
        for part in ('packs/catalog.json', 'launcher/launcher.json'):
            try:
                with self.open(f'{self.base}/{part}') as r:
                    d = json.loads(r.read(1 << 22))
                if part.startswith('packs'):
                    self.files = self.rows(d); self.reached = True
                    self.data.mkdir(parents=True, exist_ok=True)
                    tmp = self.data / 'catalog.json.new'; tmp.write_text(json.dumps(d), 'utf-8'); os.replace(tmp, self.data / 'catalog.json')
                else:
                    self.launcher = dict(name='KezLauncher.exe', version=int(d['version']), sha256=str(d['sha256']), size=int(d['size']))
            except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
                pass
        return self.reached

    def path(self, name):
        key, ext = name.split('.', 1)
        if ext == 'vpk':                     # установщики узнают архив по имени, поэтому у каждого образа своя папка
            return self.data / 'packs' / key / SLOTS.get(key, 'pak66_dir.vpk')
        return self.data / 'media' / name

    def saved(self, name):
        """Контрольная сумма скачанного файла или пустая строка."""
        p = self.path(name)
        try:
            return Path(f'{p}.sha256').read_text().split()[0] if p.is_file() else ''
        except (OSError, IndexError):
            return ''

    def have(self, name):
        row = self.files.get(name)
        return bool(self.saved(name)) and (not row or self.saved(name) == row['sha256'])

    def parts(self, name):
        p = self.path(name); return p.parent.glob(f'{p.name}.*.part')

    def partial(self, name):
        """Сколько байт недокачанного файла уже лежит на диске."""
        row = self.files.get(name)
        if not row or self.have(name):
            return 0
        try:
            return min(Path(f'{self.path(name)}.{row["sha256"][:8]}.part').stat().st_size, row['size'])
        except OSError:
            return 0

    def drop(self, name):
        """Удаляет недокачанное. Готовые файлы не трогает."""
        for p in self.parts(name):
            try:
                p.unlink()
            except OSError:
                pass

    def size(self, name):
        """Сколько мегабайт придётся скачать."""
        return 0 if self.have(name) or name not in self.files else max(1, round(self.files[name]['size'] / 1e6))

    def available(self, name):
        return name in self.files or self.have(name)

    def known(self, digest):
        """Чей это архив: (ключ, последняя ли сборка). Незнакомый: None."""
        packs = {n[:-4]: r for n, r in self.files.items() if n.endswith('.vpk')}
        for k, r in packs.items():
            if digest == r['sha256']:
                return k, True
        for k, r in packs.items():
            if digest in r['old']:
                return k, False
        return next(((k, k not in packs) for k in KEYS if self.saved(f'{k}.vpk') == digest), None)

    def fetch(self, name, progress=lambda done, size: None, halt=None):
        """Скачивает файл, если свежего ещё нет, и возвращает путь к нему."""
        for last in (False, True):
            if self.have(name):
                return self.path(name)
            row = self.files.get(name)
            if not row:
                raise NetError('Этого образа пока нет на GitHub.' if self.reached else 'Нет связи с GitHub. Проверь интернет.')
            try:
                p = self.path(name); part = self.load(f'{self.base}/packs/{row["name"]}', row, p, progress, halt)
                Path(f'{p}.sha256').unlink(missing_ok=True); os.replace(part, p)
                Path(f'{p}.sha256').write_text(f'{row["sha256"]}  {p.name}\n'); return p
            except Gone:
                if last:
                    raise
                self.check()
            except OSError as e:
                raise NetError(f'Не удалось сохранить файл: {e.strerror or e}')

    def load(self, url, row, path, progress, halt=None):
        """Качает с продолжением после обрыва, сверяет сумму и возвращает временный файл."""
        halt = halt or Halt(); told = 0

        def look():
            if self.closed or halt.on:
                raise Stopped('Загрузка остановлена.')
        path.parent.mkdir(parents=True, exist_ok=True); part = Path(f'{path}.{row["sha256"][:8]}.part'); size = row['size']
        for old in path.parent.glob(f'{path.name}.*.part'):
            if old != part:
                old.unlink(missing_ok=True)
        fails = 0; broken = False
        while fails < 6:
            look(); done = start = part.stat().st_size if part.exists() else 0
            if done < size:
                try:
                    with self.open(url, start) as r:
                        if start and r.status != 206:
                            done = start = 0
                        with open(part, 'ab' if start else 'wb') as f:
                            while done <= size:
                                look()
                                if done > start:     # первый кусок мог прийти вместе с заголовками
                                    arrive(r, look)
                                b = r.read1(KEEP); look()
                                if not b:
                                    break
                                try:
                                    f.write(b)
                                except OSError:
                                    raise NetError('Не хватает места на диске.')
                                done += len(b)
                                if done >= size or time.monotonic() - told > .1:
                                    told = time.monotonic(); progress(min(done, size), size)
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        raise Gone('Файл на GitHub сменился. Попробуй ещё раз через минуту.')
                    if e.code == 416:
                        part.unlink(missing_ok=True)
                except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError, http.client.HTTPException):
                    pass
            if done >= size:
                if done == size and sha256(part) == row['sha256']:
                    look(); return part
                part.unlink(missing_ok=True); broken = True
            fails = 0 if start < done < size else fails + 1   # пока файл растёт, попытки не кончаются
            for _ in range(min(2 ** fails, 10) * 10):
                look()
                time.sleep(.1 * PAUSE)
        raise NetError('Файл скачался с ошибкой. Попробуй позже.' if broken else 'Связь с GitHub пропала. Нажми ещё раз, загрузка продолжится.')

    def newer(self):
        return self.launcher.get('version', 0) > self.version

    def update_self(self, progress, exe=None, halt=None):
        """Ставит новый exe на место работающего. Windows не даёт его удалить, но даёт переименовать."""
        exe = exe or sys.executable; row = self.launcher
        try:
            new = self.load(f'{self.base}/launcher/{row["name"]}', row, self.data / 'media' / 'KezLauncher.exe', progress, halt)
            os.replace(exe, exe + '.old')
            try:
                shutil.copyfile(new, exe)
            except OSError:
                os.replace(exe + '.old', exe); raise
            new.unlink(missing_ok=True)
        except OSError as e:
            raise NetError(f'Не удалось заменить лаунчер ({e.strerror or e}). Перенеси его в обычную папку, например на рабочий стол.')
        return exe


def restart(exe):
    subprocess.Popen([exe], env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'}, close_fds=True)


def start(root, keys, slots):
    """Net для скачанной версии; None у лаунчера, который работает из папки с готовыми паками.
    KEZ_ONLINE подменяет адрес, это нужно проверкам."""
    global KEYS, SLOTS
    KEYS, SLOTS = tuple(keys), dict(slots)       # slots: имя архива у образов, которые ставятся не на место Кеза
    base, version = os.environ.get('KEZ_ONLINE'), 0
    if getattr(sys, 'frozen', False):
        try:
            Path(sys.executable + '.old').unlink(missing_ok=True)
        except OSError:
            pass                             # прошлая версия ещё закрывается, уберётся в следующий раз
        b = json.loads(Path(root, 'launcher/build.json').read_text('utf-8'))
        base, version = base or f'https://github.com/{b["repo"]}/releases/download', b['version']
    if not base:
        return None
    home = os.environ.get('KEZ_DATA') or os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~/.cache'), 'KezLauncher')
    return Net(base, version, home)


KEYS, SLOTS = (), {}
PAUSE = 1
