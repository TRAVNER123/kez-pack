"""Лаунчер с паками из сети: всё на макете игры и на своём сервере вместо GitHub. Работает и на Windows.
python launcher/check_online.py [папка для снимков]"""
import http.server, io, json, os, re, sys, tempfile, threading, time, zipfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
T = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); t = Path(T.name); web = t / 'web'; (web / 'packs').mkdir(parents=True); (web / 'launcher').mkdir()
shots = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
if shots: shots.mkdir(parents=True, exist_ok=True)
cut, slow, seen = set(), set(), []           # какие файлы оборвать на середине, какие отдать до половины и замолчать; что запрашивали


class Web(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        p = web / self.path.lstrip('/'); r = self.headers.get('Range'); seen.append((p.name, r))
        if not p.is_file(): return self.send_error(404)
        b = p.read_bytes(); a = int(re.search(r'\d+', r)[0]) if r else 0
        self.send_response(206 if r else 200); self.send_header('Content-Length', str(len(b) - a)); self.end_headers()
        if p.name in cut:
            cut.discard(p.name); self.wfile.write(b[a:a + (len(b) - a) // 2]); self.wfile.flush(); self.connection.close(); return
        if p.name in slow:
            self.wfile.write(b[a:a + (len(b) - a) // 2]); self.wfile.flush(); hold.wait(25); return
        self.wfile.write(b[a:])


hold = threading.Event()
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
    m = L.own(key) or L.inst; f[m.MINE[m.NAME]] = b'1'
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
ran.clear(); snow = big.with_name(L.yeti.NAME); click(w, 'yeti', w.play)
check('Примал: скачан и поставлен рядом с Ларго и Кезом', w.now == ('yeti', True) and snow.read_bytes() == src['yeti.vpk'].read_bytes() and w.states == {'kez': ('yata', True), 'largo': ('sifu', True), 'beast': ('yeti', True)} and ran == [['-applaunch', '570']]); w.stop_waiting(); snap(w, 'yeti')
src['yeti.vpk'] = pack('yeti', 2); release(src); look(w); check('Примал: вышел новый пак', w.news.text() == 'Доступно обновление: Снежный йети' and w.only.text() == 'Обновить')
click(w, 'yeti', w.only); check('Примал: обновлён', w.now == ('yeti', True) and snow.read_bytes() == src['yeti.vpk'].read_bytes() and not w.news.isVisible())
src['yata.vpk'] = pack('yata', 2); release(src); look(w); check('обновление Кеза', w.news.text() == 'Доступно обновление: Ятагарасу')

before = dst.read_bytes(); n = json.loads((web / 'packs/catalog.json').read_text())['files']['yata.vpk']['name']; good = (web / 'packs' / n).read_bytes()
(web / 'packs' / n).write_bytes(bytes(len(good))); click(w, 'yata', w.only)
check('испорченный файл не ставится', 'ошибкой' in w.status.text() and dst.read_bytes() == before)
(web / 'packs' / n).write_bytes(good); click(w, 'yata', w.only); check('после починки ставится', w.now == ('yata', True))
src['yata.vpk'] = pack('yata', 3); release(src); click(w, 'arcana', w.only)
check('аркана поверх', w.now == ('arcana', True)); look(w); src['yata.vpk'] = pack('yata', 4); release(src); click(w, 'yata', w.only)
check('список устарел прямо перед загрузкой', w.now == ('yata', True) and dst.read_bytes() == src['yata.vpk'].read_bytes())
opened = []; w.open_video = lambda: opened.append(w.key); w.choose('yata_old'); w.video.click(); wait(lambda: not w.busy); check('ролик скачан и открыт', opened == ['yata_old'] and L.NET.have('yata_old.mp4'))


def begin(w, k, b, name):
    """Начать загрузку, которая зависнет на половине, как при плохой связи."""
    w.choose(k); hold.clear(); slow.add(json.loads((web / 'packs/catalog.json').read_text())['files'][name]['name']); b.click()
    return wait(lambda: L.NET.partial(name) > 0 and 'Скачиваю' in w.status.text() and w.meter.part > 0, 5)


def press(w, b):
    a = time.time(); b.click(); wait(lambda: not w.busy); hold.set(); slow.clear(); return time.time() - a < 3


ran.clear(); src['sifu.vpk'] = pack('sifu', 9); release(src); look(w); before = big.read_bytes(); part = lambda: list(L.NET.path('sifu.vpk').parent.glob('*.part'))
check('во время загрузки видны «Остановить» и «Убрать»', begin(w, 'sifu', w.play, 'sifu.vpk') and w.halt_b.isVisible() and w.drop_b.isVisible() and w.meter.isVisible() and not w.only.isVisible() and not w.video.isVisible()); snap(w, 'loading')
check('«Остановить» срабатывает сразу, Дота не запущена', press(w, w.halt_b) and not ran and big.read_bytes() == before and part())
check('после остановки: «Продолжить» и «Убрать»', w.only.text() == 'Продолжить' and w.only.isEnabled() and w.drop_b.isVisible() and w.meter.isVisible() and not w.halt_b.isVisible() and 'остановлена' in w.status.text()); snap(w, 'stopped')
w.choose('stock'); check('у других образов полоски нет', not w.meter.isVisible() and not w.drop_b.isVisible())
seen.clear(); click(w, 'sifu', w.only); check('«Продолжить» качает с того же места', any(r for n, r in seen if n.startswith('sifu-')) and w.now == ('sifu', True) and big.read_bytes() == src['sifu.vpk'].read_bytes() and not w.meter.isVisible())
src['sifu.vpk'] = pack('sifu', 10); release(src); look(w); before = big.read_bytes()
check('«Убрать» во время загрузки удаляет скачанное', begin(w, 'sifu', w.only, 'sifu.vpk') and press(w, w.drop_b) and not part() and 'убрана' in w.status.text() and w.only.text() == 'Обновить' and big.read_bytes() == before and not w.drop_b.isVisible())
begin(w, 'sifu', w.only, 'sifu.vpk'); press(w, w.halt_b); had = part(); w.drop_b.click()
check('«Убрать» после остановки', had and not part() and not w.drop_b.isVisible() and w.only.text() == 'Обновить')
click(w, 'sifu', w.only); check('после отмены ставится заново', w.now == ('sifu', True) and big.read_bytes() == src['sifu.vpk'].read_bytes())
src['yata_old.mp4'] = pack('arcana', 77); release(src); look(w); opened.clear()
check('ролик тоже останавливается', begin(w, 'yata_old', w.video, 'yata_old.mp4') and press(w, w.halt_b) and not opened and w.video.isVisible() and 'Ролик' in w.status.text())
w.video.click(); wait(lambda: not w.busy); check('и докачивается', opened == ['yata_old'])

exe = t / 'Kez.exe'; exe.write_bytes(b'old'); fresh = os.urandom(900000); (web / 'launcher/KezLauncher.exe').write_bytes(fresh); started = []
(web / 'launcher/launcher.json').write_text(json.dumps(dict(version=7, sha256=online.hashlib.sha256(fresh).hexdigest(), size=len(fresh)))); look(w)
check('новый лаунчер: «Доступно обновление»', w.news.isVisible() and w.news.text() == 'Доступно обновление лаунчера'); snap(w, 'update_launcher')
online.restart = started.append; sys.executable, keep = str(exe), sys.executable; w.news.click(); wait(lambda: started, 10); sys.executable = keep
check('лаунчер заменил себя и перезапустился', started == [str(exe)] and exe.read_bytes() == fresh and (t / 'Kez.exe.old').read_bytes() == b'old' and not w.isVisible())
w.timer.stop(); w.look.stop(); L.NET.closed = False; L.NET.launcher = {}

g = game('english'); w = L.Launcher(str(g)); w.show(); wait(lambda: False, .5); L.NET.launcher = {}; ran.clear(); click(w, 'panda', w.play); d = g / 'game/dota_dutch'
check('английский клиент', w.now == ('panda', True) and (d / 'pak69_dir.vpk').exists() and ran == [['-applaunch', '570', '-language', 'dutch']]); w.stop_waiting()
click(w, 'yeti', w.only); check('английский клиент: йети со своими текстами', w.now == ('yeti', True) and (d / L.yeti.NAME).exists() and (d / L.yeti.TEXT).exists())
click(w, 'yata', w.only); click(w, 'panda', w.only); click(w, 'yeti', w.only); click(w, 'stock', w.only); check('всё убрано', w.states == {'kez': ('stock', True), 'largo': ('stock', True), 'beast': ('stock', True)} and not list(d.glob('pak*')))
L.NET.closed = True; w.timer.stop(); w.look.stop(); w.close()
if os.name == 'nt':
    check('Windows: список программ читается', os.path.basename(sys.executable).lower() in L.inst.processes() and real_running() is False)
    check('Windows: путь к Steam', L.inst.steam().lower().endswith('steam.exe'))
print(f'{sum(out)} из {len(out)}'); srv.shutdown(); sys.exit(not all(out))
