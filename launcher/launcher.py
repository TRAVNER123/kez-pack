"""Выбор независимых паков Кеза, Ларго и Примала и запуск Dota 2 через Steam.

python3 launcher.py [--game "/путь/к/dota 2 beta"]
Из этого же файла собирается KezLauncher.exe для Windows: он берёт паки с GitHub, см. online.py и publish.py."""
import contextlib, hashlib, importlib.util, io, os, struct, sys, threading, time, zipfile
from functools import lru_cache
from pathlib import Path
from PyQt6.QtCore import QEvent, QPointF, QProcess, QRect, QRectF, Qt, QTimer, QUrl, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QApplication, QButtonGroup, QLabel, QPushButton, QWidget
import online

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if getattr(sys, 'frozen', False):               # внутри exe файлы лежат в тех же папках, что и в проекте
    ROOT = sys._MEIPASS; HERE = f'{ROOT}/launcher'
spec = importlib.util.spec_from_file_location('kez_install', f'{ROOT}/src/install.py')
inst = importlib.util.module_from_spec(spec); spec.loader.exec_module(inst)
spec = importlib.util.spec_from_file_location('largo_install', f'{ROOT}/largo/src/largo_install.py')
largo = importlib.util.module_from_spec(spec); spec.loader.exec_module(largo)
spec = importlib.util.spec_from_file_location('yeti_install', f'{ROOT}/yeti/src/yeti_install.py')
yeti = importlib.util.module_from_spec(spec); spec.loader.exec_module(yeti); yeti = yeti.setup

# Новый образ: добавь запись сюда, архив в SRC в shots.py и запусти shots.py, он снимет картинку img/<ключ>.jpg.
# mark: папка внутри архива, по которой образ узнаётся, даже если стоит неизвестная сборка. Первая версия считается основной.
SETS = [
    dict(name='Стандартный Кез', color='#4d9fd6', about='Оригинальный образ Кеза. Выбор этого образа снимает только пак Кеза.',
         versions=[dict(key='stock', name='Без модов')]),
    dict(name='Ятагарасу', color='#d99a4a', about='Солнечный ворон: чёрные перья, бронза и тёмно-красная ткань.', mark=b'heroes/kez/yata\0',
         versions=[dict(key='yata', name='Новая версия', sub='Спокойные эффекты, матовая бронза, простые перья', vpk=f'{ROOT}/dist/pak66_dir.vpk'),
                   dict(key='yata_old', name='Старая версия', sub='Яркое золото, большой нимб, огненные печати', vpk=f'{ROOT}/dist/old/pak66_dir.vpk',
                        video=f'{ROOT}/preview/yatagarasu.mp4')]),
    dict(name='Последний росчерк Казурай', color='#d1553c', about='Журавль-каллиграф: катана пишет киноварью, саи пишут тушью.', mark=b'heroes/kez/crane\0',
         versions=[dict(key='arcana', name='Аркана', vpk=f'{ROOT}/arcana/dist/pak66_dir.vpk', video=f'{ROOT}/arcana/preview/arcana.mp4')]),
    dict(name='Образы Ларго', color='#39987e', hero='largo',
         versions=[dict(key='sifu', name='Школа панды', color='#c8553d', vpk=str(largo.PACKS['sifu']),
                        about='Ларго — мастер кунг-фу в капюшоне из меха панды, с бамбуковой лютней. Песни зовут огненного дракона, лотосы и облака.',
                        sub='Новая модель, у каждой способности своя форма',
                        video=f'{ROOT}/largo/sifu/preview/largo.mp4'),
                   dict(key='panda', name='Мастер бамбука', color='#b47739', vpk=str(largo.PACKS['panda']),
                        about='Старый мастер бьёт по струнам. По земле расходятся огненные, нефритовые и фиолетовые волны.',
                        sub='Панда в броне, яркие печати и след медвежьей лапы',
                        video=f'{ROOT}/largo/panda/preview/largo.mp4'),
                   dict(key='largo', name='Жабий стиль', vpk=str(largo.PACK),
                        about='Ларго в киноварной куртке с лакированной лютней. При лечении вокруг цели кружат карпы.',
                        sub='Первая версия с лягушкой и мягкими эффектами',
                        video=f'{ROOT}/largo/preview/largo.mp4')]),
    dict(name='Снежный йети', color='#3f9fd8', hero='beast',
         versions=[dict(key='yeti', name='Снежный йети', vpk=str(yeti.PACK),
                        about='Примал бежит лавиной, топчет ледяные следы и бросает снежный ком. Надень на него набор The Abominable Snowbeast.',
                        video=f'{ROOT}/yeti/preview/yeti.mp4')]),
]
VERSIONS = {v['key']: v for s in SETS for v in s['versions']}
HEROES = {v['key']: s.get('hero', 'kez') for s in SETS for v in s['versions']}
# У каждого героя, кроме Кеза, свой установщик и свой номер архива, поэтому паки друг другу не мешают
OTHERS = dict(largo=largo, beast=yeti)
WHO = dict(largo='Ларго', beast='Примала')
# Названия иконок в том же порядке, что SKILLS в shots.py
SKILLS = dict(
    kez=('Echo Slash', 'Grappling Claw', 'Kazurai Katana', 'Raptor Dance', 'Switch Discipline',
         'Falcon Rush', 'Talon Toss', 'Shodo Sai', "Raven's Veil", 'Switch Discipline', 'Switch Discipline'),
    largo=('Цепкий язык', 'Топот', 'Квакающий гений', 'На бис', 'Рапсодия', 'Бой', 'Лечение', 'Скорость'),
    beast=('Onslaught', 'Begin Onslaught', 'Trample', 'Uproar', 'Pulverize', 'Rock Throw',
           'Uproar: пусто', 'Uproar: копится', 'Uproar: предел'))
NET = online.start(ROOT, VERSIONS, {k: m.NAME for m in OTHERS.values() for k in m.PACKS})
switch = None                                # «Беру Кеза»: образ виден только в твоих матчах (zamer/switch.py)
if not NET and sys.platform.startswith('linux') and os.path.isfile(f'{ROOT}/zamer/switch.py'):
    sys.path.insert(0, f'{ROOT}/zamer')
    import switch
if NET:                                      # паки, стойки и ролики скачиваются по требованию
    for k, v in VERSIONS.items():
        if 'vpk' in v:
            v['vpk'] = str(NET.path(f'{k}.vpk'))
        if 'video' in v:
            v['video'] = str(NET.path(f'{k}.mp4'))
    for m in OTHERS.values():
        m.PACKS.update({k: NET.path(f'{k}.vpk') for k in m.PACKS})


