"""Установка локальной косметики Ларго рядом с паком Кеза. Нужен только Python 3."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('dota_install', HERE.parent/'src/install.py')
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)
from vpkread import VPK

WHO = 'Ларго'                                       # этим же кодом ставится Примал, см. yeti/src/yeti_install.py
NAME, TEXT = 'pak68_dir.vpk','pak69_dir.vpk'
MINE = {NAME:'particles/units/heroes/hero_largo/toad/stomp_foot.vpcf_c',
        TEXT:'largo_toad_english_text.txt'}
PACK = HERE/'dist'/NAME
PACKS = {'largo': PACK, 'panda': HERE/'panda'/'dist'/NAME, 'sifu': HERE/'sifu'/'dist'/NAME}
common.NAME, common.TEXT, common.MINE = NAME, TEXT, MINE
# Живой портрет в выборе героев игра читает только обычным файлом. В паке он лежит под именем HOVER, установщик кладёт его на место MOVIE.
HOVER = 'panorama/videos/sifu/npc_dota_hero_largo.webm'
MOVIE = 'panorama/videos/heroes/npc_dota_hero_largo.webm'
SIGN = b'kez-pack largo hover'                      # метка внутри ролика, по ней он узнаёт сам себя

def owned(path):
    if path.is_symlink() or not path.is_file():
        return False
    try:
        v=VPK(str(path))
        return MINE[path.name] in v.files and all(row[2]==0x7fff for row in v.files.values())
    except (OSError,ValueError,AssertionError,IndexError,KeyError,UnicodeError,common.struct.error):
        return False

def check_slot(dest):
    if (os.path.lexists(dest) and not owned(dest)) or any(dest.parent.glob(dest.name[:6]+'[0-9][0-9][0-9].vpk')):
        raise SystemExit(f'Номер занят сторонним архивом, оставил его на месте. {dest}')

def movie(folder,data=b''):
    """Кладёт живой портрет рядом с паком, без data убирает прежний. Чужой файл и папки по ссылке не трогает."""
    dest=folder/MOVIE
    dirs=[p for p in dest.parents if folder in p.parents]
    if any(p.is_symlink() for p in [dest,*dirs]):
        return False
    if dest.exists() and SIGN not in dest.open('rb').read(4096):
        return False
    if data:
        dest.parent.mkdir(parents=True,exist_ok=True)
        fresh=dest.with_suffix('.new')
        fresh.write_bytes(data)
        os.replace(fresh,dest)
        return True
    if not dest.exists():
        return False
    dest.unlink()
    for p in dirs:
        if not any(p.iterdir()):
            p.rmdir()
    return True

def install(game,lang,version=None):
    pack=PACKS[version or next(iter(PACKS))]
    if not pack.is_file() or not owned(pack):
        raise SystemExit(f'Нет исправного архива {pack}')
    expected=pack.with_suffix('.vpk.sha256').read_text().split()[0]
    if hashlib.sha256(pack.read_bytes()).hexdigest()!=expected:
        raise SystemExit('Контрольная сумма пака не совпала. Установка отменена.')
    # Для английской локализации используем механизм существующего инсталлятора.
    eng=lang=='english'
    language='dutch' if eng else lang
    folder=game/'game'/('dota_'+language)
    if folder.is_symlink():
        raise SystemExit(f'Не меняю папку по ссылке. {folder}')
    files=[NAME,TEXT] if eng else [NAME]
    for name in files:
        check_slot(folder/name)
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder,prefix='.largo-') as tmp:
        stage=Path(tmp)
        shutil.copyfile(pack,stage/NAME)
        if hashlib.sha256((stage/NAME).read_bytes()).hexdigest()!=expected:
            raise SystemExit('Ошибка копирования. Прежний пак сохранён.')
        if eng:
            common.english_text(str(game),str(stage/TEXT))
        for name in files:
            if not owned(stage/name):
                raise SystemExit(f'Не удалось проверить {name}')
            check_slot(folder/name)
        for name in files:
            os.replace(stage/name,folder/name)
            print('Установлен',folder/name)
    archive=VPK(str(folder/NAME))
    if HOVER in archive.files:
        print('Живой портрет',folder/MOVIE if movie(folder,archive.read(HOVER)) else 'не поставлен, на его месте чужой файл')
    else:
        movie(folder)
    print('Параметр запуска Steam  -language',language)

def remove(game):
    count=0
    for folder in (game/'game').glob('dota_*'):
        if not folder.is_dir() or folder.is_symlink():
            continue
        for name in MINE:
            p=folder/name
            if owned(p):
                p.unlink()
                count+=1
                print('Удалён',p)
        movie(folder)
    if not count:
        print(f'Архивов {WHO} не найдено.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game',type=Path,help='папка dota 2 beta')
    parser.add_argument('--remove',action='store_true')
    parser.add_argument('--version',choices=PACKS,help='largo — Жабий стиль, panda — Мастер бамбука, sifu — Школа панды')
    args=parser.parse_args()
    found=args.game or common.find_game()
    if not found or not (Path(found)/'game/dota/pak01_dir.vpk').is_file():
        parser.error('Укажи папку игры через --game "/путь/к/dota 2 beta"')
    game=Path(found)
    if common.running():
        raise SystemExit('Сначала закрой Dota 2.')
    if args.remove:
        remove(game)
    else:
        install(game,common.language(str(game)),args.version)

if __name__=='__main__':
    main()
