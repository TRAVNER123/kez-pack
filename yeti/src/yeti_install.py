"""Установка «Снежного йети» на Примала рядом с паками Кеза и Ларго. Нужен только Python 3.

Весь код установки общий с Ларго (largo/src/largo_install.py), здесь только свои номера архивов, метки и ролик."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('yeti_common', HERE.parent/'largo/src/largo_install.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
setup.WHO = 'Примала'
setup.NAME, setup.TEXT = 'pak70_dir.vpk', 'pak71_dir.vpk'
setup.MINE = {setup.NAME: 'particles/units/heroes/hero_primal_beast/yeti/mark.vpcf_c', setup.TEXT: 'yeti_english_text.txt'}
setup.PACK = HERE/'dist'/setup.NAME
setup.PACKS = {'yeti': setup.PACK}
setup.HOVER = 'panorama/videos/yeti/npc_dota_hero_primal_beast.webm'
setup.MOVIE = 'panorama/videos/heroes/npc_dota_hero_primal_beast.webm'
setup.SIGN = b'kez-pack yeti hover'
setup.common.NAME, setup.common.TEXT, setup.common.MINE = setup.NAME, setup.TEXT, setup.MINE

if __name__ == '__main__':
    setup.__doc__ = __doc__
    setup.main()
