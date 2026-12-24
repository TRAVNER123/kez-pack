"""Лаунчер с паками из сети: всё на макете игры и на своём сервере вместо GitHub. Работает и на Windows.
python launcher/check_online.py [папка для снимков]"""
import http.server, io, json, os, re, sys, tempfile, threading, time, zipfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
T = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); t = Path(T.name); web = t / 'web'; (web / 'packs').mkdir(parents=True); (web / 'launcher').mkdir()
shots = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
if shots: shots.mkdir(parents=True, exist_ok=True)
cut, seen = set(), []                        # какие файлы оборвать на середине; что запрашивали


class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        p = web / self.path.lstrip('/'); r = self.headers.get('Range'); seen.append((p.name, r))
        if not p.is_file(): return self.send_error(404)
        b = p.read_bytes(); a = int(re.search(r'\d+', r)[0]) if r else 0
        self.send_response(206 if r else 200); self.send_header('Content-Length', str(len(b) - a)); self.end_headers()
        if p.name in cut:
            cut.discard(p.name); self.wfile.write(b[a:a + (len(b) - a) // 2]); self.wfile.flush(); self.connection.close(); return
        self.wfile.write(b[a:])


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Web); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(KEZ_ONLINE=f'http://127.0.0.1:{srv.server_port}', KEZ_DATA=str(t / 'data'))
import launcher as L, online, publish
online.PAUSE = .02; real_running = L.inst.running; L.inst.running = lambda: False
app = L.QApplication([]); out = []; ran = []; L.QProcess.startDetached = lambda exe, args: (ran.append(args) or True, 1)


def wait(cond, s=20):
    end = time.time() + s
    while not cond() and time.time() < end: app.processEvents(); time.sleep(.01)
    return bool(cond())


def check(name, ok): out.append(bool(ok)); print('да ' if ok else 'НЕТ', name, flush=True)


def pack(key, build):
    f = {'junk.bin': os.urandom(1500000), 'build.txt': f'{key} {build}'.encode()}
    if key in L.largo.PACKS: f[L.largo.MINE[L.largo.NAME]] = b'1'
    else: f[L.inst.MINE[L.inst.NAME]] = b'1'
    p = t / f'{key}.vpk'; L.inst.write_vpk(str(p), f); return p


def frames():
    im = L.QImage(94, 104, L.QImage.Format.Format_RGB32); im.fill(L.QColor('#884422')); p = t / 'f.jpg'; im.save(str(p)); z = t / 'stock.idle.zip'
    with zipfile.ZipFile(z, 'w') as f: [f.writestr(f'{i:03}.jpg', p.read_bytes()) for i in range(5)]
    return z


def release(src):
    """То же, что делает publish.py: новые файлы, список, уборка старых."""
    c = web / 'packs/catalog.json'; new = publish.build(src, json.loads(c.read_text()) if c.exists() else {})
    for n, r in new['files'].items(): (web / 'packs' / r['name']).write_bytes(Path(src[n]).read_bytes())
    c.write_text(json.dumps(new)); keep = {r['name'] for r in new['files'].values()} | {c.name}
    for p in (web / 'packs').iterdir():
        if p.name not in keep: p.unlink()
    return new


def game(lang):
    g = t / lang; (g / 'game/dota/cfg').mkdir(parents=True); (g / 'game/core').mkdir()
    L.inst.write_vpk(str(g / 'game/dota/pak01_dir.vpk'), {'resource/localization/abilities_english.txt': b'text'})
    (g / 'game/dota/cfg/boot.vcfg').write_text(f'"boot"\n{{\n "AudioLanguage" "{lang}"\n}}\n'); return g


def look(w): w.look_online(); n = len(seen); wait(lambda: any(x[0] == 'launcher.json' for x in seen[n:]), 5); wait(lambda: False, .3)
def click(w, k, b): w.choose(k); b.click(); return wait(lambda: not w.busy)
def snap(w, n): wait(lambda: w.mix == 1, 2); w.refresh(); shots and w.grab().save(str(shots / f'{n}.png'))


g = game('russian'); w = L.Launcher(str(g)); w.show(); wait(lambda: False, .5); w.choose('yata')
check('без сети: понятный текст, кнопки закрыты', 'Нет связи' in w.status.text() and not w.play.isEnabled() and not w.news.isVisible())
src = {f'{k}.vpk': pack(k, 1) for k, v in L.VERSIONS.items() if 'vpk' in v}; src['stock.idle.zip'] = frames(); src['yata_old.mp4'] = t / 'f.jpg'
new = release(src); look(w)
check('список получен, размер показан', w.play.isEnabled() and '2 МБ' in w.status.text() and not w.news.isVisible())
w.choose('stock'); check('стойка докачалась сама', wait(lambda: len(w.clip) == 5, 5)); snap(w, 'stock'); w.choose('yata'); snap(w, 'yata')
dst = g / 'game/dota_russian/pak66_dir.vpk'; big = g / 'game/dota_russian/pak68_dir.vpk'
cut.add(new['files']['yata.vpk']['name']); seen.clear(); click(w, 'yata', w.only)
check('обрыв связи: загрузка продолжена с места', any(r for n, r in seen if n.startswith('yata-')) and w.now == ('yata', True) and dst.read_bytes() == src['yata.vpk'].read_bytes())
click(w, 'yata_old', w.only); check('старая версия Кеза отличается от новой', w.now == ('yata_old', True)); seen.clear()
click(w, 'yata', w.only); check('скачанное второй раз не качается', w.now == ('yata', True) and not seen)
click(w, 'sifu', w.play); check('Ларго: скачан, поставлен, игра запущена', w.now == ('sifu', True) and big.read_bytes() == src['sifu.vpk'].read_bytes() and ran == [['-applaunch', '570']]); w.stop_waiting()
snap(w, 'sifu'); check('пока всё свежее, кнопки обновления нет', not w.news.isVisible())

src['sifu.vpk'] = pack('sifu', 2); release(src); look(w)
check('вышел новый пак: «Доступно обновление»', w.news.isVisible() and w.news.text() == 'Доступно обновление: Школа панды' and w.only.text() == 'Обновить'); snap(w, 'update_pack')
w.choose('stock'); w.news.click(); check('кнопка ведёт к образу', w.key == 'sifu')
again = L.Launcher(str(g)); check('после перезапуска устаревший пак узнан', again.now == ('sifu', False) and again.key == 'sifu'); again.timer.stop(); again.look.stop(); again.close(); L.NET.closed = False
click(w, 'sifu', w.only); check('пак обновлён', w.now == ('sifu', True) and big.read_bytes() == src['sifu.vpk'].read_bytes() and not w.news.isVisible())
src['yata.vpk'] = pack('yata', 2); release(src); look(w); check('обновление Кеза', w.news.text() == 'Доступно обновление: Ятагарасу')

before = dst.read_bytes(); n = json.loads((web / 'packs/catalog.json').read_text())['files']['yata.vpk']['name']; good = (web / 'packs' / n).read_bytes()
(web / 'packs' / n).write_bytes(bytes(len(good))); click(w, 'yata', w.only)
check('испорченный файл не ставится', 'ошибкой' in w.status.text() and dst.read_bytes() == before)
(web / 'packs' / n).write_bytes(good); click(w, 'yata', w.only); check('после починки ставится', w.now == ('yata', True))
src['yata.vpk'] = pack('yata', 3); release(src); click(w, 'arcana', w.only)
check('аркана поверх', w.now == ('arcana', True)); look(w); src['yata.vpk'] = pack('yata', 4); release(src); click(w, 'yata', w.only)
check('список устарел прямо перед загрузкой', w.now == ('yata', True) and dst.read_bytes() == src['yata.vpk'].read_bytes())
opened = []; w.open_video = lambda: opened.append(w.key); w.choose('yata_old'); w.video.click(); wait(lambda: not w.busy); check('ролик скачан и открыт', opened == ['yata_old'] and L.NET.have('yata_old.mp4'))

exe = t / 'Kez.exe'; exe.write_bytes(b'old'); fresh = os.urandom(900000); (web / 'launcher/KezLauncher.exe').write_bytes(fresh); started = []
(web / 'launcher/launcher.json').write_text(json.dumps(dict(version=7, sha256=online.hashlib.sha256(fresh).hexdigest(), size=len(fresh)))); look(w)
check('новый лаунчер: «Доступно обновление»', w.news.isVisible() and w.news.text() == 'Доступно обновление лаунчера'); snap(w, 'update_launcher')
online.restart = started.append; sys.executable, keep = str(exe), sys.executable; w.news.click(); wait(lambda: started, 10); sys.executable = keep
check('лаунчер заменил себя и перезапустился', started == [str(exe)] and exe.read_bytes() == fresh and (t / 'Kez.exe.old').read_bytes() == b'old' and not w.isVisible())
w.timer.stop(); w.look.stop(); L.NET.closed = False; L.NET.launcher = {}

g = game('english'); w = L.Launcher(str(g)); w.show(); wait(lambda: False, .5); L.NET.launcher = {}; ran.clear(); click(w, 'panda', w.play); d = g / 'game/dota_dutch'
check('английский клиент', w.now == ('panda', True) and (d / 'pak69_dir.vpk').exists() and ran == [['-applaunch', '570', '-language', 'dutch']]); w.stop_waiting()
click(w, 'yata', w.only); click(w, 'panda', w.only); click(w, 'stock', w.only); check('всё убрано', w.states == {'kez': ('stock', True), 'largo': ('stock', True)} and not d.exists() or not list(d.glob('pak*')))
L.NET.closed = True; w.timer.stop(); w.look.stop(); w.close()
if os.name == 'nt':
    check('Windows: список программ читается', os.path.basename(sys.executable).lower() in L.inst.processes() and real_running() is False)
    check('Windows: путь к Steam', L.inst.steam().lower().endswith('steam.exe'))
print(f'{sum(out)} из {len(out)}'); srv.shutdown(); sys.exit(not all(out))