def own(key):
    """Установщик героя, которому принадлежит образ. У Кеза None: его ставит общий install.py."""
    return OTHERS.get(HEROES.get(key))


def tree(path):
    """Каталог архива: имена и контрольные суммы всех файлов, без самих данных."""
    try:
        with open(path, 'rb') as f:
            sig, ver, size = struct.unpack('<III', f.read(12))
            return f.read(size + (16 if ver == 2 else 0)) if sig == 0x55AA1234 else b''
    except (OSError, struct.error):
        return b''


def installed(game):
    """(ключ стоящего пака, свежий ли он). Чужой архив на нашем месте: ('foreign', True)."""
    lang = inst.language(game)
    path = f'{game}/game/dota_{"dutch" if lang == "english" else lang}/{inst.NAME}'
    if switch and switch.holds(game, 'kez'):
        return switch.mine(game, 'kez'), True
    if not os.path.exists(path):
        return 'stock', True
    if switch and os.path.exists(switch.Z.SAVED):
        path = switch.Z.SAVED                # переключатель прежней версии: образ внутри виден по копии пака
    t = tree(path)
    if NET and t:
        st = os.stat(path); hit = NET.known(digest(path, (st.st_size, st.st_mtime_ns)))
        if hit and HEROES.get(hit[0]) == 'kez':
            return hit
    for v in () if NET else VERSIONS.values():
        if HEROES[v['key']] == 'kez' and t and 'vpk' in v and t == tree(v['vpk']):
            return v['key'], True
    for x in reversed(SETS):
        if x.get('mark') and x['mark'] in t:
            return x['versions'][0]['key'], False
    return 'foreign', True


@lru_cache(maxsize=8)
def digest(path, stamp):
    return online.sha256(path)


@lru_cache(maxsize=16)
def archive_hash(m, path, stamp):
    """Считываем содержимое только при смене файла, а не при каждом тике таймера."""
    if not m.owned(path):
        return None
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').digest()


def archive_id(m, path):
    st = path.lstat()
    return archive_hash(m, path, (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))


def installed_other(game, m):
    """То же, что installed, для героя со своим установщиком m."""
    lang = inst.language(game)
    folder = Path(game) / 'game' / ('dota_dutch' if lang == 'english' else 'dota_' + lang)
    path = folder / m.NAME
    hero = next(h for h, x in OTHERS.items() if x is m)
    if switch and switch.holds(game, hero):
        return switch.shown(game, hero), True
    try:
        if folder.is_symlink() or any(folder.glob(m.NAME[:6] + '[0-9][0-9][0-9].vpk')):
            return 'foreign', True
        if not os.path.lexists(path):
            return 'stock', True
        current = archive_id(m, path)
        if not current:
            return 'foreign', True
        key = next((k for k, pack in m.PACKS.items() if pack.is_file() and current == archive_id(m, pack)), None)
        fresh = key is not None
        if NET:
            key, fresh = NET.known(current.hex()) or (None, False)
        if not key:
            t = tree(path)
            key = 'yeti' if m is yeti else 'sifu' if b'hero_largo/sifu\0' in t else 'panda' if b'hero_largo/toad\0' in t and b'panda_stamp\0' in t else 'largo'
        if lang == 'english':
            text = folder / m.TEXT
            fresh = fresh and text.is_file() and bool(archive_id(m, text))
        return key, fresh
    except OSError:
        return 'foreign', True


