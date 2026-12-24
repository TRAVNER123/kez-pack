"""Ставит и убирает пак. Файлы самой игры не меняются: добавляется один новый архив в языковую папку,
которую Dota подключает раньше основной.

python3 install.py [--remove] [--game "/путь/к/dota 2 beta"]"""
import os, re, shutil, struct, sys, zlib
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = f'{HERE}/dist/pak66_dir.vpk'
NAME, TEXT = 'pak66_dir.vpk', 'pak67_dir.vpk'
MINE = {NAME: 'particles/units/heroes/hero_kez/yata/aura.vpcf_c', TEXT: 'yata_english_text.txt'}   # по этим файлам пак узнаёт сам себя
sys.path.insert(0, f'{HERE}/src')
from vpkread import VPK


def steam_folder():
    """Папка Steam из реестра Windows; на Linux пустая строка."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k:
            return winreg.QueryValueEx(k, 'SteamPath')[0]
    except (ImportError, OSError):
        return ''


def steam():
    """Чем запускать Steam."""
    if os.name != 'nt':
        return 'steam'
    return os.path.join(steam_folder() or 'C:/Program Files (x86)/Steam', 'steam.exe')


def libraries():
    home = os.path.expanduser('~')
    roots = [f'{home}/.steam/steam', f'{home}/.steam/debian-installation', f'{home}/.local/share/Steam',
             f'{home}/.var/app/com.valvesoftware.Steam/.local/share/Steam', f'{home}/snap/steam/common/.local/share/Steam',
             'C:/Program Files (x86)/Steam']
    for r in [steam_folder(), *roots] if steam_folder() else roots:
        v = f'{r}/steamapps/libraryfolders.vdf'
        if os.path.isfile(v):
            yield r
            yield from re.findall(r'"path"\s+"([^"]+)"', open(v, encoding='utf-8', errors='replace').read())


def find_game():
    for lib in libraries():
        p = os.path.join(lib.replace('\\\\', '/'), 'steamapps/common/dota 2 beta')
        if os.path.isfile(f'{p}/game/dota/pak01_dir.vpk'):
            return p


def processes():
    """Имена запущенных программ в Windows, без вспышек консоли."""
    import ctypes
    from ctypes import wintypes as w

    class Entry(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('pid', w.DWORD), ('heap', ctypes.c_size_t), ('module', w.DWORD),
                    ('threads', w.DWORD), ('parent', w.DWORD), ('priority', w.LONG), ('flags', w.DWORD), ('exe', w.WCHAR * 260)]
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = w.HANDLE; k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]; k.CloseHandle.argtypes = [w.HANDLE]
    h = k.CreateToolhelp32Snapshot(2, 0); e = Entry(); e.size = ctypes.sizeof(e); more = k.Process32FirstW(h, ctypes.byref(e))
    try:
        while more:
            yield e.exe.lower()
            more = k.Process32NextW(h, ctypes.byref(e))
    finally:
        k.CloseHandle(h)


def running():
    if os.name == 'nt':
        return 'dota2.exe' in processes()
    for d in os.listdir('/proc') if os.path.isdir('/proc') else []:
        if d.isdigit():
            try:
                if os.path.basename(os.readlink(f'/proc/{d}/exe')) == 'dota2':
                    return True
            except OSError:
                pass
    return False


def language(game):
    """Язык озвучки: по нему игра выбирает папку dota_<язык>."""
    p = f'{game}/game/dota/cfg/boot.vcfg'
    t = open(p, encoding='utf-8', errors='replace').read() if os.path.isfile(p) else ''
    for k in ('AudioLanguage', 'UILanguage'):
        m = re.search(rf'"{k}"\s+"([a-z]+)"', t, re.I)
        if m:
            return m[1].lower()
    return 'english'


def is_mine(path):
    try:
        return MINE[os.path.basename(path)] in VPK(path).files
    except Exception:
        return False


def write_vpk(path, files):
    """Простой архив версии 1: каталог и данные в одном файле."""
    tree = {}; data = bytearray()
    for n, b in sorted(files.items()):
        d, f = os.path.split(n); s, e = os.path.splitext(f)
        tree.setdefault(e[1:], {}).setdefault(d or ' ', []).append((s, zlib.crc32(b), len(data), len(b))); data += b
    t = bytearray()
    for e, ds in tree.items():
        t += e.encode() + b'\0'
        for d, fs in ds.items():
            t += d.encode() + b'\0'
            for s, c, o, l in fs:
                t += s.encode() + b'\0' + struct.pack('<IHHIIH', c, 0, 0x7FFF, o, l, 0xFFFF)
            t += b'\0'
        t += b'\0'
    t += b'\0'
    with open(path + '.new', 'wb') as f:
        f.write(struct.pack('<III', 0x55AA1234, 1, len(t)) + t + data)
    os.replace(path + '.new', path)


def english_text(game, path):
    """Английскому клиенту языковой папки не положено, поэтому берётся голландская,
    а тексты в ней подменяются английскими из самой игры."""
    V = VPK(f'{game}/game/dota/pak01_dir.vpk')
    o = {re.sub(r'_english(\.\w+)$', r'_dutch\1', n): V.read(n) for n in V.files if re.search(r'_english\.(txt|vtt)$', n)}
    for d in ('panorama/localization', 'resource'):
        q = f'{game}/game/core/{d}'
        for f in os.listdir(q) if os.path.isdir(q) else []:
            if f.endswith('_english.txt'):
                o[f'{d}/{f[:-12]}_dutch.txt'] = open(f'{q}/{f}', 'rb').read()
    n = len(o); o[MINE[TEXT]] = b'yata'; write_vpk(path, o)
    return n


def remove(game):
    n = 0
    for d in sorted(os.listdir(f'{game}/game')):
        for f in (NAME, TEXT):
            p = f'{game}/game/{d}/{f}'
            if d.startswith('dota_') and os.path.isfile(p) and is_mine(p):
                os.remove(p); n += 1; print('Убрал', p)
        q = f'{game}/game/{d}'
        if n and d == 'dota_dutch' and not os.listdir(q):
            os.rmdir(q)
    print('Готово, игра снова стандартная.' if n else 'Пака в игре и не было.')


def install(game):
    lang = language(game); eng = lang == 'english'; folder = f'{game}/game/dota_{"dutch" if eng else lang}'
    todo = [NAME, TEXT] if eng else [NAME]
    for f in todo:
        if os.path.exists(f'{folder}/{f}') and not is_mine(f'{folder}/{f}'):
            sys.exit(f'Там уже лежит чужой мод, не трогаю: {folder}/{f}')
    os.makedirs(folder, exist_ok=True); dst = f'{folder}/{NAME}'
    shutil.copyfile(PACK, dst + '.new'); os.replace(dst + '.new', dst); print('Поставил', dst)
    if eng:
        print('Английских текстов подложено:', english_text(game, f'{folder}/{TEXT}'))
    print(f'Параметр запуска (Steam, свойства Dota 2, «Общие»): -language {"dutch" if eng else lang}')


def main():
    a = sys.argv[1:]; given = '--game' in a; game = a[a.index('--game') + 1] if given else find_game()
    if not game or not os.path.isfile(f'{game}/game/dota/pak01_dir.vpk'):
        sys.exit('Не нашёл Dota 2. Укажи путь: --game "/путь/к/dota 2 beta"')
    if not given and running():
        sys.exit('Dota 2 сейчас запущена. Закрой её и запусти меня ещё раз.')
    remove(game) if '--remove' in a else install(game)


if __name__ == '__main__':
    main()
