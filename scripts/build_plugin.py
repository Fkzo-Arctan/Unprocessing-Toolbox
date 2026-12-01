from configparser import ConfigParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def main():
    root = Path(__file__).resolve().parents[1]
    plugin = root / 'unprocessing'
    metadata = ConfigParser(interpolation=None)
    metadata.read(plugin / 'metadata.txt', encoding='utf-8')
    version = metadata['general']['version']
    output = root / 'dist' / f'UNPROCESSING_{version}.zip'
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(plugin.rglob('*')):
            if not path.is_file() or '__pycache__' in path.parts or path.suffix in ('.pyc', '.pyo'):
                continue
            if any(part.startswith('.') for part in path.relative_to(plugin).parts):
                continue
            entry = ZipInfo(path.relative_to(root).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    print(output)


if __name__ == '__main__':
    main()