def apply(game, pack, drop=False):
    """Ставит пак или убирает его. Возвращает текст ошибки, пустой при успехе."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            m = own(pack.get('key'))
            hero = HEROES.get(pack.get('key'))
            if switch and switch.holds(game, hero):     # переключатель стоит: меняется и при запущенной Доте
                switch.choose(game, hero, 'stock' if drop or 'vpk' not in pack else pack['key'])
                return ''
            if 'vpk' in pack and not m and not os.path.isfile(pack['vpk']):
                return f'Нет собранного пака: {pack["vpk"]}'
            keep = bool(switch and switch.standing())
            if keep:
                switch.off(game)                        # обычная установка идёт без переключателя
            if m:
                if drop:
                    m.remove(Path(game))
                else:
                    m.install(Path(game), inst.language(game), pack['key'])
            elif 'vpk' in pack:
                inst.PACK = pack['vpk']; inst.install(game)
            else:
                inst.remove(game)
            if switch and (keep or not m and 'vpk' in pack):
                switch.on(game)      # образ Кеза всегда стоит переключателем: потом его можно менять при запущенной Доте
    except (SystemExit, Exception) as e:
        return str(e) or type(e).__name__
    return ''


W, H = 1120, 660                             # размер окна; при увеличении всё растёт пропорционально высоте или ширине
FACES = dict(kez=QRectF(946, 77, 370, 370), largo=QRectF(1072, 84, 372, 372), beast=QRectF(1032, 306, 366, 366))   # голова на картинке 1760x1040
LIVE, FPS = QRectF(820, 0, 940, 1040), 30    # где на картинке двигается герой; то же, что в shots.py
INK, DIM, DARK = QColor('#f0ebe0'), QColor('#b3b7c0'), QColor('#101217')


def art(key):
    return QPixmap(f'{HERE}/img/{key}.jpg')


def idle(key):
    """Сжатые кадры стойки; распаковываются по одному. Нет архива: картинка просто стоит."""
    try:
        with zipfile.ZipFile(NET.path(f'{key}.idle.zip') if NET else f'{HERE}/img/{key}.idle.zip') as z:
            return [z.read(n) for n in sorted(z.namelist())]
    except (OSError, zipfile.BadZipFile):
        return []


def smooth(w):
    """Кисть в координатах макета 1120x660 и размер виджета в них же."""
    q = QPainter(w); q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    k = w.window().k; q.scale(k, k); return q, QRectF(0, 0, w.width() / k, w.height() / k)


def text(q, rect, s, size, color=INK, bold=False, flags=Qt.AlignmentFlag.AlignVCenter):
    f = QFont(q.font()); f.setPixelSize(size); f.setBold(bold); q.setFont(f); q.setPen(color); q.drawText(rect, flags, s)


class Pick(QAbstractButton):
    """Общее для значка образа и строки версии: картинка, обводка выбранного, отметка стоящего."""
    def __init__(self, parent, key, color, label):
        super().__init__(parent)
        self.key, self.color, self.note = key, QColor(color), ''
        self.setText(label); self.setCheckable(True); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover); self.set_art(key)

    def set_art(self, key):
        self.key = key; self.pic = art(key); self.update()

    def set_note(self, note):
        if note != self.note:
            self.note = note; self.update()

    def lit(self):
        return self.isChecked() or self.underMouse()

    def face(self, q, r, radius):
        p = QPainterPath(); p.addRoundedRect(r, radius, radius)
        q.save(); q.setClipPath(p); q.setOpacity(1 if self.lit() else .55)
        q.drawPixmap(r, self.pic, FACES[HEROES[self.key]]); q.restore()

    def frame(self, q, r, radius):
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.setPen(QPen(self.color if self.isChecked() else QColor(255, 255, 255, 70 if self.underMouse() else 30), 2 if self.isChecked() else 1))
        q.drawRoundedRect(r, radius, radius)
        if self.hasFocus():
            q.setPen(QPen(INK, 1, Qt.PenStyle.DotLine)); q.drawRoundedRect(r.adjusted(3, 3, -3, -3), radius - 2, radius - 2)


class SetButton(Pick):
    def paintEvent(self, _):
        q, r = smooth(self); r = r.adjusted(4, 4, -4, -4)
        self.face(q, r, 10); self.frame(q, r, 10)
        if self.note:
            q.setPen(QPen(DARK, 3)); q.setBrush(QColor('#8fc26a')); q.drawEllipse(QPointF(r.right() - 3, r.top() + 3), 7, 7)


class VersionRow(Pick):
    def __init__(self, parent, version, color):
        super().__init__(parent, version['key'], color, version['name'])
        self.sub = version.get('sub', ''); self.setAccessibleDescription(self.sub)

    def paintEvent(self, _):
        q, r = smooth(self); r = r.adjusted(1.5, 1.5, -1.5, -1.5); p = QPainterPath(); p.addRoundedRect(r, 9, 9)
        q.fillPath(p, QColor(30, 33, 41, 235 if self.lit() else 170))
        self.face(q, QRectF(r.x() + 7, r.y() + 7, r.height() - 14, r.height() - 14), 6)
        x = r.x() + r.height() + 6; w = r.right() - x - 12; t = r.y() + (14 if r.height() > 80 else 8)
        text(q, QRectF(x, t, w, 22), self.text(), 16, INK, True)
        if self.note:
            text(q, QRectF(x, t, w, 22), self.note, 12, QColor('#a5d383'), True, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        text(q, QRectF(x, t + 26, w, 40), self.sub, 13, DIM, False, Qt.TextFlag.TextWordWrap)
        self.frame(q, r, 9)


def skill_layout(key):
    """Где на странице образа иконки: ([(номер, x, y, сторона)], [(заголовок, x, y)], подписывать ли)."""
    if HEROES[key] == 'largo':
        return [(i, 135 + i * 51 + (10 if i >= 5 else 0), 512, 44) for i in range(8)], [('Способности', 136, 480), ('Песни', 401, 480)], False
    if HEROES[key] == 'beast':
        return [(n, 136 + i * 85, y, 70) for y, row in ((294, (0, 1, 2, 4, 5)), (436, (3, 6, 7, 8))) for i, n in enumerate(row)], \
            [('Способности', 136, 264), ('Ярость', 136, 406)], True
    if key in ('yata', 'yata_old'):          # под строками версий места на один ряд, смена оружия посередине
        return [(i, 136 + i * 43 + (i > 3) * 10 + (i > 4) * 10, 512, 40) for i in range(9)], [('Катана', 136, 480), ('Саи', 371, 480)], False
    return [(n, 136 + i * 85, y, 70) for y, row in ((294, (0, 1, 2, 3, 9)), (436, (5, 6, 7, 8, 10))) for i, n in enumerate(row)], \
        [('Катана', 136, 264), ('Саи', 136, 406)], True


class SkillIcon(QWidget):
    """Миниатюра из пака; при наведении рядом показывается крупная."""
    def __init__(self, parent):
        super().__init__(parent)
        self.image, self.name = QPixmap(), ''
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def show_skill(self, image, name):
        self.image, self.name = image, name; self.setAccessibleName(name); self.update()

    def enterEvent(self, e):
        self.window().zoom.open(self)

    def leaveEvent(self, e):
        self.window().zoom.hide()

    def paintEvent(self, _):
        q, r = smooth(self)
        r = r.adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 7, 7)
        q.setClipPath(path)
        q.drawPixmap(r, self.image, QRectF(self.image.rect()))
        q.setClipping(False)
        q.setPen(QPen(QColor(246, 219, 167, 230 if self.underMouse() else 108), 1.5 if self.underMouse() else 1))
        q.drawPath(path)


class Zoom(QWidget):
    """Иконка способности в полном размере и её название."""
    DX, DY = 152, 182

    def __init__(self, parent):
        super().__init__(parent)
        self.image, self.name = QPixmap(), ''
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.hide()

    def open(self, tile):
        k = self.window().k; g = tile.geometry(); self.image, self.name = tile.image, tile.name
        x = max(108 * k, g.center().x() - self.DX * k / 2)
        self.setGeometry(round(x), round(g.top() - (self.DY + 8) * k), round(self.DX * k), round(self.DY * k))
        self.raise_(); self.show(); self.update()

    def paintEvent(self, _):
        q, r = smooth(self); r = r.adjusted(1, 1, -1, -1)
        q.setPen(QPen(QColor(246, 219, 167, 120), 1)); q.setBrush(QColor(20, 22, 28, 250)); q.drawRoundedRect(r, 11, 11)
        im = QRectF(r.center().x() - 64, r.y() + 11, 128, 128); p = QPainterPath(); p.addRoundedRect(im, 8, 8)
        q.save(); q.setClipPath(p); q.drawPixmap(im, self.image, QRectF(self.image.rect())); q.restore()
        text(q, QRectF(r.x(), im.bottom(), r.width(), r.bottom() - im.bottom()), self.name, 14, INK, True, Qt.AlignmentFlag.AlignCenter)


class Meter(QWidget):
    """Полоска загрузки."""
    def __init__(self, parent):
        super().__init__(parent)
        self.part = 0.0; self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.hide()

    def put(self, done, size):
        self.part = done / size if size else 0.0; self.update()

    def paintEvent(self, _):
        q, r = smooth(self); h = r.height(); q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor(255, 255, 255, 34)); q.drawRoundedRect(r, h / 2, h / 2)
        q.setBrush(QColor(self.window().accent).lighter(115)); q.setOpacity(1 if self.window().loading else .55)
        q.drawRoundedRect(QRectF(0, 0, max(h, r.width() * self.part), h), h / 2, h / 2)


class WindowButton(QAbstractButton):
    """Свернуть, развернуть, закрыть."""
    def __init__(self, parent, kind, label):
        super().__init__(parent)
        self.kind = kind; self.setFocusPolicy(Qt.FocusPolicy.NoFocus); self.setToolTip(label); self.setAccessibleName(label); self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _):
        q, r = smooth(self); hot = self.underMouse()
        if hot:
            q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor('#c0392b') if hot and self.kind == 'close' else QColor(255, 255, 255, 38)); q.drawRoundedRect(r, 7, 7)
        q.setBrush(Qt.BrushStyle.NoBrush); q.setPen(QPen(INK if hot else DIM, 1.6, cap=Qt.PenCapStyle.RoundCap)); c = r.center(); x, y = c.x(), c.y()
        if self.kind == 'close':
            q.drawLine(QPointF(x - 5, y - 5), QPointF(x + 5, y + 5)); q.drawLine(QPointF(x - 5, y + 5), QPointF(x + 5, y - 5))
        elif self.kind == 'min':
            q.drawLine(QPointF(x - 5, y), QPointF(x + 5, y))
        elif self.window().big():
            q.drawRect(QRectF(x - 5, y - 2, 7, 7)); q.drawPolyline([QPointF(x - 2, y - 5), QPointF(x + 5, y - 5), QPointF(x + 5, y + 2)])
        else:
            q.drawRect(QRectF(x - 5, y - 5, 10, 10))


class Launcher(QWidget):
    done = pyqtSignal(str, bool)
    progress = pyqtSignal(int, int)          # скачано, всего
    clip_ready = pyqtSignal(str)
    video_ready = pyqtSignal(str)
    checked = pyqtSignal()
    updated = pyqtSignal(str, str)           # новый exe, ошибка

    def __init__(self, game=None):
        super().__init__()
        self.given, self.game = game, game
        self.busy = self.starting = self.loading = False; self.halt = online.Halt(); self.error = ''; self.clips = set()
        self.setWindowTitle('Dota 2 · Кез, Ларго и Примал'); self.setWindowIcon(QIcon(f'{HERE}/img/kez-launcher.png')); self.k = 1.0
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint); self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(W, H); self.resize(W, H); self.spots = []; self.grab_at = None
        self.states = {h: ('', True) for h in ('kez', *OTHERS)}
        self.set = SETS[0]; self.key = 'stock'; self.art = self.before = art('stock'); self.mix = 1.0
        self.clip = idle('stock'); self.step = -1; self.live = self.live_before = None
        self.fade = QVariantAnimation(self); self.fade.setDuration(280); self.fade.setStartValue(0.0); self.fade.setEndValue(1.0)
        self.fade.valueChanged.connect(self.blend)
        self.last = {}                       # какую версию выбирали у каждого образа
        g = QButtonGroup(self); self.sets = []; self.rows = {}
        for i, x in enumerate(SETS):
            b = SetButton(self, x['versions'][0]['key'], x['color'], x['name']); b.setToolTip(x['name'])
            y = {'largo': 344, 'beast': 474}.get(x.get('hero'), 48 + i * 82)
            self.spot(b, 14, y, 72, 72); g.addButton(b); self.sets.append(b); b.clicked.connect(lambda _, x=x: self.choose_set(x))
            if len(x['versions']) > 1:
                gv = QButtonGroup(self)
                for j, v in enumerate(x['versions']):
                    row = VersionRow(self, v, v.get('color', x['color']))
                    y = 229 if x.get('hero') == 'largo' else 268
                    step = 84 if len(x['versions']) > 2 else 104
                    self.spot(row, 136, y + j * step, 410, step - (8 if step < 104 else 10)); gv.addButton(row); self.rows[v['key']] = row
                    row.clicked.connect(lambda _, k=v['key']: self.choose(k))
        self.strips = {k: QPixmap(f'{HERE}/img/{k}.skills.png') for k in VERSIONS}
        self.tiles = [SkillIcon(self) for _ in SKILLS['kez']]; self.skills = []; self.skill_spots = []; self.zoom = Zoom(self)
        self.status = QLabel(self); self.spot(self.status, 136, 586, 440, 48); self.status.setWordWrap(True)
        self.take = QPushButton(self); self.take.setObjectName('take'); self.take.hide(); self.spot(self.take, 858, 498, 236, 66, True)
        self.take.clicked.connect(self.take_kez)
        self.video = QPushButton('Ролик', self); self.only = QPushButton('Поставить', self); self.play = QPushButton('ИГРАТЬ', self)
        self.halt_b = QPushButton('Остановить', self); self.drop_b = QPushButton('Убрать', self); self.meter = Meter(self)
        self.halt_b.setToolTip('Скачанная часть останется, потом можно продолжить'); self.drop_b.setToolTip('Отменить загрузку и удалить скачанную часть')
        self.halt_b.hide(); self.drop_b.hide(); self.halt_b.clicked.connect(lambda: self.stop_load(False)); self.drop_b.clicked.connect(lambda: self.stop_load(True))
        self.spot(self.drop_b, 590, 588, 100, 44, True); self.spot(self.halt_b, 702, 588, 142, 44, True); self.spot(self.meter, 136, 632, 430, 6)
        self.play.setObjectName('play'); self.play.setDefault(True)
        self.spot(self.video, 590, 588, 100, 44, True); self.spot(self.only, 702, 588, 142, 44, True); self.spot(self.play, 858, 578, 236, 60, True)
        self.bar = [WindowButton(self, *a) for a in (('min', 'Свернуть'), ('max', 'Развернуть'), ('close', 'Закрыть'))]
        for i, (b, f) in enumerate(zip(self.bar, (self.showMinimized, self.toggle_big, self.close))):
            self.spot(b, W - 124 + i * 38, 12, 34, 30, True); b.clicked.connect(f)
        self.news = QPushButton(self); self.news.setObjectName('news'); self.news.hide(); self.spot(self.news, W - 514, 12, 380, 30, True)
        self.news.clicked.connect(self.take_news); self.video.clicked.connect(self.show_video)
        self.progress.connect(self.show_progress); self.clip_ready.connect(self.show_clip); self.checked.connect(self.refresh)
        self.video_ready.connect(lambda e: (self.finished(e, False), e or self.open_video())); self.updated.connect(self.relaunch)
        self.only.clicked.connect(lambda: self.go(False)); self.play.clicked.connect(lambda: self.go(True))
        self.done.connect(self.finished)
        self.refresh()
        self.choose(self.initial_key(), False); self.touched = False
        self.play.setFocus()
        self.arrange(); self.breathe()
        self.breath = QTimer(self); self.breath.setTimerType(Qt.TimerType.PreciseTimer); self.breath.timeout.connect(self.breathe); self.breath.start(1000 // FPS // 2)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.timeout.connect(self.rest); self.timer.start(2000)
        if NET:
            self.look = QTimer(self); self.look.timeout.connect(self.look_online); self.look.start(30 * 60 * 1000); self.look_online()

    @property
    def now(self):
        return self.states[HEROES[self.key]]

    def initial_key(self):
        for h in ('beast', 'largo'):
            if self.states[h][0] in OTHERS[h].PACKS:
                return self.states[h][0]
        kez = self.states['kez'][0]
        return kez if kez in VERSIONS else 'stock'

    def spot(self, w, x, y, dx, dy, right=False):
        """Место виджета в макете; right: держаться правого края."""
        self.spots.append((w, x, y, dx, dy, right))

    def arrange(self):
        self.k = k = min(self.width() / W, self.height() / H); ex, ey = self.width() / k - W, self.height() / k - H
        for w, x, y, dx, dy, right in self.spots:
            x += ex if right else 0; y += ey if y > H / 2 + 200 else 0      # нижний ряд держится нижнего края
            w.setGeometry(round(x * k), round(y * k), round(dx * k), round(dy * k))
        for w, (_, x, y, d) in zip(self.skills, self.skill_spots):
            w.setGeometry(round(x * k), round(y * k), round(d * k), round(d * k))
        self.zoom.hide()
        self.style(self.accent); self.update()

    @property
    def accent(self):
        return VERSIONS[self.key].get('color', self.set['color'])

    def resizeEvent(self, _):
        self.arrange()

    def big(self):
        return self.isMaximized() or self.isFullScreen()

    def toggle_big(self):
        self.showNormal() if self.big() else self.showMaximized()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.WindowStateChange:
            self.bar[1].setToolTip('Вернуть размер' if self.big() else 'Развернуть'); self.update(); self.bar[1].update()

    # своей полоски у окна нет, поэтому двигать его можно за любое пустое место
    def mousePressEvent(self, e):
        self.grab_at = e.position() if e.button() == Qt.MouseButton.LeftButton else None

    def mouseMoveEvent(self, e):
        if self.grab_at is not None and (e.position() - self.grab_at).manhattanLength() > 6:
            self.grab_at = None; self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, e):
        self.grab_at = None

    def mouseDoubleClickEvent(self, e):
        self.grab_at = None
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 60 * self.k:
            self.toggle_big()

    def style(self, color):
        c = QColor(color).darker(125); px = lambda n: f'{round(n * self.k)}px'; hot, off = c.lighter(115).name(), c.darker(230).name()
        self.setStyleSheet(f'''
            QLabel {{ color: #d5d7dc; font-size: {px(14)}; }}
            QPushButton {{ color: #f0ebe0; background: rgba(38,42,51,220); border: 1px solid #454b57; border-radius: {px(8)}; font-size: {px(14)}; }}
            QPushButton:hover {{ background: #353b47; }} QPushButton:focus {{ border-color: #f0ebe0; }}
            QPushButton:disabled {{ color: #7b808a; background: rgba(29,32,39,200); border-color: #2d313a; }}
            QPushButton#play {{ background: {c.name()}; border-color: {c.name()}; font-size: {px(20)}; font-weight: bold; }}
            QPushButton#play:hover {{ background: {hot}; }} QPushButton#play:focus {{ border-color: #f0ebe0; }}
            QPushButton#play:disabled {{ background: {off}; border-color: {off}; color: #a29d95; }}
            QPushButton#take {{ color: #14120c; background: #f2c14e; border: {px(2)} solid #fff0c2; font-size: {px(22)}; font-weight: bold; }}
            QPushButton#take:hover {{ background: #ffd36b; }}
            QPushButton#take[on="true"] {{ color: #ffffff; background: #2f9e5b; border-color: #a5f0c4; font-size: {px(17)}; }}
            QPushButton#take:disabled {{ background: #5d5034; border-color: #5d5034; color: #a29d95; }}
            QPushButton#news {{ color: #101217; background: #e2b45c; border-color: #e2b45c; font-weight: bold; }}
            QPushButton#news:hover {{ background: #f0c777; }} QPushButton#news:disabled {{ background: #6d5a35; border-color: #6d5a35; }}
            QToolTip {{ color: #f0ebe0; background: #1d2027; border: 1px solid #454b57; }}''')

    def choose_set(self, x):
        keys = [v['key'] for v in x['versions']]
        active = self.states[HEROES[keys[0]]][0]
        self.choose(self.last.get(x['name']) or (active if active in keys else keys[0]))

    def choose(self, key, animate=True):
        """Выбрать версию: большая картинка и значок образа слева показывают именно её."""
        self.error = ''; self.touched = True
        self.set = next(x for x in SETS if any(v['key'] == key for v in x['versions'])); self.last[self.set['name']] = key
        b = self.sets[SETS.index(self.set)]; b.setChecked(True); b.set_art(key)
        if key in self.rows:
            self.rows[key].setChecked(True)
        for k, row in self.rows.items():
            row.setVisible(any(v['key'] == k for v in self.set['versions']))
        strip = self.strips[key]; self.skill_spots, self.heads, self.named = skill_layout(key) if not strip.isNull() else ([], [], False)
        self.skills = self.tiles[:len(self.skill_spots)]
        for tile, (n, *_) in zip(self.skills, self.skill_spots):
            tile.show_skill(strip.copy(n * 128, 0, 128, 128), SKILLS[HEROES[key]][n])
        for tile in self.tiles:
            tile.setVisible(tile in self.skills)
        if key != self.key:
            self.before_key = self.key
            self.before, self.art, self.key = self.art, art(key), key
            self.live_before, self.clip, self.step = self.live, idle(key), -1; self.live = None; self.breathe()
            self.want_clip(key); self.fade.stop()
            self.fade.start() if animate else self.blend(1.0)
        self.arrange(); self.refresh()

    def breathe(self):
        """Следующий кадр стойки по часам, поэтому темп верный и при пропуске кадров."""
        i = int(time.monotonic() * FPS) % len(self.clip) if self.clip else -1
        if i != self.step:
            self.step = i; self.live = QImage.fromData(self.clip[i], 'JPG')
            z, sx, sy = self.view(self.key); self.update(QRectF((LIVE.x() - sx) / z * self.k, 0, LIVE.width() / z * self.k, self.height()).toAlignedRect())

    def rest(self):
        """Не дышать, когда окна не видно или идёт игра: там процессор нужнее."""
        h = self.windowHandle(); on = not (self.playing or self.isMinimized() or (h and self.isVisible() and not h.isExposed()))
        if on != self.breath.isActive():
            self.breath.start() if on else self.breath.stop()

    def view(self, key):
        """Какая часть картинки 1760x1040 видна: масштаб и левый верхний угол."""
        w, h = self.width() / self.k, self.height() / self.k
        # У Ларго гриф лютни, у Примала лапа близко к краю кадра. Сохраняем весь кадр при любом размере окна.
        z = (max if own(key) else min)(1760 / w, 1040 / h)
        return z, (1760 - w * z) * (.7 if own(key) else .5), (1040 - h * z) / 2

    def scene(self, q, r, key, still, live):
        z, x, y = self.view(key)
        frame = QRectF(-x / z, -y / z, 1760 / z, 1040 / z)
        # Продолжаем фон с краёв кадра на свободное место в окне.
        if x < -0.01:
            q.drawPixmap(QRectF(0, 0, frame.left(), r.height()), still, QRectF(0, 0, 1, 1040))
            q.drawPixmap(QRectF(frame.right(), 0, r.width() - frame.right(), r.height()), still, QRectF(1759, 0, 1, 1040))
        if y < -0.01:
            q.drawPixmap(QRectF(0, 0, r.width(), frame.top()), still, QRectF(0, 0, 1760, 1))
            q.drawPixmap(QRectF(0, frame.bottom(), r.width(), r.height() - frame.bottom()), still, QRectF(0, 1039, 1760, 1))
        q.drawPixmap(frame, still, QRectF(still.rect()))
        if live:
            q.drawImage(QRectF((LIVE.x() - x) / z, (LIVE.y() - y) / z, LIVE.width() / z, LIVE.height() / z), live)

    def blend(self, v):
        self.mix = v; self.update()

    def paintEvent(self, _):
        q, r = smooth(self); w, h = r.width(), r.height()
        if not self.big():
            p = QPainterPath(); p.addRoundedRect(r, 12, 12); q.setClipPath(p)
        if self.mix < 1:
            self.scene(q, r, self.before_key, self.before, self.live_before)
        q.setOpacity(self.mix); self.scene(q, r, self.key, self.art, self.live); q.setOpacity(1)
        g = QLinearGradient(0, 0, w * .62, 0); g.setColorAt(0, QColor(16, 18, 23, 245)); g.setColorAt(1, QColor(16, 18, 23, 0)); q.fillRect(r, g)
        g = QLinearGradient(0, h - 190, 0, h); g.setColorAt(0, QColor(16, 18, 23, 0)); g.setColorAt(.6, QColor(16, 18, 23, 225)); g.setColorAt(1, QColor(16, 18, 23, 250)); q.fillRect(QRectF(0, h - 190, w, 190), g)
        q.fillRect(QRectF(0, 0, 100, h), QColor(12, 13, 17, 215))
        for name, y in (('КЕЗ', 19), ('ЛАРГО', 315), ('ПРИМАЛ', 445)):
            text(q, QRectF(0, y, 100, 21), name, 12, DIM, True, Qt.AlignmentFlag.AlignCenter)
        for y in (301, 431):
            q.fillRect(QRectF(18, y, 64, 1), QColor(255, 255, 255, 34))
        info = VERSIONS[self.key] if own(self.key) else self.set
        c = QColor(self.accent); q.fillRect(QRectF(136, 62, 44, 3), c)
        text(q, QRectF(192, 52, 200, 21), {'largo': 'ЛАРГО', 'beast': 'ПРИМАЛ'}.get(HEROES[self.key], 'КЕЗ'), 13, c.lighter(145), True)
        f = QFont(q.font()); f.setFamilies(['Noto Serif', 'DejaVu Serif', 'Georgia', 'serif']); f.setPixelSize(40); f.setBold(True); q.save(); q.setFont(f); q.setPen(INK)
        top = QRect(136, 78, 430, 110); box = q.boundingRect(top, Qt.TextFlag.TextWordWrap, info['name']); q.drawText(top, Qt.TextFlag.TextWordWrap, info['name']); q.restore()
        text(q, QRectF(136, box.bottom() + 12, 410, 65), info['about'], 15, DIM, False, Qt.TextFlag.TextWordWrap)
        for s, x, y in self.heads:
            text(q, QRectF(x, y, 230, 24), s, 15, INK, True)
        for tile, (_, x, y, d) in zip(self.skills, self.skill_spots) if self.named else ():
            text(q, QRectF(x, y + d + 4, 80, 32), tile.name, 12, DIM, False, Qt.TextFlag.TextWordWrap)
        if not own(self.key) and len(self.set['versions']) > 1:
            text(q, QRectF(136, 236, 300, 24), 'Выбери версию', 14, c.lighter(120), True)

    def refresh(self):
        if self.busy:
            return
        ok = lambda g: g and os.path.isfile(f'{g}/game/dota/pak01_dir.vpk')
        if not ok(self.game):
            self.game = self.given or inst.find_game()
        found = ok(self.game)
        lost = not self.now[0]
        self.states['kez'] = installed(self.game) if found else ('', True)
        for h, m in OTHERS.items():
            self.states[h] = installed_other(self.game, m) if found else ('', True)
        if lost and found and not getattr(self, 'touched', True):
            return self.choose(self.initial_key(), False)     # диск с игрой мог подключиться позже окна
        self.playing = running = not self.given and inst.running()
        if running:
            self.starting = False
        for b, x in zip(self.sets, SETS):
            current = self.states[x.get('hero', 'kez')][0]
            b.set_note('стоит' if any(v['key'] == current for v in x['versions']) else '')
        for k, row in self.rows.items():
            current, fresh = self.states[HEROES[k]]
            row.set_note('' if k != current else 'Стоит сейчас' if fresh else 'Есть обновление' if NET else 'Стоит другая сборка')
        v, key = VERSIONS[self.key], self.key; ready = self.now == (key, True)
        self.video.setVisible(os.path.isfile(v.get('video', '')) or bool(NET and 'video' in v and NET.available(f'{key}.mp4'))); self.video.setEnabled(True)
        absent = bool(NET and 'vpk' in v and not NET.available(f'{key}.vpk'))
        load = NET.size(f'{key}.vpk') if NET and 'vpk' in v else 0
        part = NET.partial(f'{key}.vpk') if load and not ready else 0
        self.halt_b.hide(); self.only.show(); self.drop_b.setVisible(bool(part)); self.drop_b.setEnabled(True); self.meter.setVisible(bool(part))
        if part:                             # на месте «Ролика» пока «Убрать»
            self.video.hide(); self.meter.put(part, NET.files[f'{key}.vpk']['size'])
        late = self.outdated()
        self.news.setVisible(bool(NET and (NET.newer() or late))); self.news.setEnabled(True)
        self.news.setText('Доступно обновление лаунчера' if NET and NET.newer() else f'Доступно обновление: {self.title(late)}' if late else '')
        can_remove = bool(own(key)) and ready
        self.only.setText('Убрать пак' if can_remove else 'Убрать мод' if key == 'stock' else 'Продолжить' if part else 'Обновить' if self.now == (key, False) else 'Поставить')
        free = bool(found and not running and not self.starting)
        conflict = self.now[0] == 'foreign'
        held = bool(found and switch and switch.holds(self.game, HEROES[key]))
        self.only.setEnabled((free or held and not self.starting) and (not ready or can_remove) and not conflict and (not absent or can_remove))
        self.play.setEnabled(free and not (own(key) and conflict) and (not absent or ready))
        if not found:
            s = 'Дота не нашлась. Проверь, что диск с игрой подключён.'
        elif running:
            s = ('Дота запущена. Образ можно менять прямо сейчас, значки умений сменятся после перезапуска.' if held
                 else 'Дота запущена. Закрой её, чтобы сменить образ.')
        elif self.starting:
            s = 'Запускаю Доту через Steam…'
        elif self.error:
            s = self.error
        elif self.now[0] == 'foreign':
            s = 'На месте пака лежит чужой мод. Я его не трогаю.'
        elif absent and not ready:
            s = 'Этого образа пока нет на GitHub.' if NET.reached else 'Нет связи с GitHub. Проверь интернет.'
        elif part:
            s = f'Загрузка остановлена: скачано {part / 1e6:.0f} из {NET.files[f"{key}.vpk"]["size"] / 1e6:.0f} МБ.'
        elif load and not ready:
            s = f'Доступно обновление этого образа, {load} МБ.' if self.now == (key, False) else f'«Играть» скачает образ, {load} МБ, поставит его и запустит Доту.'
        elif own(key):
            who = WHO[HEROES[key]]
            if ready:
                s = 'Пак стоит в игре. Надень на Примала набор The Abominable Snowbeast.' if key == 'yeti' else f'Пак {who} установлен. Его можно убрать отдельно от Кеза.'
            elif self.now == (key, False):
                s = 'Доступно обновление этого образа. Остальные паки сохранятся.'
            elif self.now[0] in own(key).PACKS:
                s = f'Сменится только образ {who}. К прежней версии можно вернуться в любой момент.'
            else:
                s = f'«Играть» установит пак {who} и запустит Доту. Остальные паки сохранятся.'
        elif ready:
            s = 'Стоит в игре. Надень на Кеза стандартные предметы.' if 'vpk' in v else 'Кез в стандартном образе.'
        else:
            s = '«Играть» поставит этот образ и запустит Доту.' if 'vpk' in v else '«Играть» уберёт пак Кеза и запустит Доту.'
        self.status.setText(self.refresh_take(found, running) or s)

    def refresh_take(self, found, running):
        """Кнопка «БЕРУ КЕЗА». Возвращает подсказку для окна, если переключатель стоит или она нужнее обычной."""
        v = VERSIONS[self.key]
        show = bool(switch and HEROES[self.key] == 'kez' and 'vpk' in v)
        self.take.setVisible(show)
        if not show:
            return ''
        stands = found and switch.active(self.game); same = stands and self.now == (self.key, True)
        lit = bool(same and switch.is_on(self.game))
        self.take.setText('КЕЗ ВЗЯТ\nнажми, чтобы вернуть' if lit else 'БЕРУ КЕЗА')
        self.take.setProperty('on', 'true' if lit else 'false'); self.take.style().unpolish(self.take); self.take.style().polish(self.take)
        self.take.setEnabled(bool(found and (stands or not running and not self.starting and self.now[0] != 'foreign')))
        self.take.setToolTip('Нажми до того, как выбираешь Кеза. Без нажатия Кез в игре обычный.')
        if self.error or not stands or running and not same:
            return ''
        return ('Твой образ включён. После матча сам вернётся обычный Кез.' if lit else
                'Сейчас в игре обычный Кез. Берёшь его сам? Нажми «БЕРУ КЕЗА» до пика.')

    def take_kez(self):
        self.error = ''; self.refresh()
        if self.busy or not self.take.isEnabled():
            return
        v, game = VERSIONS[self.key], self.game
        if switch.active(game) and self.now == (self.key, True):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    if switch.is_on(game):
                        switch.valve(game)
                    else:
                        switch.kez(game, listen=False); self.listen()
            except (SystemExit, Exception) as e:
                self.error = str(e) or type(e).__name__
            return self.refresh()
        self.lock('Готовлю переключатель…')                  # первый раз: при закрытой Доте

        def job():
            error = apply(game, v)
            if not error:
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        switch.kez(game, listen=False)
                    self.listen()
                except (SystemExit, Exception) as e:
                    error = str(e) or type(e).__name__
            self.done.emit(error, False)
        threading.Thread(target=job).start()

    def listen(self):
        """Отдельный процесс ждёт конца матча и возвращает обычного Кеза, даже если лаунчер закрыли."""
        a = [f'{ROOT}/zamer/switch.py', 'wait'] + (['--game', self.given] if self.given else [])
        QProcess.startDetached(sys.executable, a)

    def go(self, play):
        drop = not play and bool(own(self.key)) and self.now == (self.key, True)
        self.error = ''; self.refresh()          # Доту могли открыть после последней проверки
        if self.busy or not (self.play if play else self.only).isEnabled():
            return
        v = VERSIONS[self.key]
        if drop and self.now != (self.key, True):
            return
        bare = bool(switch and HEROES[self.key] == 'kez' and 'vpk' in v and not switch.active(self.game))    # пак без переключателя
        ready = (self.now == (self.key, True) and not drop and not bare) or (self.key == 'stock' and self.now[0] == 'foreign')
        if ready and not (play and switch):
            return self.finished('', play)
        pack = 'vpk' in v and not drop
        self.lock('Готовлю образы…' if ready else 'Ставлю…' if pack else 'Убираю мод…', f'{self.key}.vpk' if NET and pack else '')
        threading.Thread(target=self.work, args=(v, drop, play, ready)).start()

    def work(self, v, drop, play, ready=False):
        error = ''
        if self.loading:
            name = f'{v["key"]}.vpk'; error = self.download(name); self.loading = False
            if self.halt.on:                 # остановленное не ставим и Доту не запускаем
                return self.done.emit(self.halted(name, ''), False)
            if not error and not self.given and inst.running():
                error = 'Образ скачан. Закрой Доту, чтобы его поставить.'
        error = error or ('' if ready else apply(self.game, v, drop))
        if play and switch and not error:
            error = self.prepare()
        self.done.emit(error, play)

    def prepare(self):
        """Переключатели всех героев, чтобы из значка в игре образ менялся без перезапуска."""
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                keys = [k for k, _ in self.states.values()] + list(self.last.values())     # стоящие, поверх них выбранные
                switch.prepare(self.game, {HEROES[k]: k for k in keys if k in VERSIONS and k != 'stock'})
            return ''
        except (SystemExit, Exception) as e:
            return str(e) or type(e).__name__

    def download(self, name):
        try:
            NET.fetch(name, self.progress.emit, self.halt); return ''
        except Exception as e:
            return str(e) or type(e).__name__

    def halted(self, name, kept):
        """Загрузку остановили: убрать скачанное, если просили. Возвращает текст для окна."""
        if self.halt.drop:
            NET.drop(name); return 'Загрузка убрана, скачанное удалено.'
        return kept

    def stop_load(self, drop):
        if self.busy:
            if self.loading:
                self.halt_b.setEnabled(False); self.drop_b.setEnabled(False)
                self.status.setText('Убираю загрузку…' if drop else 'Останавливаю…'); self.halt.stop(drop)
        elif drop:
            NET.drop(f'{self.key}.vpk'); self.error = 'Загрузка убрана, скачанное удалено.'; self.refresh()

    def show_progress(self, done, size):
        if self.busy and not self.halt.on:
            self.meter.put(done, size); self.halt_b.setEnabled(done < size); self.drop_b.setEnabled(done < size)
            self.status.setText('Проверяю и ставлю…' if done == size else f'Скачиваю… {done / 1e6:.0f} из {size / 1e6:.0f} МБ')

    def look_online(self):
        threading.Thread(target=lambda: (NET.check(), self.checked.emit(), self.clip_ready.emit('')), daemon=True).start()

    def want_clip(self, key):
        """Стойка докачивается в фоне, до этого герой стоит неподвижно."""
        name = f'{key}.idle.zip'
        if not NET or NET.have(name) or name not in NET.files or key in self.clips:
            return

        def job():
            with NET.idle_lock:
                ok = not self.download_quiet(name)
            self.clips.discard(key)
            if ok:
                self.clip_ready.emit(key)
        self.clips.add(key); threading.Thread(target=job, daemon=True).start()

    def download_quiet(self, name):
        try:
            NET.fetch(name); return ''
        except Exception as e:
            return str(e) or type(e).__name__

    def show_clip(self, key):
        if key == self.key:
            self.clip, self.step = idle(key), -1; self.breathe()
        elif not key:
            self.want_clip(self.key)         # пришёл список файлов

    def outdated(self):
        """Стоящий в игре образ, для которого вышла новая сборка."""
        return next((k for k, fresh in self.states.values() if NET and k in VERSIONS and not fresh and f'{k}.vpk' in NET.files), None)

    def title(self, key):
        return VERSIONS[key]['name'] if own(key) else next(x['name'] for x in SETS if any(v['key'] == key for v in x['versions']))

    def take_news(self):
        if self.busy:
            return
        if not NET.newer():
            late = self.outdated()
            return self.choose(late) if late else self.refresh()
        self.lock('Скачиваю новый лаунчер…', 'KezLauncher.exe')

        def job():
            try:
                exe, error = NET.update_self(self.progress.emit, halt=self.halt), ''
            except Exception as e:
                exe, error = '', str(e) or type(e).__name__
                if self.halt.on:
                    error = self.halted('KezLauncher.exe', 'Загрузка остановлена. Кнопка обновления её продолжит.')
            self.loading = False; self.updated.emit(exe, error)
        threading.Thread(target=job).start()

    def relaunch(self, exe, error):
        self.finished(error, False)
        if not error:
            online.restart(exe); self.close()

    def open_video(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(VERSIONS[self.key]['video']))

    def show_video(self):
        name = f'{self.key}.mp4'
        if self.busy:
            return
        if not NET or NET.have(name):
            return self.open_video()
        self.lock('Скачиваю ролик…', name)

        def job():
            error = self.download(name); self.loading = False
            if self.halt.on:
                error = self.halted(name, 'Загрузка остановлена. Кнопка «Ролик» её продолжит.')
            self.video_ready.emit(error)
        threading.Thread(target=job).start()

    def lock(self, s, load=''):
        """Закрывает кнопки на время работы. load: какой файл качается, его загрузку можно остановить."""
        self.busy = True; self.loading = bool(load) and not NET.have(load); self.halt = online.Halt()
        for w in (*self.sets, *self.rows.values(), self.only, self.play, self.video, self.news, self.take):
            w.setEnabled(False)
        for w in (self.halt_b, self.drop_b):
            w.setVisible(self.loading); w.setEnabled(True)
        self.meter.setVisible(self.loading)
        if self.loading:
            self.only.hide(); self.video.hide(); self.meter.put(NET.partial(load), NET.files.get(load, {}).get('size', 0))
        self.status.setText(s)

    def finished(self, error, play):
        self.busy = False; self.error = error
        for w in (*self.sets, *self.rows.values()):
            w.setEnabled(True)
        if play and not error:
            args = ['-applaunch', '570']
            if inst.language(self.game) == 'english' and (
                    'vpk' in VERSIONS.get(installed(self.game)[0], {}) or any(installed_other(self.game, m)[0] in m.PACKS for m in OTHERS.values())):
                args += ['-language', 'dutch']   # английскому клиенту пак ложится в голландскую папку
            if QProcess.startDetached(inst.steam(), args)[0]:
                if switch:                                  # значок поверх игры
                    QProcess.startDetached(sys.executable, [f'{ROOT}/zamer/overlay.py'] + (['--game', self.given] if self.given else []))
                self.starting = True; QTimer.singleShot(60000, self.stop_waiting)
            else:
                self.error = 'Не получилось запустить Steam.'
        self.refresh()

    def stop_waiting(self):
        self.starting = False; self.refresh()

    def closeEvent(self, e):
        if self.busy and not self.loading:
            return e.ignore()                # не бросать копирование на середине
        if NET:
            NET.closed = True                # загрузку можно: она продолжится с того же места
        e.accept()


def main():
    a = sys.argv[1:]; game = a[a.index('--game') + 1] if '--game' in a else None
    app = QApplication(sys.argv[:1]); app.setApplicationName('kez-launcher'); app.setDesktopFileName('kez-launcher')
    w = Launcher(game); w.show()
    if '--selftest' in a:                    # проверка готового exe: снимок окна и выход
        shot = a[a.index('--selftest') + 1]
        QTimer.singleShot(4000, lambda: app.exit(0 if w.grab().save(shot) else 1))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
