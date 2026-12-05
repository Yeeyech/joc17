# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['builder.py'],
    pathex=[],
    binaries=[],
    datas=[('index.html', '.'), ('play.html', '.'), ('lab.html', '.'), ('builder.html', '.'), ('recommend.html', '.'), ('transition.html', '.'), ('champions_db.json', '.'), ('traits_db.json', '.'), ('items_db.json', '.'), ('meta_comps.json', '.'), ('scoring.json', '.'), ('hexes_db.json', '.'), ('equips_db.json', '.'), ('trait_rewards.json', '.'), ('season_diff.json', '.'), ('hex_categories.json', '.'), ('ops_pacing.json', '.'), ('ops_metrics.json', '.'), ('ops_cadence.json', '.')],
    hiddenimports=['items_advice'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='builder',
    icon='../brand/pivot.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
